# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The barcode, size and weight taken at check-in, with the goods in hand (D57).

Whoever unpacks the goods has the pack, a tape and a scale in front of them; whoever finishes the
product later has not. So the barcode can be scanned with the phone or typed, and the pack measured
and weighed, beside the photos. No AI is used: a scanned barcode is read by the phone itself.

They wait on the check-in. The barcode finds goods that are here already, before anything is
photographed. The size and weight stand ready in the boxes of the product's pack
(`pack_sizes.read`), and a person saves them there; the pack then says who measured it and when.

Off until **Barcode and Size with Photos** is ticked in PIM Settings.
"""

import re

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt, format_date, get_fullname, today

CHECK_IN = "PIM Check In"
SWITCH = "measure_at_check_in"
SIZES = ("pack_length", "pack_width", "pack_height")


def switched_on():
	return bool(cint(frappe.db.get_single_value("PIM Settings", SWITCH)))


# ---------------------------------------------------------------- barcodes


def clean_barcode(code):
	"""The digits of a product barcode, or an error that says what is wrong. Empty stays empty."""
	from cetech_pim.services.check_in import barcode_is_whole

	digits = re.sub(r"[\s-]", "", cstr(code))
	if not digits:
		return ""
	if not re.fullmatch(r"\d{8}|\d{12,14}", digits):
		frappe.throw(
			_("A product barcode has 8, 12, 13 or 14 digits. Copy the digits printed under it."),
			frappe.ValidationError,
		)
	if not barcode_is_whole(digits):
		frappe.throw(
			_("One digit of the barcode is wrong. Compare it with the pack, or scan it again."),
			frappe.ValidationError,
		)
	return digits


def ways_to_write(barcode):
	"""The same barcode as other records may hold it: UPC-A is an EAN-13 that starts with 0."""
	if len(barcode) == 12:
		return [barcode, "0" + barcode]
	if len(barcode) == 13 and barcode.startswith("0"):
		return [barcode, barcode[1:]]
	return [barcode]


def barcode_of(doc):
	"""What a person scanned or typed comes before what the AI read."""
	return cstr(doc.get("pack_barcode")) or cstr(doc.read_barcode)


# ---------------------------------------------------------------- on the page Start from photos


def for_page(doc=None):
	"""What `check_in.state` adds while the switch is on. Nothing while it is off."""
	if not switched_on():
		return {}
	from cetech_pim.services import pack_sizes

	doc = doc or frappe._dict()
	return {
		"measures": {
			"barcode": doc.pack_barcode or "",
			**_figures(doc),
			"size_units": pack_sizes.usual_units("size"),
			"weight_units": pack_sizes.usual_units("weight"),
		}
	}


def _figures(doc):
	return {
		"sizes": [flt(doc.get(field)) or None for field in SIZES],
		"size_unit": doc.get("pack_size_unit") or "",
		"weight": flt(doc.get("pack_weight")) or None,
		"weight_unit": doc.get("pack_weight_unit") or "",
		"measured": _("Measured by {0} on {1}").format(
			get_fullname(doc.pack_measured_by), format_date(doc.pack_measured_on)
		)
		if doc.get("pack_measured_by")
		else "",
	}


@frappe.whitelist()
def look_up(barcode):
	"""The barcode as it is kept, and the goods that have it. Asked before the first photo, too."""
	from cetech_pim.services import check_in

	check_in._require_may_add()
	_require_on()
	barcode = clean_barcode(barcode)
	return {"barcode": barcode, "same": check_in.same_goods(barcode=barcode)}


@frappe.whitelist(methods=["POST"])
def save_barcode(check_in, barcode=None):
	from cetech_pim.services import check_in as page

	_require_on()
	doc = page._open(check_in, lock=True)
	doc.pack_barcode = clean_barcode(barcode)
	page._save(doc)
	return page.state(doc.name)


@frappe.whitelist(methods=["POST"])
def save_sizes(check_in, values):
	"""Keep what was measured. Every box empty takes it away again."""
	from cetech_pim.services import check_in as page
	from cetech_pim.services import pack_sizes

	_require_on()
	doc = page._open(check_in, lock=True)
	fields = pack_sizes.read_figures(values)
	before = _figures(doc)
	doc.update(
		dict(
			zip(
				(*SIZES, "pack_size_unit", "pack_weight", "pack_weight_unit"),
				(*fields["sizes"], fields["size_unit"], fields["weight"], fields["weight_unit"]),
				strict=True,
			)
		)
	)
	if not (any(fields["sizes"]) or fields["weight"]):
		doc.pack_measured_by = doc.pack_measured_on = None
	elif {**_figures(doc), "measured": ""} != {**before, "measured": ""}:
		doc.pack_measured_by, doc.pack_measured_on = frappe.session.user, today()
	page._save(doc)
	return page.state(doc.name)


# ---------------------------------------------------------------- on the product


def _latest(product, filled):
	"""The newest check-in of the product that has one of these fields."""
	fields = ["name", *SIZES, "pack_size_unit", "pack_weight", "pack_weight_unit"]
	fields += ["pack_measured_by", "pack_measured_on", "pack_barcode", "read_barcode", "read_versions"]
	for row in frappe.get_all(
		CHECK_IN, filters={"product_model": product}, fields=fields, order_by="creation desc", limit=20
	):
		if any(row.get(field) for field in filled):
			return row
	return None


def measured_pack(product):
	"""The pack as measured at check-in, for the boxes of a pack that has no size yet, or None."""
	row = switched_on() and _latest(product, ("pack_length", "pack_weight"))
	return _figures(row) if row else None


def who_measured(product, sizes, size_unit, weight, weight_unit):
	"""``(user, date)`` when exactly these figures were measured at check-in, else None.

	Someone at a desk may save what a colleague measured; the pack then names the colleague.
	"""
	row = switched_on() and _latest(product, ("pack_length", "pack_weight"))
	if not row or not row.pack_measured_by:
		return None
	mine = _figures(row)
	same = (
		[flt(size) for size in sizes] == [flt(size) for size in mine["sizes"]]
		and flt(weight) == flt(mine["weight"])
		and (not any(sizes) or size_unit == mine["size_unit"])
		and (not weight or weight_unit == mine["weight_unit"])
	)
	return (row.pack_measured_by, row.pack_measured_on) if same else None


def product_barcode(product):
	"""The barcode of the product's pack, for the box of its stock item. Empty where versions were
	seen, because it belongs to one of them and only a person knows which."""
	row = _latest(product, ("pack_barcode", "read_barcode"))
	return barcode_of(row) if row and not cstr(row.read_versions).strip() else ""


def _require_on():
	if not switched_on():
		frappe.throw(
			_("Barcode and size with photos is switched off. A PIM Manager switches it on in PIM Settings."),
			frappe.ValidationError,
		)
