# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""One quality finding per row. The summary report stays grouped."""

import frappe
from frappe import _

from cetech_pim.pim.report._queries import add_equals, require_report


def execute(filters=None):
	require_report("PIM Quality Issue")
	filters = filters or {}
	columns = [
		{
			"label": _("Finding"),
			"fieldname": "name",
			"fieldtype": "Link",
			"options": "PIM Quality Issue",
			"width": 140,
		},
		{"label": _("Entity Type"), "fieldname": "entity_doctype", "fieldtype": "Data", "width": 160},
		{
			"label": _("Entity"),
			"fieldname": "entity_name",
			"fieldtype": "Dynamic Link",
			"options": "entity_doctype",
			"width": 180,
		},
		{"label": _("Severity"), "fieldname": "severity", "fieldtype": "Data", "width": 100},
		{"label": _("Message"), "fieldname": "message", "fieldtype": "Small Text", "width": 360},
		{"label": _("Field"), "fieldname": "fieldname", "fieldtype": "Data", "width": 140},
		{
			"label": _("Attribute"),
			"fieldname": "attribute",
			"fieldtype": "Link",
			"options": "PIM Attribute",
			"width": 140,
		},
		{"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 100},
		{"label": _("Blocks Readiness"), "fieldname": "blocks_readiness", "fieldtype": "Check", "width": 130},
		{
			"label": _("Rule"),
			"fieldname": "quality_rule",
			"fieldtype": "Link",
			"options": "PIM Quality Rule",
			"width": 200,
		},
	]
	conditions = []
	values = {}
	for key in (
		"entity_doctype",
		"entity_name",
		"quality_rule",
		"severity",
		"status",
		"blocks_readiness",
	):
		add_equals(conditions, values, key, key, filters)
	where = " and ".join(conditions)
	if where:
		where = "where " + where
	data = frappe.db.sql(
		f"""
		select
			name,
			entity_doctype,
			entity_name,
			severity,
			message,
			fieldname,
			attribute,
			status,
			blocks_readiness,
			quality_rule
		from `tabPIM Quality Issue`
		{where}
		order by
			case severity
				when 'Blocking' then 0
				when 'Error' then 1
				when 'Warning' then 2
				when 'Info' then 3
				else 4
			end,
			last_seen desc,
			name asc
		""",
		values,
		as_dict=True,
	)
	return columns, data
