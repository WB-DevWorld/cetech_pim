# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Shared guards for PIM script reports. Reports only read."""

import frappe
from frappe import _
from frappe.desk.reportview import build_match_conditions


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


def add_own_limits(conditions, doctype, alias):
	"""Keep the SQL of a report to the records this person may open. ERPNext limits a login to some
	companies, and SQL does not ask; the lists do, so a report named products that did not open.

	A percent sign in a name is written twice here, so the SQL has to be given its values.
	"""
	limits = build_match_conditions(doctype)
	if limits:
		conditions.append(f"({limits.replace(f'`tab{doctype}`.', f'`{alias}`.')})")
