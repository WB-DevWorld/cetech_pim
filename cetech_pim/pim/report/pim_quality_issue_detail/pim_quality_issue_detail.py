# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""One quality finding per row, limited to records the current user can read.

The grouped summary report is unchanged. This report does not recalculate quality.
"""

import frappe
from frappe import _

from cetech_pim.pim.report._queries import require_report
from cetech_pim.services.quality_issue_reading import (
	ENTITY_DOCTYPES,
	SEVERITIES,
	read_detail,
)

ISSUE = "PIM Quality Issue"
STATUSES = ("Open", "Resolved")


def execute(filters=None):
	require_report(ISSUE)
	if not frappe.has_permission(ISSUE, "read"):
		frappe.throw(
			_("Your login may not read quality findings. Ask a PIM Manager if it should."),
			frappe.PermissionError,
		)
	base, severities = accepted_filters(filters or {})
	if base is None:
		return columns(), [], _("No findings match these filters.")

	def fetch_page(severity, start, limit):
		query = dict(base)
		query["severity"] = severity
		return frappe.get_list(
			ISSUE,
			filters=query,
			fields=[
				"name",
				"entity_doctype",
				"entity_name",
				"severity",
				"message",
				"fieldname",
				"attribute",
				"status",
				"blocks_readiness",
				"quality_rule",
			],
			order_by="last_seen desc, name asc",
			offset=start,
			limit=limit,
		)

	visible, more_readable, stopped_early = read_detail(
		fetch_page,
		_can_read_entity,
		_can_read_issue,
		severities,
	)
	return columns(), visible, _message(visible, more_readable, stopped_early)


def columns():
	return [
		{
			"label": _("Finding"),
			"fieldname": "name",
			"fieldtype": "Link",
			"options": ISSUE,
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


def accepted_filters(filters):
	base = {}
	entity_doctype = _choice(filters.get("entity_doctype"), ENTITY_DOCTYPES)
	if filters.get("entity_doctype") not in (None, "") and entity_doctype is None:
		return None, None
	if entity_doctype:
		base["entity_doctype"] = entity_doctype
	entity_name = _plain(filters.get("entity_name"))
	if filters.get("entity_name") not in (None, "") and entity_name is None:
		return None, None
	if entity_name:
		base["entity_name"] = entity_name
	quality_rule = _plain(filters.get("quality_rule"))
	if filters.get("quality_rule") not in (None, "") and quality_rule is None:
		return None, None
	if quality_rule:
		base["quality_rule"] = quality_rule
	status = _choice(filters.get("status"), STATUSES)
	if filters.get("status") not in (None, "") and status is None:
		return None, None
	if status:
		base["status"] = status
	blocks = filters.get("blocks_readiness")
	if blocks not in (None, ""):
		if str(blocks) not in {"0", "1"}:
			return None, None
		base["blocks_readiness"] = int(blocks)
	severity = _choice(filters.get("severity"), SEVERITIES)
	if filters.get("severity") not in (None, "") and severity is None:
		return None, None
	return base, (severity,) if severity else SEVERITIES


def _choice(value, allowed):
	if value in (None, ""):
		return None
	text = str(value).strip()
	if text not in allowed:
		return None
	return text


def _plain(value):
	if value in (None, ""):
		return None
	if not isinstance(value, str):
		return None
	text = value.strip()
	if not text or len(text) > 140 or any(ord(char) < 32 for char in text):
		return None
	return text


def _can_read_issue(name):
	return bool(frappe.has_permission(ISSUE, "read", doc=name))


def _can_read_entity(doctype, name):
	if doctype not in ENTITY_DOCTYPES:
		return False
	return bool(frappe.has_permission(doctype, "read", doc=name))


def _message(visible, more_readable, stopped_early):
	if more_readable:
		return _("More findings you can read are not shown. Narrow the filters to see a smaller set.")
	if stopped_early:
		return _(
			"This list stopped before every matching finding was checked. Narrow the filters to continue."
		)
	if not visible:
		return _("No findings are available for the records you can read.")
	return None
