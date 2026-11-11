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
The publication contract carries its answer; the provider plan only reads it.
"""

import re

import frappe
from frappe import _
from frappe.utils import cint

CODE_PREFIX = "CT-"
CODE_DIGITS = 6
CODE_PATTERN = re.compile(r"^CT-\d{6}$")
# Not "CT-": a naming series with that prefix would share the row.
SERIES_KEY = "CETECH-PIM-SKU-CODE"
HIGHEST_NUMBER = 10**CODE_DIGITS - 1


def format_sku_code(number):
	return f"{CODE_PREFIX}{int(number):0{CODE_DIGITS}d}"


def ensure_code_counter():
	"""Create the counter row, never below a code that already exists. Safe to run again."""
	highest = 0
	if frappe.db.table_exists("PIM SKU") and frappe.db.has_column("PIM SKU", "sku_code"):
		for code in frappe.db.sql_list(
			"select sku_code from `tabPIM SKU` where sku_code like %s", (f"{CODE_PREFIX}%",)
		):
			if code and CODE_PATTERN.match(code):
				highest = max(highest, int(code[len(CODE_PREFIX) :]))
	# One statement, so two processes starting at once cannot both insert or lower the row.
	frappe.db.sql(
		"""
		insert into `tabSeries` (`name`, `current`) values (%s, %s)
		on duplicate key update `current` = greatest(`current`, values(`current`))
		""",
		(SERIES_KEY, highest),
	)


def allocate_sku_code():
	"""Take the next code. The counter row stays locked until this save commits or rolls back."""
	lock = "select `current` from `tabSeries` where `name` = %s for update"
	current = frappe.db.sql(lock, (SERIES_KEY,))
	if not current:
		# Install and migrate create the row. This is only for a site that has never run either.
		ensure_code_counter()
		current = frappe.db.sql(lock, (SERIES_KEY,))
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
	frappe.db.sql("update `tabSeries` set `current` = %s where `name` = %s", (number, SERIES_KEY))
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
	doc.sku_code = allocate_sku_code()


def store_sku_for(sku_code, offer=None):
	"""The SKU a shop is given for one offer of one PIM SKU.

	Today every offer of a SKU answers with the SKU's own code. Pack offers get
	their own suffix in plan step 6; that rule belongs here and nowhere else.
	"""
	del offer
	return sku_code or None
