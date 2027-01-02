# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Catalogue health. Counts and filters use stored fields. This report does not recalculate them."""

import frappe
from frappe import _

from cetech_pim.pim.report._queries import add_equals, add_own_limits, require_report
from cetech_pim.services.google_categories import ANSWERS, answer_sql


def execute(filters=None):
	require_report("PIM Product Model")
	filters = filters or {}
	columns = [
		{"label": _("Product"), "fieldname": "product_name", "fieldtype": "Data", "width": 220},
		{
			"label": _("Ready for Checking"),
			"fieldname": "base_publication_readiness",
			"fieldtype": "Data",
			"width": 150,
		},
		{
			"label": _("Must Be Fixed"),
			"fieldname": "blocking_quality_issue_count",
			"fieldtype": "Int",
			"width": 120,
		},
		{
			"label": _("Everything Found"),
			"fieldname": "open_quality_issue_count",
			"fieldtype": "Int",
			"width": 140,
		},
		{
			"label": _("Filled In (%)"),
			"fieldname": "completeness_score",
			"fieldtype": "Int",
			"width": 120,
		},
		{
			"label": _("Stage"),
			"fieldname": "editorial_state",
			"fieldtype": "Link",
			"options": "Workflow State",
			"width": 130,
		},
		{
			"label": _("Approval Still Good"),
			"fieldname": "approval_current",
			"fieldtype": "Check",
			"width": 150,
		},
		{
			"label": _("Google Category"),
			"fieldname": "google_category",
			"fieldtype": "Link",
			"options": "PIM Google Category",
			"width": 220,
		},
		{
			"label": _("Google Category Status"),
			"fieldname": "google_category_state",
			"fieldtype": "Data",
			"width": 200,
		},
		{
			"label": _("Family"),
			"fieldname": "product_family",
			"fieldtype": "Link",
			"options": "PIM Product Family",
			"width": 140,
		},
		{
			"label": _("Category"),
			"fieldname": "primary_category",
			"fieldtype": "Link",
			"options": "PIM Category",
			"width": 140,
		},
		{
			"label": _("Everything Filled In"),
			"fieldname": "completeness_state",
			"fieldtype": "Data",
			"width": 160,
		},
		{"label": _("Last Changed"), "fieldname": "modified", "fieldtype": "Datetime", "width": 160},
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
	for key, column in (
		("product_family", "product.product_family"),
		("primary_category", "product.primary_category"),
		("completeness_state", "product.completeness_state"),
		("base_publication_readiness", "product.base_publication_readiness"),
		("editorial_state", "product.editorial_state"),
		("approval_current", "product.approval_current"),
	):
		add_equals(conditions, values, column, key, filters)
	_google_condition(conditions, values, filters)
	add_own_limits(conditions, "PIM Product Model", "product")
	where = " and ".join(conditions)
	if where:
		where = "where " + where
	data = frappe.db.sql(
		f"""
		select
			product.name, product.product_name, product.product_family, product.primary_category,
			product.completeness_score, product.completeness_state, product.base_publication_readiness,
			product.open_quality_issue_count, product.blocking_quality_issue_count,
			product.editorial_state, product.approval_current, product.google_category,
			{answer_sql()} google_category_state, product.modified
		from `tabPIM Product Model` product
		left join `tabPIM Google Category` google on google.name = product.google_category
		{where}
		order by product.modified desc, product.name asc
		""",
		values,
		as_dict=True,
	)
	summary = _google_summary(data)
	for row in data:
		row.google_category_state = _(row.google_category_state)
	return columns, data, None, None, summary


def _google_condition(conditions, values, filters):
	"""The Google category filter: one of the answers of `google_categories.ANSWERS` (D58)."""
	state = (filters or {}).get("google_category_state")
	if state in ANSWERS:
		conditions.append(f"{answer_sql()} = %(google_category_state)s")
		values["google_category_state"] = state


def _google_summary(data):
	"""Counted from the products the report shows, so the numbers agree with the rows."""
	found = {answer: 0 for answer in ANSWERS}
	for row in data:
		found[row.google_category_state] += 1

	# The words, the answer they count, the colour when there are some, and whether 0 is worth saying.
	figures = (
		(_("In an exact Google category"), "Confirmed", "Green", True),
		(_("Products without a Google category"), "Not chosen", "Red", True),
		(_("Google category proposed, not confirmed"), "Proposed", "Orange", True),
		(_("Broad, waiting for a Manager"), "Broad, waiting for a Manager", "Orange", False),
		(_("Broad, confirmed"), "Broad, confirmed", "Blue", False),
		(_("Broad, with no reason"), "Broad, with no reason", "Orange", False),
		(_("No category fits"), "No category fits", "Blue", False),
		(_("Taken out of Google's list"), "Taken out of Google's list", "Red", False),
	)
	return [
		{
			"value": found[answer],
			"label": label,
			"datatype": "Int",
			"indicator": colour if found[answer] else "Green",
		}
		for label, answer, colour, always in figures
		if always or found[answer]
	]
