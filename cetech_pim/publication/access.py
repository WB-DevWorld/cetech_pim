# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Native read checks for one catalogue record.

The check uses permission metadata for the named row. It does not load the
document body until that same row is allowed. A missing row is not a
permission denial.
"""

import frappe
from frappe import _

from cetech_pim.services.read_once import once

_FILE_FIELDS = ("is_private", "attached_to_doctype", "attached_to_name")


def read_authorized(doctype, name):
	"""Return the named document, or None when that row does not exist.

	An existing row the current user cannot read raises PermissionError and
	does not return the document.
	"""
	if not name:
		return None
	return once(("record", doctype, name), lambda: _read_authorized(doctype, name))


def _read_authorized(doctype, name):
	row = frappe.db.get_value(doctype, name, _permission_fields(doctype), as_dict=True)
	if not row:
		return None
	if not _metadata_readable(doctype, row):
		frappe.throw(
			_("Your login may not open this record. Ask a PIM Manager if it should."), frappe.PermissionError
		)
	return frappe.get_doc(doctype, row.name)


def _metadata_readable(doctype, row, user=None):
	user = user or frappe.session.user
	if user == "Administrator":
		return True
	document = frappe.get_doc({"doctype": doctype})
	document.update(row)
	return bool(
		frappe.permissions.has_permission(
			doctype,
			"read",
			doc=document,
			user=user,
			print_logs=False,
		)
	)


def _permission_fields(doctype):
	meta = frappe.get_meta(doctype)
	fields = ["name", "owner"]
	for df in meta.get_link_fields():
		if df.ignore_user_permissions or df.fieldname in fields:
			continue
		fields.append(df.fieldname)
	if doctype == "File":
		for fieldname in _FILE_FIELDS:
			if meta.has_field(fieldname) and fieldname not in fields:
				fields.append(fieldname)
	return fields


SNAPSHOT = "PIM Publication Snapshot"


def snapshot_permission_row(filters, order_by=None):
	"""Permission metadata for one publication snapshot, without its canonical payload.

	``filters`` is the snapshot's name or a filter. Used by the PIM before a snapshot is read
	or reused, and by a store app before it builds anything from one.
	"""
	return frappe.db.get_value(
		SNAPSHOT, filters, _permission_fields(SNAPSHOT), order_by=order_by, as_dict=True
	)


def snapshot_metadata_readable(row, user=None):
	"""Apply native snapshot permissions to metadata already loaded for this read."""
	return _metadata_readable(SNAPSHOT, row, user=user)
