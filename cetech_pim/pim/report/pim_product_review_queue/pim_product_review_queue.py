# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Human review queues. Approved but stale stays Approved and is not a new workflow state."""

import frappe
from frappe import _

from cetech_pim.pim.report._queries import add_equals, add_own_limits, require_report

QUEUES = {
	"Needs Enrichment": "editorial_state in ('Draft', 'Enrichment')",
	"Ready for Review": "editorial_state = 'Ready for Review'",
	"Reviewed Awaiting Approval": "editorial_state = 'Reviewed'",
	"Approved but Stale": "editorial_state = 'Approved' and ifnull(approval_current, 0) = 0",
	"All review work": (
		"editorial_state in ('Draft', 'Enrichment', 'Ready for Review', 'Reviewed') "
		"or (editorial_state = 'Approved' and ifnull(approval_current, 0) = 0)"
	),
}


def execute(filters=None):
	require_report("PIM Product Model")
	filters = filters or {}
	columns = [
		{"label": _("Product"), "fieldname": "product_name", "fieldtype": "Data", "width": 220},
		{
			"label": _("Stage"),
			"fieldname": "editorial_state",
			"fieldtype": "Link",
			"options": "Workflow State",
			"width": 140,
		},
		{
			"label": _("Ready for Checking"),
			"fieldname": "base_publication_readiness",
			"fieldtype": "Data",
			"width": 150,
		},
		{
			"label": _("Approval Still Good"),
			"fieldname": "approval_current",
			"fieldtype": "Check",
			"width": 150,
		},
		{"label": _("Last Changed"), "fieldname": "modified", "fieldtype": "Datetime", "width": 160},
		{
			"label": _("Family"),
			"fieldname": "product_family",
			"fieldtype": "Link",
			"options": "PIM Product Family",
			"width": 140,
		},
		{
			"label": _("Version"),
			"fieldname": "editorial_revision",
			"fieldtype": "Int",
			"width": 120,
		},
		{"label": _("Approved Version"), "fieldname": "approved_revision", "fieldtype": "Int", "width": 140},
		{
			"label": _("Product Code"),
			"fieldname": "name",
			"fieldtype": "Link",
			"options": "PIM Product Model",
			"width": 160,
		},
	]
	conditions = []
	values = {}
	queue = filters.get("queue") or "All review work"
	if queue not in QUEUES:
		frappe.throw(_("That review queue does not exist. Choose one from the list."))
	# In brackets: "All review work" holds an "or", and whatever else is asked for belongs to both halves.
	conditions.append(f"({QUEUES[queue]})")
	add_equals(conditions, values, "product_family", "product_family", filters)
	add_own_limits(conditions, "PIM Product Model", "tabPIM Product Model")
	where = " and ".join(conditions)
	data = frappe.db.sql(
		f"""
		select
			name, product_name, product_family, editorial_state, approval_current,
			editorial_revision, approved_revision, base_publication_readiness, modified
		from `tabPIM Product Model`
		where {where}
		order by modified desc, name asc
		""",
		values,
		as_dict=True,
	)
	return columns, data
