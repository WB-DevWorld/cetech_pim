# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Packed size and weight on the simple product page (D40).

What a courier needs to know: how big and how heavy one pack is, as it leaves the shop. It is kept
where it always was, on the PIM Offer Logistics record of each way an item is sold, under that
record's own rules and the person's own rights. A size also says how it is known. One that was
measured keeps who measured it and when, because a drawing with measurements may use those only,
never a size read off a box or estimated.
"""

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt, format_date, get_fullname

from cetech_pim.services import check_in, check_in_measures, simple, size_drawings
from cetech_pim.services.logistics import LENGTH_CATEGORY, MEASUREMENT_SOURCES, WEIGHT_CATEGORIES

DOCTYPE = "PIM Offer Logistics"
OFFER = "PIM Sellable Offer"
LENGTH_UNITS = ("Centimeter", "Millimeter", "Meter", "Inch", "Foot")
WEIGHT_UNITS = ("Kg", "Gram", "Pound", "Tonne")
SIZES = ("package_length", "package_width", "package_height")


@frappe.whitelist()
def read(product):
	"""Each way each version is sold, with the size and weight of its pack."""
	doc = simple._readable(product)
	if not frappe.has_permission(DOCTYPE, "read"):
		return {"rows": [], "can_edit": False}
	versions = simple._versions(doc.name)
	offers = [offer["offer"] for version in versions for offer in version["sold_as"]]
	held = {
		row.sellable_offer: row
		for row in frappe.get_all(
			DOCTYPE,
			filters={"sellable_offer": ["in", offers or [""]]},
			fields=[
				"sellable_offer",
				*SIZES,
				"dimension_uom",
				"gross_weight",
				"weight_uom",
				"measurement_source",
				"measured_by",
				"measured_on",
				"fragile",
			],
		)
	}
	measured = check_in_measures.measured_pack(doc.name)
	single = set(
		frappe.get_all(OFFER, filters={"name": ["in", offers or [""]], "quantity": 1}, pluck="name")
		if measured
		else []
	)
	rows = []
	for version in versions:
		for offer in version["sold_as"]:
			row = held.get(offer["offer"]) or frappe._dict()
			rows.append(
				{
					"offer": offer["offer"],
					"label": " · ".join(part for part in (version["label"], offer["label"]) if part),
					"sold_as": offer["label"],
					"sizes": [flt(row.get(field)) or None for field in SIZES],
					"size_unit": row.dimension_uom or "",
					"weight": flt(row.gross_weight) or None,
					"weight_unit": row.weight_uom or "",
					"source": row.measurement_source or "",
					"measured": _("Measured by {0} on {1}").format(
						get_fullname(row.measured_by), format_date(row.measured_on)
					)
					if row.measured_by
					else "",
					"fragile": cint(row.fragile),
					# Measured at check-in and not saved on this pack yet (D57): the page fills its boxes.
					**(
						{"waiting": measured}
						if offer["offer"] in single and not (row.gross_weight or row.get(SIZES[0]))
						else {}
					),
				}
			)
	return {
		"rows": rows,
		"can_edit": simple._is_open(doc.editorial_state) and bool(frappe.has_permission(DOCTYPE, "write")),
		"size_units": usual_units("size"),
		"weight_units": usual_units("weight"),
		"photos": _ruler_photos(doc.name),
		# Only while PIM Settings has Drawings from Measured Sizes ticked (D45).
		**size_drawings.offer(doc.name),
	}


@frappe.whitelist(methods=["POST"])
def save(product, offer, values, every_version=0):
	"""Keep the size and weight of one pack, or of the same pack of every version. Gives `read` back."""
	doc = simple._readable(product)
	if not simple._is_open(doc.editorial_state):
		frappe.throw(
			_("This product was sent for checking or is approved, so its sizes cannot be changed now."),
			frappe.ValidationError,
		)
	mine = {
		row["sold_as"][at]["offer"]: row["sold_as"][at]["label"]
		for row in simple._versions(doc.name)
		for at in range(len(row["sold_as"]))
	}
	if offer not in mine:
		frappe.throw(
			_("This is not one of the product's packs any more. Reload the page."), frappe.ValidationError
		)
	values = frappe._dict(frappe.parse_json(values) or {})
	figures = read_figures(values)
	sizes, weight = figures["sizes"], figures["weight"]
	source = cstr(values.source)
	if source not in MEASUREMENT_SOURCES:
		source = ""
	if (weight or any(sizes)) and not source:
		frappe.throw(_("Say how you know the size and weight."), frappe.ValidationError)
	fields = {
		**dict(zip(SIZES, sizes, strict=True)),
		"dimension_uom": figures["size_unit"],
		"gross_weight": weight,
		"weight_uom": figures["weight_unit"],
		"measurement_source": source if weight or any(sizes) else None,
		"fragile": cint(values.fragile),
	}
	colleague = source == "Measured" and check_in_measures.who_measured(
		doc.name, sizes, figures["size_unit"], weight, figures["weight_unit"]
	)
	same = [name for name, label in mine.items() if label == mine[offer]] if cint(every_version) else [offer]
	for name in same:
		if frappe.db.exists(DOCTYPE, name):
			record = frappe.get_doc(DOCTYPE, name)
		else:
			record = frappe.get_doc({"doctype": DOCTYPE, "sellable_offer": name})
		record.update(fields)
		record.flags.measured_at_check_in = colleague or None
		record.save()
	return read(doc.name)


def read_figures(values):
	"""Three sizes together or none, and a weight, as typed, each with its unit. Used at check-in too."""
	values = frappe._dict(frappe.parse_json(values) or {})
	sizes = [_figure(size) for size in (list(values.sizes or []) + [None] * 3)[:3]]
	if any(sizes) and not all(sizes):
		frappe.throw(_("Give the length, the width and the height together."), frappe.ValidationError)
	weight = _figure(values.weight)
	return {
		"sizes": sizes,
		"size_unit": cstr(values.size_unit) if any(sizes) else None,
		"weight": weight,
		"weight_unit": cstr(values.weight_unit) if weight else None,
	}


def _figure(value):
	"""A number as typed, with a comma for thousands or a point for decimals. Empty is no answer."""
	text = cstr(value).replace(",", "").strip()
	if not text:
		return None
	try:
		number = float(text)
	except ValueError:
		number = 0
	if not 0 < number < 1_000_000:
		frappe.throw(_("Write the size and weight in figures, such as 12.5."), frappe.ValidationError)
	return number


def usual_units(of):
	if of == "size":
		return _units((LENGTH_CATEGORY,), LENGTH_UNITS)
	return _units(WEIGHT_CATEGORIES, WEIGHT_UNITS)


def _units(categories, usual):
	"""The usual units of a kind that this site has, or all it has when it has none of the usual."""
	names = frappe.get_all("UOM", filters={"category": ["in", categories], "enabled": 1}, pluck="name")
	return [name for name in usual if name in names] or sorted(names)


def _ruler_photos(product):
	"""Check-in photos taken beside a ruler or tape. They are for this, and never shown to customers."""
	return frappe.get_all(
		"PIM Check In Photo",
		filters={
			"parenttype": check_in.DOCTYPE,
			"slot": ["in", check_in.NOT_FOR_CUSTOMERS],
			"parent": [
				"in",
				frappe.get_all(check_in.DOCTYPE, filters={"product_model": product}, pluck="name") or [""],
			],
		},
		pluck="file_url",
	)
