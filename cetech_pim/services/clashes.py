# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Two people change the same box: the second one is told, and chooses (D63).

The page saves a box at a time and sends with it what the box held when the page was drawn
(``seen``). When the record holds something else by now, and somebody else wrote that, the box is not
saved. The answer names who and when, with both values, and the person keeps one of them. A change of
the person's own, made a moment ago or on another device, is never held against them. A page that
sends no ``seen`` is saved as before.
"""

import json

import frappe
from frappe.utils import cstr, format_datetime, get_fullname

# The newest changes of a record that are looked through for the name of who made one.
CHANGES_READ = 50


def as_read(value):
	"""A value in one form, so that what the page sends back equals what it was given."""
	if value in (None, "", [], {}):
		return ""
	if isinstance(value, dict):
		return {key: as_read(part) for key, part in sorted(value.items())}
	if isinstance(value, (list, tuple)):
		return [as_read(part) for part in value]
	if isinstance(value, (bool, int, float)):
		return f"{float(value):.9f}"
	return cstr(value).replace("\r\n", "\n").strip()


def clash(doctype, name, touched, seen, now, wanted=None):
	"""None when the box may be saved, else ``{"by", "when"}`` of the person who changed it since.

	``touched`` says of the data of one Version whether it changed this box.
	"""
	if as_read(seen) == as_read(now) or (wanted is not None and as_read(wanted) == as_read(now)):
		return None
	by, when = _who(doctype, name, touched, seen)
	if by == frappe.session.user:
		return None
	return {
		"by": get_fullname(by) if by else "",
		"when": format_datetime(when, "d MMM, HH:mm") if when else "",
	}


def field(*names):
	"""``touched`` for fields of the record itself."""
	return lambda data: any(row[0] in names for row in data.get("changed") or [])


def rows(table, is_it):
	"""``touched`` for rows of a table; ``is_it`` says of a row, or of a row's name, whether it is meant."""

	def touched(data):
		moved = [*(data.get("added") or []), *(data.get("removed") or [])]
		return any(row[0] == table and is_it(row[1]) for row in moved) or any(
			row[0] == table and is_it(row[2]) for row in data.get("row_changed") or []
		)

	return touched


def _who(doctype, name, touched, seen):
	for version in frappe.get_all(
		"Version",
		filters={"ref_doctype": doctype, "docname": cstr(name)},
		fields=["owner", "creation", "data"],
		order_by="creation desc",
		limit=CHANGES_READ,
	):
		if touched(json.loads(version.data or "{}")):
			return version.owner, version.creation
	record = frappe.db.get_value(
		doctype, name, ["owner", "creation", "modified_by", "modified"], as_dict=True
	)
	if not record:
		return None, None
	# A record that did not exist when the page was drawn: whoever made it filled the box.
	if as_read(seen) == "":
		return record.owner, record.creation
	return record.modified_by, record.modified
