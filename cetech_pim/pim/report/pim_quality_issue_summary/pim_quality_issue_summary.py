# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Grouped quality issues. This report does not resolve or edit them."""

import frappe
from frappe import _

from cetech_pim.pim.report._queries import add_equals, require_report


def execute(filters=None):
	require_report("PIM Quality Issue")
	filters = filters or {}
	columns = [
		{
			"label": _("What Is Wrong"),
			"fieldname": "quality_rule",
			"fieldtype": "Link",
			"options": "PIM Quality Rule",
			"width": 280,
		},
		{"label": _("How Many"), "fieldname": "issue_count", "fieldtype": "Int", "width": 90},
		{"label": _("Must Be Fixed"), "fieldname": "blocks_readiness", "fieldtype": "Check", "width": 130},
		{"label": _("How Serious"), "fieldname": "severity", "fieldtype": "Data", "width": 100},
		{"label": _("About"), "fieldname": "entity_doctype", "fieldtype": "Data", "width": 100},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 100},
		{"label": _("First Seen"), "fieldname": "first_seen", "fieldtype": "Datetime", "width": 160},
		{"label": _("Last Seen"), "fieldname": "last_seen", "fieldtype": "Datetime", "width": 160},
	]
	conditions = []
	values = {}
	for key in ("entity_doctype", "quality_rule", "severity", "status", "blocks_readiness"):
		add_equals(conditions, values, key, key, filters)
	where = " and ".join(conditions)
	if where:
		where = "where " + where
	data = frappe.db.sql(
		f"""
		select
			entity_doctype,
			quality_rule,
			severity,
			status,
			blocks_readiness,
			count(*) as issue_count,
			min(first_seen) as first_seen,
			max(last_seen) as last_seen
		from `tabPIM Quality Issue`
		{where}
		group by entity_doctype, quality_rule, severity, status, blocks_readiness
		order by blocks_readiness desc, issue_count desc, entity_doctype asc, quality_rule asc, severity asc
		""",
		values,
		as_dict=True,
	)
	return columns, data
