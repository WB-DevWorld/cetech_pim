# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Catalogue health. Counts and filters use stored fields. This report does not recalculate them."""

import frappe
from frappe import _

from cetech_pim.pim.report._queries import add_equals, require_report


def execute(filters=None):
	require_report("PIM Product Model")
	filters = filters or {}
	columns = [
		{
			"label": _("Product Model"),
			"fieldname": "name",
			"fieldtype": "Link",
			"options": "PIM Product Model",
			"width": 160,
		},
		{"label": _("Product Name"), "fieldname": "product_name", "fieldtype": "Data", "width": 180},
		{
			"label": _("Family"),
			"fieldname": "product_family",
			"fieldtype": "Link",
			"options": "PIM Product Family",
			"width": 140,
		},
		{
			"label": _("Primary Category"),
			"fieldname": "primary_category",
			"fieldtype": "Link",
			"options": "PIM Category",
			"width": 140,
		},
		{
			"label": _("Completeness Score"),
			"fieldname": "completeness_score",
			"fieldtype": "Int",
			"width": 120,
		},
		{
			"label": _("Completeness State"),
			"fieldname": "completeness_state",
			"fieldtype": "Data",
			"width": 140,
		},
		{
			"label": _("Base Readiness"),
			"fieldname": "base_publication_readiness",
			"fieldtype": "Data",
			"width": 120,
		},
		{
			"label": _("Open Issues"),
			"fieldname": "open_quality_issue_count",
			"fieldtype": "Int",
			"width": 110,
		},
		{
			"label": _("Blocking Issues"),
			"fieldname": "blocking_quality_issue_count",
			"fieldtype": "Int",
			"width": 120,
		},
		{
			"label": _("Editorial State"),
			"fieldname": "editorial_state",
			"fieldtype": "Link",
			"options": "Workflow State",
			"width": 140,
		},
		{"label": _("Approval Current"), "fieldname": "approval_current", "fieldtype": "Check", "width": 120},
		{"label": _("Modified"), "fieldname": "modified", "fieldtype": "Datetime", "width": 160},
	]
	conditions = []
	values = {}
	for key, column in (
		("product_family", "product_family"),
		("primary_category", "primary_category"),
		("completeness_state", "completeness_state"),
		("base_publication_readiness", "base_publication_readiness"),
		("editorial_state", "editorial_state"),
		("approval_current", "approval_current"),
	):
		add_equals(conditions, values, column, key, filters)
	where = " and ".join(conditions)
	if where:
		where = "where " + where
	data = frappe.db.sql(
		f"""
		select
			name, product_name, product_family, primary_category,
			completeness_score, completeness_state, base_publication_readiness,
			open_quality_issue_count, blocking_quality_issue_count,
			editorial_state, approval_current, modified
		from `tabPIM Product Model`
		{where}
		order by modified desc, name asc
		""",
		values,
		as_dict=True,
	)
	return columns, data
