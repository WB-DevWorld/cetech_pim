# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The PIM's own permanent code for each SKU, and the store SKU built from it.

Every PIM SKU receives one code of the form ``PIM-000001`` when it is first
saved. The prefix is one and the same for every company and every product
(D32): the code says nothing, not even who owns the item. Codes given before
20 Dec 2026 began with ``CT-``; they stay valid and are never changed, and
numbers are counted across both prefixes, so no number is given twice. The code never changes and is never given to another SKU, also after
the first one is disabled or deleted. An ERPNext Item made in ERPNext keeps
its own code. An Item the PIM makes (`services/items.py`, when PIM Settings allows it) takes this
code as its Item code.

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

A pack is given a code of its own from the same counter, in the same form.
One stock unit of a SKU is the item itself and carries the SKU's own code. Any
other quantity is a pack: it gets the next free code when the offer is first
saved as a pack, and keeps it. No code says what is inside. What a code stands
for is read from the offer, never from the letters of the code. The offer stores
its Store SKU, the publication contract carries it, and a store plan only reads it.

A company that sells an item is given a code of its own for it, its company SKU,
from the same counter and in the same form (D73, `services/company_skus.py`). The
item keeps its one PIM code and its one ERPNext Item. So a number stands for one
thing only, whether that is an item, a pack or a company's SKU of an item.
"""

import re
from decimal import Decimal, InvalidOperation

import frappe
from frappe import _
from frappe.utils import cint

CODE_PREFIX = "PIM-"
# Codes given before D32 (20 Dec 2026). Still valid, never given again.
OLD_PREFIXES = ("CT-",)
ALL_PREFIXES = (CODE_PREFIX, *OLD_PREFIXES)
CODE_DIGITS = 6
CODE_PATTERN = re.compile(r"^(?:PIM|CT)-\d{6}$")
# Not "PIM-" or "CT-": a naming series with that prefix would share the row.
SERIES_KEY = "CETECH-PIM-SKU-CODE"
HIGHEST_NUMBER = 10**CODE_DIGITS - 1
# Example products (services/examples.py) take their codes from the top of the range, with a
# counter of their own, so that loading and removing examples leaves no gap in the real codes.
EXAMPLE_SERIES_KEY = "CETECH-PIM-SKU-CODE-EXAMPLE"
EXAMPLE_FIRST_NUMBER = 990001

# What a pack can be called on an offer. The Select on PIM Sellable Offer lists exactly these
# names. They are words for staff, not ERPNext UOMs: choosing one claims no stock conversion,
# and no part of any code is made from them.
PACK_UNITS = (
	"Box",
	"Carton",
	"Pack",
	"Bag",
	"Roll",
	"Bundle",
	"Set",
	"Pair",
	"Dozen",
	"Case",
	"Drum",
	"Bucket",
	"Tin",
	"Bottle",
	"Sachet",
	"Pallet",
)


# Every column a code from the counter is kept in. A number in any of them is never given again.
_CODE_COLUMNS = (
	("PIM SKU", "sku_code"),
	("PIM Sellable Offer", "store_sku"),
	("PIM Company SKU", "code"),
	("PIM Company Pack SKU", "code"),
)


def format_sku_code(number):
	return f"{CODE_PREFIX}{int(number):0{CODE_DIGITS}d}"


def ensure_code_counter():
	"""Create the counter row, never below a code that already exists. Safe to run again."""
	highest = 0
	highest_example = EXAMPLE_FIRST_NUMBER - 1
	# Codes live on SKUs, for packs on offers, and for a company that sells an item on its company SKU.
	for doctype, column in _CODE_COLUMNS:
		if not frappe.db.table_exists(doctype) or not frappe.db.has_column(doctype, column):
			continue
		for code in frappe.db.sql_list(
			f"select `{column}` from `tab{doctype}` where `{column}` like %s or `{column}` like %s",
			tuple(f"{prefix}%" for prefix in ALL_PREFIXES),
		):
			if code and CODE_PATTERN.match(code):
				number = code_number(code)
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

	``example`` takes it from the example range, PIM-990001 and up, and leaves the real counter alone.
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
	# or by a partial restore, so that a code already on a SKU or a pack is never offered again.
	while number <= HIGHEST_NUMBER and _number_in_use(number):
		number += 1
	if number > HIGHEST_NUMBER:
		frappe.throw(
			_(
				"Every code from PIM-000001 to PIM-999999 has been given out. The code format has to be extended."
			),
			frappe.ValidationError,
		)
	frappe.db.sql("update `tabSeries` set `current` = %s where `name` = %s", (number, key))
	return format_sku_code(number)


def code_number(code):
	"""The number in a code, whichever prefix it was given with: PIM-000012 and CT-000012 give 12."""
	return int(code.rsplit("-", 1)[1])


def _number_in_use(number):
	"""True when this number is on a SKU, a pack or a company SKU under any prefix, old or new."""
	codes = tuple(f"{prefix}{int(number):0{CODE_DIGITS}d}" for prefix in ALL_PREFIXES)
	for doctype, column in _CODE_COLUMNS:
		# A record type of a newer release has no table until that release has been migrated.
		if not frappe.db.table_exists(doctype) or not frappe.db.has_column(doctype, column):
			continue
		if frappe.db.sql(
			f"select 1 from `tab{doctype}` where `{column}` in %s limit 1",
			(codes,),
		):
			return True
	return False


def is_example_code(code):
	"""True for a code from the example range, PIM-990001 and up (CT-990001 and up before D32)."""
	if not code or not CODE_PATTERN.match(code):
		return False
	return code_number(code) >= EXAMPLE_FIRST_NUMBER


def assign_sku_code(doc):
	"""Give a new SKU its code and keep an existing code exactly as it is.

	A value typed or sent for a new SKU is ignored, and a change to an existing
	code is undone: the code is given, not entered.
	"""
	# `services/items.make_item_for_sku` gave the code already, because the Item is named after it.
	if doc.is_new() and doc.flags.get("sku_code_given") and doc.sku_code:
		return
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


def is_single_unit(offer):
	"""True when an offer is one stock unit of its item: the item itself, not a pack."""
	return _quantity_text((offer or {}).get("quantity")) in ("", "1")


def store_sku_for(sku_code, offer=None):
	"""The Store SKU that follows from the item alone: its own code, for one stock unit.

	A pack answers None here. Its code is given once by `allocate_pack_code` and stored on the
	offer; it cannot be worked out from anything.
	"""
	if not sku_code:
		return None
	return sku_code if is_single_unit(offer) else None


def allocate_pack_code(sku_code=None):
	"""The next free code, for a pack. A pack of an example item takes it from the example range."""
	return allocate_sku_code(example=is_example_code(sku_code))


def allocate_company_code(sku_code=None):
	"""The next free code, for a company that sells an item. For an example item, from the example range."""
	return allocate_sku_code(example=is_example_code(sku_code))


def is_plain_code(value):
	"""True for a code as the PIM gives it: PIM- (or, given before D32, CT-) and six digits, nothing after."""
	return bool(value and CODE_PATTERN.match(value))


def pack_key(offer):
	"""What makes two offers of one item the same pack: the quantity and what the pack is called.

	One stock unit is the same thing whatever it is called. This key is compared, never shown,
	and is no part of any code.
	"""
	if not offer or is_single_unit(offer):
		return ("1", "")
	unit = (offer.get("pack_unit") or "").strip()
	erp_uom = (offer.get("erp_uom") or "").strip()
	if erp_uom and erp_uom == (offer.get("base_uom") or "").strip():
		erp_uom = ""
	return (_quantity_text(offer.get("quantity")), (unit or erp_uom).lower())


def _quantity_text(value):
	"""A quantity as plain text: 50, 0.5. No trailing zeros."""
	if value is None or value == "":
		return ""
	try:
		number = Decimal(str(value))
	except (InvalidOperation, ValueError):
		return ""
	text = format(number.normalize(), "f")
	return text.rstrip("0").rstrip(".") if "." in text else text
