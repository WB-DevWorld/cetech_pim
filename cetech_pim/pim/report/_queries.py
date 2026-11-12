# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Shared guards for PIM script reports. Reports only read."""

import frappe
from frappe import _


def require_report(doctype):
	if not frappe.has_permission(doctype, "report"):
		frappe.throw(
			_("Your login may not see reports on {0}. Ask a PIM Manager if it should.").format(doctype),
			frappe.PermissionError,
		)


def add_equals(conditions, values, column, key, filters):
	value = (filters or {}).get(key)
	if value in (None, ""):
		return
	conditions.append(f"{column} = %({key})s")
	values[key] = value
