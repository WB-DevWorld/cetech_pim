# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Physical SKU facts and packaged offer facts.

ERPNext Item owns weight_per_unit and weight_uom. SKU logistics copies those
values into read-only fields and never saves the Item. Offer logistics stores
the gross weight and carton size of one sellable package. That gross weight
is not Item weight multiplied by offer quantity.
"""

from decimal import Decimal, InvalidOperation

import frappe
from frappe import _

MEASURE_SCALE = Decimal("0.001")
LENGTH_CATEGORY = "Length"
# ERPNext files its own Kg, Gram and Pound under Mass. Weight is what some sites call it.
WEIGHT_CATEGORIES = ("Mass", "Weight")
FULFILLMENT_CLASSES = ("", "Standard", "Courier", "Freight", "Pickup Only")
MEASUREMENT_SOURCES = ("", "From Supplier", "Measured", "Estimated")
LOGISTICS_PROFILES = ("", "Motorbike Parcel", "Car", "Bulky Truck Load")
# Decision 6 of the integration plan (5 Dec 2026): the Reviewer sets every battery and flammable
# flag, checked by the PIM Manager. An Editor enters sizes and weights, never these two.
HANDLING_FLAGS = ("contains_battery", "flammable")
# Yes, No, or nothing chosen: nobody has looked (D55). Each has its box beside it, ticked while the
# answer is Yes, because the sealed copy reads the boxes and must stay as it is.
HANDLING_MARKS = ("fragile", *HANDLING_FLAGS)
MARK_ANSWERS = ("", "Yes", "No")
# May it leave the country (D49, 24 Dec 2026)? Nothing chosen is "not decided", and is treated as No.
SENT_ABROAD = ("", "Yes", "Ask First", "No")
FLAG_SETTERS = frozenset({"PIM Reviewer", "PIM Manager", "System Manager"})


def validate_sku_logistics(doc):
	if doc.is_new() and doc.sku and frappe.db.exists("PIM SKU Logistics", doc.sku):
		frappe.throw(_("SKU {0} already has a logistics record.").format(doc.sku), frappe.ValidationError)
	sku = _read_sku(doc.sku)
	_apply_partial_dimensions(
		doc,
		("length", "Length"),
		("width", "Width"),
		("height", "Height"),
	)
	_copy_item_weight(doc, sku.erp_item)
	if (doc.get("measurement_source") or "") not in MEASUREMENT_SOURCES:
		frappe.throw(
			_("Where the Sizes Come From is not one of the choices. Pick one from the list."),
			frappe.ValidationError,
		)


def validate_offer_logistics(doc):
	if doc.is_new() and doc.sellable_offer and frappe.db.exists("PIM Offer Logistics", doc.sellable_offer):
		frappe.throw(
			_("Sellable Offer {0} already has a logistics record.").format(doc.sellable_offer),
			frappe.ValidationError,
		)
	if not doc.sellable_offer or not frappe.db.exists("PIM Sellable Offer", doc.sellable_offer):
		frappe.throw(_("Sellable Offer is required."), frappe.ValidationError)
	_apply_complete_dimensions(
		doc,
		("package_length", "Package Length"),
		("package_width", "Package Width"),
		("package_height", "Package Height"),
	)
	_apply_gross_weight(doc)
	if doc.fulfillment_class not in FULFILLMENT_CLASSES:
		frappe.throw(
			_("Fulfilment Class is not one of the choices. Pick one from the list."), frappe.ValidationError
		)
	notes = (doc.special_handling_notes or "").strip()
	if int(doc.special_handling or 0) and not notes:
		frappe.throw(
			_("Special handling notes are required when special handling is set."), frappe.ValidationError
		)
	if notes and not int(doc.special_handling or 0):
		frappe.throw(
			_("Special handling notes require the special handling flag."),
			frappe.ValidationError,
		)
	doc.special_handling_notes = notes or None
	_check_sent_abroad(doc)
	_keep_answers_and_boxes_together(doc)
	_check_flag_setter(doc)
	_keep_who_measured(doc)


SIZE_FIELDS = (
	"package_length",
	"package_width",
	"package_height",
	"dimension_uom",
	"gross_weight",
	"weight_uom",
	"measurement_source",
)


def _keep_who_measured(doc):
	"""Who measured the pack and when, while the sizes are measured ones. Never entered."""
	if (doc.get("measurement_source") or "") not in MEASUREMENT_SOURCES:
		frappe.throw(
			_("Where the Sizes Come From is not one of the choices. Pick one from the list."),
			frappe.ValidationError,
		)
	before = None if doc.is_new() else doc.get_doc_before_save()
	doc.measured_by = before.measured_by if before else None
	doc.measured_on = before.measured_on if before else None
	if doc.measurement_source != "Measured":
		doc.measured_by = doc.measured_on = None
	elif not before or any((doc.get(f) or None) != (before.get(f) or None) for f in SIZE_FIELDS):
		# Somebody at a desk may save what a colleague measured at check-in (`pack_sizes.save`).
		doc.measured_by, doc.measured_on = doc.flags.get("measured_at_check_in") or (
			frappe.session.user,
			frappe.utils.today(),
		)


def _check_flag_setter(doc):
	"""Only a PIM Reviewer or Manager answers for battery and flammable, and Can It Be Sent Abroad?."""
	before = None if doc.is_new() else doc.get_doc_before_save()
	changed = [
		fieldname
		for fieldname in HANDLING_FLAGS
		if int(doc.get(fieldname) or 0) != int((before.get(fieldname) if before else 0) or 0)
	]
	changed += [
		fieldname
		for fieldname in ("sent_abroad", *(answer_field(mark) for mark in HANDLING_FLAGS))
		if (doc.get(fieldname) or "") != ((before.get(fieldname) if before else "") or "")
	]
	if not changed or may_set_handling_flags():
		return
	frappe.throw(
		_(
			"A PIM Reviewer or PIM Manager answers these on a pack: Does It Contain a Lithium Battery?, Is It Flammable?, Can It Be Sent Abroad? Leave them as they are and ask a Reviewer."
		),
		frappe.PermissionError,
	)


def may_set_handling_flags(user=None):
	user = user or frappe.session.user
	return user == "Administrator" or bool(FLAG_SETTERS.intersection(frappe.get_roles(user)))


@frappe.whitelist()
def set_handling_flags(sellable_offer, contains_battery=0, flammable=0):
	"""For a PIM Reviewer, who may not change the rest of a pack's logistics: tick or untick the
	battery and flammable flags of one pack. Makes its logistics record when it has none."""
	if not may_set_handling_flags():
		frappe.throw(
			_("A PIM Reviewer or PIM Manager sets these flags. Ask a Reviewer."), frappe.PermissionError
		)
	if not sellable_offer or not frappe.db.exists("PIM Sellable Offer", sellable_offer):
		frappe.throw(_("Sellable Offer is required."), frappe.ValidationError)
	if frappe.db.exists("PIM Offer Logistics", sellable_offer):
		doc = frappe.get_doc("PIM Offer Logistics", sellable_offer)
	else:
		doc = frappe.get_doc({"doctype": "PIM Offer Logistics", "sellable_offer": sellable_offer})
	doc.contains_battery = 1 if int(contains_battery or 0) else 0
	doc.flammable = 1 if int(flammable or 0) else 0
	doc.flags.ignore_permissions = True
	doc.save()
	return {"contains_battery": doc.contains_battery, "flammable": doc.flammable}


def answer_field(mark):
	return f"{mark}_answer"


def _keep_answers_and_boxes_together(doc):
	"""The answer decides its box. A box set by itself, as the product page, a sheet and older scripts
	do, decides the answer: ticked is Yes, and a tick taken off is "nobody has looked", never No."""
	before = None if doc.is_new() else doc.get_doc_before_save()
	for mark in HANDLING_MARKS:
		field = answer_field(mark)
		answer = doc.get(field) or ""
		if answer not in MARK_ANSWERS:
			frappe.throw(
				_("{0} is answered with Yes or No, or left empty. Pick one from the list.").format(
					_(doc.meta.get_label(field))
				),
				frappe.ValidationError,
			)
		ticked = bool(int(doc.get(mark) or 0))
		same_answer = answer == ((before.get(field) if before else "") or "")
		if same_answer and ticked != (answer == "Yes"):
			answer = "Yes" if ticked else ""
		doc.set(field, answer or None)
		doc.set(mark, int(answer == "Yes"))


def validate_family_handling(doc):
	"""Hooked from PIM Product Family's validate: the profile and the answers are from their lists."""
	_check_sent_abroad(doc)
	_keep_answers_and_boxes_together(doc)
	if (doc.get("logistics_profile") or "") not in LOGISTICS_PROFILES:
		frappe.throw(
			_("Logistics Profile is not one of the choices. Pick one from the list."), frappe.ValidationError
		)


def _check_sent_abroad(doc):
	if (doc.get("sent_abroad") or "") not in SENT_ABROAD:
		frappe.throw(
			_("Can It Be Sent Abroad? is not one of the choices. Pick one from the list."),
			frappe.ValidationError,
		)


def sent_abroad(listings):
	"""``{listing: "yes" | "ask_first" | "no" | None}``: the pack's own answer, else its family's (D49).
	None is not decided: the goods are not to be sold abroad."""
	found = {}
	for listing in listings:
		offer, product = frappe.db.get_value("PIM Listing", listing, ["sellable_offer", "product_model"]) or (
			None,
			None,
		)
		said = offer and frappe.db.get_value("PIM Offer Logistics", offer, "sent_abroad")
		if not said and product:
			family = frappe.db.get_value("PIM Product Model", product, "product_family")
			said = family and frappe.db.get_value("PIM Product Family", family, "sent_abroad")
		found[listing] = said.lower().replace(" ", "_") if said else None
	return found


def handling_answers(listings):
	"""``{listing: {"fragile", "contains_battery", "flammable"}}``, each True, False or None (D55).

	True where the family or the pack says Yes, as in the sealed copy: a pack never takes a family's
	Yes away. Else False where one of them says No. None: nobody has looked, which is never a No.
	"""
	found = {listing: dict.fromkeys(HANDLING_MARKS) for listing in listings}
	fields = [*HANDLING_MARKS, *(answer_field(mark) for mark in HANDLING_MARKS)]
	for listing, answers in found.items():
		offer, product = frappe.db.get_value("PIM Listing", listing, ["sellable_offer", "product_model"]) or (
			None,
			None,
		)
		family = product and frappe.db.get_value("PIM Product Model", product, "product_family")
		said = [
			row
			for doctype, name in (("PIM Product Family", family), ("PIM Offer Logistics", offer))
			if name and (row := frappe.db.get_value(doctype, name, fields, as_dict=True))
		]
		for mark in HANDLING_MARKS:
			if any(int(row[mark] or 0) for row in said):
				answers[mark] = True
			elif any(row[answer_field(mark)] == "No" for row in said):
				answers[mark] = False
	return found


def _read_sku(sku_name):
	if not sku_name or not frappe.db.exists("PIM SKU", sku_name):
		frappe.throw(_("PIM SKU is required."), frappe.ValidationError)
	sku = frappe.db.get_value("PIM SKU", sku_name, ["name", "erp_item"], as_dict=True)
	if not sku or not sku.erp_item:
		frappe.throw(_("PIM SKU {0} has no ERPNext Item.").format(sku_name), frappe.ValidationError)
	return sku


def _copy_item_weight(doc, item_name):
	"""Read ERPNext operational weight. Do not save the Item."""
	weight, weight_uom = frappe.db.get_value("Item", item_name, ["weight_per_unit", "weight_uom"])
	doc.erp_weight_per_unit = weight or 0
	doc.erp_weight_uom = weight_uom


def _apply_partial_dimensions(doc, *fields):
	"""A stock identity may know one axis, such as fastener length, and not the others."""
	present = []
	for fieldname, label in fields:
		number = _measure(doc.get(fieldname), label)
		doc.set(fieldname, float(number) if number is not None else None)
		if number is not None:
			present.append(fieldname)
	if present:
		_require_uom(doc.dimension_uom, (LENGTH_CATEGORY,), "Dimension UOM")
	elif doc.dimension_uom:
		frappe.throw(_("Dimension UOM requires at least one dimension."), frappe.ValidationError)


def _apply_complete_dimensions(doc, *fields):
	"""A shippable carton is all blank, or length, width, height, and a length UOM."""
	numbers = []
	for fieldname, label in fields:
		number = _measure(doc.get(fieldname), label)
		doc.set(fieldname, float(number) if number is not None else None)
		numbers.append(number)
	present = [number for number in numbers if number is not None]
	if present and len(present) != len(fields):
		frappe.throw(
			_("Package length, width, and height must all be set together."),
			frappe.ValidationError,
		)
	if present:
		_require_uom(doc.dimension_uom, (LENGTH_CATEGORY,), "Dimension UOM")
	elif doc.dimension_uom:
		frappe.throw(_("Dimension UOM requires package length, width, and height."), frappe.ValidationError)


def _apply_gross_weight(doc):
	number = _measure(doc.gross_weight, "Gross Weight")
	doc.gross_weight = float(number) if number is not None else None
	if number is not None:
		_require_uom(doc.weight_uom, WEIGHT_CATEGORIES, "Weight UOM")
	elif doc.weight_uom:
		frappe.throw(_("Weight UOM requires a gross weight."), frappe.ValidationError)


def _measure(value, label):
	"""Return a positive measure, or None when the field is blank.

	Frappe stores an empty Float as 0, so 0 means unset. A negative number
	is invalid. Zero is not a physical dimension.
	"""
	if value is None or value == "":
		return None
	try:
		number = Decimal(str(value)).quantize(MEASURE_SCALE)
		if not number.is_finite():
			raise ValueError
	except (InvalidOperation, ValueError):
		frappe.throw(_("{0} must be a number.").format(label), frappe.ValidationError)
	if number == 0:
		return None
	if number < 0:
		frappe.throw(_("{0} must be greater than zero.").format(label), frappe.ValidationError)
	return number


def _require_uom(uom, categories, label):
	if not uom or not frappe.db.exists("UOM", uom):
		frappe.throw(_("{0} is required.").format(label), frappe.ValidationError)
	enabled, actual = frappe.db.get_value("UOM", uom, ["enabled", "category"])
	if not int(enabled or 0):
		frappe.throw(_("{0} {1} is disabled.").format(label, uom), frappe.ValidationError)
	if actual not in categories:
		frappe.throw(
			_("{0} {1} must belong to the UOM Category {2}.").format(label, uom, categories[0]),
			frappe.ValidationError,
		)
