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
WEIGHT_CATEGORY = "Weight"
FULFILLMENT_CLASSES = ("", "Standard", "Courier", "Freight", "Pickup Only")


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
		_require_uom(doc.dimension_uom, LENGTH_CATEGORY, "Dimension UOM")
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
		_require_uom(doc.dimension_uom, LENGTH_CATEGORY, "Dimension UOM")
	elif doc.dimension_uom:
		frappe.throw(_("Dimension UOM requires package length, width, and height."), frappe.ValidationError)


def _apply_gross_weight(doc):
	number = _measure(doc.gross_weight, "Gross Weight")
	doc.gross_weight = float(number) if number is not None else None
	if number is not None:
		_require_uom(doc.weight_uom, WEIGHT_CATEGORY, "Weight UOM")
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
	except (InvalidOperation, ValueError):
		frappe.throw(_("{0} must be a number.").format(label), frappe.ValidationError)
	if number == 0:
		return None
	if number < 0:
		frappe.throw(_("{0} must be greater than zero.").format(label), frappe.ValidationError)
	return number


def _require_uom(uom, category, label):
	if not uom or not frappe.db.exists("UOM", uom):
		frappe.throw(_("{0} is required.").format(label), frappe.ValidationError)
	enabled, actual = frappe.db.get_value("UOM", uom, ["enabled", "category"])
	if not int(enabled or 0):
		frappe.throw(_("{0} {1} is disabled.").format(label, uom), frappe.ValidationError)
	if actual != category:
		frappe.throw(
			_("{0} {1} must belong to the UOM Category {2}.").format(label, uom, category),
			frappe.ValidationError,
		)
