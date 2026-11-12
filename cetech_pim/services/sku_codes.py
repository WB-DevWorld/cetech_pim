# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The PIM's own permanent code for each SKU, and the store SKU built from it.

Every PIM SKU receives one code of the form ``CT-000001`` when it is first
saved. The code never changes and is never given to another SKU, also after
the first one is disabled or deleted. The ERPNext Item is still created in
ERPNext and linked; this code does not replace the Item code inside ERPNext.

The number comes from one counter row that only moves up. A save locks that
row until it is committed, so two saves can never read the same number. If a
save fails, its number goes back with the rest of that save and was never
issued. A number that is somehow already on a SKU is stepped over, and a
unique column on the SKU is the last guard.

Two saves at the very same moment: the second waits for the first. Where the
database then finds the counter changed under the second save (MariaDB 11.8
does, error 1020), it refuses that save and Frappe shows its usual "Another
transaction is blocking this one. Please try again in a few seconds." The
next try gets the next number. Frappe's own document numbering behaves the
same way on that database, and it runs before this code does.

``store_sku_for`` is the one place that decides what a shop is given as SKU.
The single stock unit of a SKU answers with the SKU's own code. Every other
pack of it answers with the code, a short pack unit and the quantity:
``CT-000123-BX50`` is a box of 50. The offer stores the answer, the
publication contract carries it, and the provider plan only reads it.
"""

import re
from decimal import Decimal, InvalidOperation

import frappe
from frappe import _
from frappe.utils import cint

CODE_PREFIX = "CT-"
CODE_DIGITS = 6
CODE_PATTERN = re.compile(r"^CT-\d{6}$")
# Not "CT-": a naming series with that prefix would share the row.
SERIES_KEY = "CETECH-PIM-SKU-CODE"
HIGHEST_NUMBER = 10**CODE_DIGITS - 1
# Example products (services/examples.py) take their codes from the top of the range, with a
# counter of their own, so that loading and removing examples leaves no gap in the real codes.
EXAMPLE_SERIES_KEY = "CETECH-PIM-SKU-CODE-EXAMPLE"
EXAMPLE_FIRST_NUMBER = 990001

# What a pack can be called on an offer, and how that reads in a store SKU. The Select on
# PIM Sellable Offer lists exactly these names. They are words for a pack, not ERPNext UOMs,
# and choosing one claims no stock conversion.
PACK_UNITS = {
	"Box": "BX",
	"Carton": "CTN",
	"Pack": "PK",
	"Bag": "BG",
	"Roll": "RL",
	"Bundle": "BDL",
	"Set": "ST",
	"Pair": "PR",
	"Dozen": "DZ",
	"Case": "CS",
	"Drum": "DR",
	"Bucket": "BKT",
	"Tin": "TN",
	"Bottle": "BTL",
	"Sachet": "SCH",
	"Pallet": "PLT",
}
DEFAULT_PACK_CODE = "PK"
_PACK_CODES_BY_LOWER_NAME = {name.lower(): code for name, code in PACK_UNITS.items()}


def format_sku_code(number):
	return f"{CODE_PREFIX}{int(number):0{CODE_DIGITS}d}"


def ensure_code_counter():
	"""Create the counter row, never below a code that already exists. Safe to run again."""
	highest = 0
	highest_example = EXAMPLE_FIRST_NUMBER - 1
	if frappe.db.table_exists("PIM SKU") and frappe.db.has_column("PIM SKU", "sku_code"):
		for code in frappe.db.sql_list(
			"select sku_code from `tabPIM SKU` where sku_code like %s", (f"{CODE_PREFIX}%",)
		):
			if code and CODE_PATTERN.match(code):
				number = int(code[len(CODE_PREFIX) :])
				if number >= EXAMPLE_FIRST_NUMBER:
					highest_example = max(highest_example, number)
				else:
					highest = max(highest, number)
	# One statement each, so two processes starting at once cannot both insert or lower a row.
	for key, value in ((SERIES_KEY, highest), (EXAMPLE_SERIES_KEY, highest_example)):
		frappe.db.sql(
			"""
			insert into `tabSeries` (`name`, `current`) values (%s, %s)
			on duplicate key update `current` = greatest(`current`, values(`current`))
			""",
			(key, value),
		)


def allocate_sku_code(example=False):
	"""Take the next code. The counter row stays locked until this save commits or rolls back.

	``example`` takes it from the example range, CT-990001 and up, and leaves the real counter alone.
	"""
	key = EXAMPLE_SERIES_KEY if example else SERIES_KEY
	lock = "select `current` from `tabSeries` where `name` = %s for update"
	current = frappe.db.sql(lock, (key,))
	if not current:
		# Install and migrate create the row. This is only for a site that has never run either.
		ensure_code_counter()
		current = frappe.db.sql(lock, (key,))
	number = cint(current[0][0]) + 1
	# Normally the first number is free. This only steps when the counter was set back by hand
	# or by a partial restore, so that a code already on a SKU is never offered again.
	while number <= HIGHEST_NUMBER and frappe.db.sql(
		"select 1 from `tabPIM SKU` where sku_code = %s limit 1", (format_sku_code(number),)
	):
		number += 1
	if number > HIGHEST_NUMBER:
		frappe.throw(
			_(
				"Every code from CT-000001 to CT-999999 has been given out. The code format has to be extended."
			),
			frappe.ValidationError,
		)
	frappe.db.sql("update `tabSeries` set `current` = %s where `name` = %s", (number, key))
	return format_sku_code(number)


def assign_sku_code(doc):
	"""Give a new SKU its code and keep an existing code exactly as it is.

	A value typed or sent for a new SKU is ignored, and a change to an existing
	code is undone: the code is given, not entered.
	"""
	stored = None
	if not doc.is_new():
		stored = frappe.db.get_value("PIM SKU", doc.name, "sku_code")
	if stored:
		doc.sku_code = stored
		return
	# The flag is set only by services/examples.py while it loads the example products.
	if frappe.flags.get("pim_example_codes"):
		doc.sku_code = allocate_sku_code(example=True)
	else:
		doc.sku_code = allocate_sku_code()


def store_sku_for(sku_code, offer=None):
	"""The SKU a shop is given for one offer of one PIM SKU.

	``offer`` is anything with ``get``: an offer document or a plain dict with
	``quantity``, ``pack_unit``, ``erp_uom`` and ``base_uom``.
	"""
	if not sku_code:
		return None
	pack = pack_code_for(offer)
	return f"{sku_code}-{pack}" if pack else sku_code


def pack_code_for(offer):
	"""The part after the SKU code: ``BX50``. None for the single stock unit.

	The unit is the offer's Pack Unit when one is chosen, else its ERP UOM when
	that is not the stock unit itself, else ``PK``. One stock unit with no pack
	unit is the item as it is, and has no suffix.
	"""
	if not offer:
		return None
	quantity = _quantity_text(offer.get("quantity"))
	unit = (offer.get("pack_unit") or "").strip()
	erp_uom = (offer.get("erp_uom") or "").strip()
	if erp_uom and erp_uom == (offer.get("base_uom") or "").strip():
		erp_uom = ""
	if not unit and not erp_uom and quantity in ("", "1"):
		return None
	if unit or erp_uom:
		code = unit_code(unit or erp_uom)
	else:
		code = DEFAULT_PACK_CODE
	return f"{code}{quantity}"


def unit_code(name):
	"""Short capital letters for a pack or unit name: Box is BX, Half Yard is HY, Yard is YRD."""
	known = _PACK_CODES_BY_LOWER_NAME.get((name or "").strip().lower())
	if known:
		return known
	words = re.findall(r"[A-Za-z0-9]+", name or "")
	if not words:
		return DEFAULT_PACK_CODE
	if len(words) > 1:
		return "".join(word[0] for word in words)[:3].upper()
	word = words[0].upper()
	return (word[0] + re.sub(r"[AEIOU]", "", word[1:]))[:3]


def _quantity_text(value):
	"""A quantity as it reads in a code: 50, 0.5. No trailing zeros."""
	if value is None or value == "":
		return ""
	try:
		number = Decimal(str(value))
	except (InvalidOperation, ValueError):
		return ""
	text = format(number.normalize(), "f")
	return text.rstrip("0").rstrip(".") if "." in text else text
