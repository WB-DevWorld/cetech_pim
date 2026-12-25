# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Who or what said a product's detail, and when (D68).

Every value on a product, and on a version of it, keeps where it came from: a person typed it, a
person accepted the AI's suggestion, a sheet, an ERPNext Item. It is kept by the record itself when
it is saved, so no page, sheet or call can leave it out or give another answer. Only a value that is
new or changed is marked; one that stays the same keeps its mark. A value from before D68 has none,
and the PIM does not guess one.

The mark is for whoever checks a product. It is no part of what is approved: it is not in the sealed
copy, does not count as a change to the product and is not sent to any shop.
"""

from contextlib import contextmanager

import frappe
from frappe import _
from frappe.utils import cstr, format_date, get_fullname, now_datetime

from cetech_pim.services.attributes import never_answered
from cetech_pim.services.product_changes import _held_value

PERSON = "A person"
AI = "AI proposal"
AI_CHANGED = "AI proposal, changed"
PHOTOS = "Check-in photos"
SHEET = "Sheet"
ERP_ITEM = "ERPNext Item"

FIELDS = ("value_source", "value_set_by", "value_set_on")
CHECKER_ROLES = frozenset({"PIM Reviewer", "PIM Manager", "System Manager"})


@contextmanager
def said_by(source):
	"""What is saved inside this block came from ``source``."""
	before = frappe.flags.pim_value_source
	frappe.flags.pim_value_source = source
	try:
		yield
	finally:
		frappe.flags.pim_value_source = before


def mark(doc, table):
	"""Mark each value of ``table`` that this save adds or changes; the others keep the mark they had."""

	def value_of(row):
		if never_answered(row):
			return None
		kind = frappe.db.get_value("PIM Attribute", row.attribute, "data_type", cache=True)
		return row.attribute, _held_value(kind, row)

	previous = doc.get_doc_before_save()
	held = {value_of(row): row for row in (previous.get(table) if previous else None) or []}
	by_the_app = frappe.flags.in_patch or frappe.flags.in_migrate or frappe.flags.in_install
	source = frappe.flags.pim_value_source or (SHEET if frappe.flags.in_import else PERSON)
	now = now_datetime()
	for row in doc.get(table) or []:
		value = value_of(row)
		if value in held:
			marks = [held[value].get(field) for field in FIELDS]
		elif value is None or by_the_app:
			marks = [None, None, None]
		else:
			marks = [source, frappe.session.user, now]
		for field, said in zip(FIELDS, marks, strict=True):
			row.set(field, said)


def in_words(rows):
	"""Where the values of one detail came from, for whoever checks the product; else an empty text.

	Also empty while one of them is from before D68: the answer would leave that one out.
	"""
	if not rows or not all(row.get("value_source") for row in rows):
		return ""
	if frappe.session.user != "Administrator" and not CHECKER_ROLES & set(frappe.get_roles()):
		return ""
	return " ".join(dict.fromkeys(_sentence(row) for row in rows))


def _sentence(row):
	words = {
		PERSON: _("Filled in by {0} on {1}."),
		AI: _("Suggested by the AI, accepted by {0} on {1}."),
		AI_CHANGED: _("Suggested by the AI, changed and accepted by {0} on {1}."),
		PHOTOS: _("Read from the check-in photos by the AI, accepted by {0} on {1}."),
		SHEET: _("From a sheet, imported by {0} on {1}."),
		ERP_ITEM: _("From the ERPNext Item, brought in by {0} on {1}."),
	}
	return words[row.value_source].format(get_fullname(row.value_set_by), format_date(row.value_set_on))


def of_proposal(product, evidence, changed=False):
	"""``AI``, ``AI_CHANGED``, or ``PHOTOS`` where the AI read the value from the check-in photos.

	``evidence``: the names of the pieces of evidence the proposal gives for the value.
	"""
	if changed:
		return AI_CHANGED
	names = [name for name in cstr(evidence).split(",") if name]
	rows = frappe.get_all(
		"PIM Product Evidence", filters={"name": ["in", names or [""]]}, fields=["file_url", "source"]
	)
	photos = frappe.get_all(
		"PIM Check In Photo",
		filters={
			"parenttype": "PIM Check In",
			"parent": [
				"in",
				frappe.get_all("PIM Check In", filters={"product_model": product}, pluck="name") or [""],
			],
		},
		pluck="file_url",
	)
	from cetech_pim.services.check_in import words_source

	taken = {url for url in photos if url}
	if any(row.file_url in taken or (taken and row.source == words_source()) for row in rows):
		return PHOTOS
	return AI
