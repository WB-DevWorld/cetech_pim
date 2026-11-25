# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Listing readiness and editorial freshness. No price, stock, or valuation columns."""

import frappe
from frappe import _

from cetech_pim.pim.report._queries import add_equals, require_report


def execute(filters=None):
	require_report("PIM Listing")
	filters = filters or {}
	columns = [
		{
			"label": _("Listing"),
			"fieldname": "name",
			"fieldtype": "Link",
			"options": "PIM Listing",
			"width": 150,
		},
		{
			"label": _("Offer"),
			"fieldname": "sellable_offer",
			"fieldtype": "Link",
			"options": "PIM Sellable Offer",
			"width": 140,
		},
		{
			"label": _("Surface"),
			"fieldname": "sales_surface",
			"fieldtype": "Link",
			"options": "PIM Sales Surface",
			"width": 140,
		},
		{
			"label": _("Instance"),
			"fieldname": "external_instance",
			"fieldtype": "Link",
			"options": "PIM External Instance",
			"width": 140,
		},
		{"label": _("Environment"), "fieldname": "environment", "fieldtype": "Data", "width": 120},
		{
			"label": _("Language"),
			"fieldname": "locale",
			"fieldtype": "Link",
			"options": "Language",
			"width": 90,
		},
		{"label": _("Readiness"), "fieldname": "listing_readiness", "fieldtype": "Data", "width": 110},
		{
			"label": _("Readiness Summary"),
			"fieldname": "readiness_summary",
			"fieldtype": "Small Text",
			"width": 360,
		},
		{
			"label": _("Blocking Issue Count"),
			"fieldname": "blocking_issue_count",
			"fieldtype": "Int",
			"width": 140,
		},
		{
			"label": _("Editorial State"),
			"fieldname": "editorial_state",
			"fieldtype": "Link",
			"options": "Workflow State",
			"width": 140,
		},
		{"label": _("Approval Current"), "fieldname": "approval_current", "fieldtype": "Check", "width": 120},
		{
			"label": _("Last Evaluation"),
			"fieldname": "last_readiness_evaluation",
			"fieldtype": "Datetime",
			"width": 160,
		},
	]
	conditions = []
	values = {}
	for key, column in (
		("environment", "instance.environment"),
		("external_system", "instance.external_system"),
		("external_instance", "instance.name"),
		("sales_surface", "listing.sales_surface"),
		("locale", "listing.locale"),
		("listing_readiness", "listing.listing_readiness"),
		("editorial_state", "listing.editorial_state"),
		("approval_current", "listing.approval_current"),
	):
		add_equals(conditions, values, column, key, filters)
	where = " and ".join(conditions)
	if where:
		where = "where " + where
	data = frappe.db.sql(
		f"""
		select
			listing.name,
			listing.sellable_offer,
			listing.sales_surface,
			instance.name as external_instance,
			instance.environment,
			listing.locale,
			listing.listing_readiness,
			listing.readiness_summary,
			listing.blocking_issue_count,
			listing.editorial_state,
			listing.approval_current,
			listing.last_readiness_evaluation
		from `tabPIM Listing` listing
		left join `tabPIM Sales Surface` surface on surface.name = listing.sales_surface
		left join `tabPIM External Instance` instance on instance.name = surface.external_instance
		{where}
		order by listing.modified desc, listing.name asc
		""",
		values,
		as_dict=True,
	)
	return columns, data
