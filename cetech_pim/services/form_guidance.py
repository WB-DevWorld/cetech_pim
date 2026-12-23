# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Read-only Desk guidance. Nothing here saves a catalogue record."""

import json

import frappe
from frappe import _

from cetech_pim.services.attributes import attribute_requirement_met
from cetech_pim.services.catalogue_guidance import (
	PREFILL_DEFERRED,
	actions_for,
	review_lines,
	specification_assessment,
)

VALUE_KEYS = (
	"attribute",
	"value_text",
	"value_long_text",
	"value_integer",
	"value_decimal",
	"value_boolean",
	"value_date",
	"value_option",
	"measurement_value",
	"measurement_uom",
	"value_link_name",
	"value_url",
)


def _parse_rows(value_rows):
	if isinstance(value_rows, str):
		if not value_rows:
			return []
		value_rows = json.loads(value_rows)
	if not isinstance(value_rows, list):
		return []
	cleaned = []
	for row in value_rows:
		if not isinstance(row, dict):
			continue
		item = {}
		for key in VALUE_KEYS:
			if key in row:
				item[key] = row.get(key)
		if item.get("attribute"):
			cleaned.append(item)
	return cleaned


@frappe.whitelist()
def family_attribute_query(doctype, txt, searchfield, start, page_len, filters):
	"""Link query for a new attribute row. Existing rows are not removed."""
	filters = frappe._dict(filters or {})
	family_name = filters.get("product_family")
	if not family_name or not frappe.has_permission("PIM Product Family", "read", doc=family_name):
		return []
	family = frappe.get_doc("PIM Product Family", family_name)
	names = []
	seen = set()
	for row in family.family_attributes or []:
		# A variant dimension differs by item and is entered on each SKU, so it is not offered here.
		if int(row.variant_dimension or 0):
			continue
		if row.attribute and row.attribute not in seen:
			seen.add(row.attribute)
			names.append(row.attribute)
	if not names:
		return []
	query_filters = {"name": ["in", names], "enabled": 1}
	text = (txt or "").replace("%", "").strip()
	list_kwargs = {
		"filters": query_filters,
		"fields": ["name", "attribute_name", "data_type"],
		"order_by": "attribute_name asc",
		"start": int(start or 0),
		"page_length": int(page_len or 20),
	}
	if text:
		list_kwargs["or_filters"] = [
			["PIM Attribute", "name", "like", f"%{text}%"],
			["PIM Attribute", "attribute_name", "like", f"%{text}%"],
		]
	rows = frappe.get_list("PIM Attribute", **list_kwargs)
	return [[row.name, row.attribute_name, row.data_type] for row in rows]


@frappe.whitelist()
def read_specification_guidance(product_family, value_rows=None):
	"""Which required specifications have no answered row. This does not save."""
	if not product_family:
		return {
			"missing": [],
			"assessed": False,
			"prefill": "deferred",
			"reason": PREFILL_DEFERRED,
		}
	if not frappe.has_permission("PIM Product Family", "read", doc=product_family):
		frappe.throw(
			_("Your login may not open this product family. Ask a PIM Manager if it should."),
			frappe.PermissionError,
		)
	family = frappe.get_doc("PIM Product Family", product_family)
	names = [row.attribute for row in family.family_attributes or [] if row.attribute]
	attributes = {}
	if names:
		for row in frappe.get_list(
			"PIM Attribute",
			filters={"name": ["in", names]},
			fields=["name", "attribute_name", "data_type", "enabled"],
		):
			attributes[row.name] = row
	present = _parse_rows(value_rows)
	grouped = {}
	for row in present:
		grouped.setdefault(row["attribute"], []).append(row)
	schema = []
	answered = set()
	variant_dimensions = []
	for schema_row in family.family_attributes or []:
		attribute = attributes.get(schema_row.attribute)
		if not attribute:
			continue
		if int(schema_row.variant_dimension or 0):
			# Asked of each SKU, not of the product. The product's own check reports a SKU that lacks it.
			variant_dimensions.append(attribute.attribute_name or schema_row.attribute)
			continue
		data_type = attribute.data_type
		schema.append(
			{
				"attribute": schema_row.attribute,
				"required": int(schema_row.required or 0),
				"attribute_name": attribute.attribute_name,
				"data_type": data_type,
				"enabled": int(attribute.enabled or 0),
			}
		)
		if attribute_requirement_met(data_type, grouped.get(schema_row.attribute, [])):
			answered.add(schema_row.attribute)
	assessment = specification_assessment(schema, answered, names, attributes.keys())
	return {
		"missing": assessment["missing"],
		"assessed": assessment["assessed"],
		"family_attributes": len(names),
		"variant_dimensions": variant_dimensions,
		"prefill": "deferred",
		"reason": PREFILL_DEFERRED,
	}


def _own_submission(document):
	"""True when the signed-in person sent this record for review and the rule is on."""
	from cetech_pim.services.review import submitted_by_current_user

	return submitted_by_current_user(document)


def _change_request(document, state):
	"""Who sent this record back with Request Changes, when, and what they wrote.

	Shown while the record is being worked on again. It is cleared when the record is sent
	for review the next time.
	"""
	if state != "Enrichment" or not document.get("changes_requested_by"):
		return None
	return {
		"by": frappe.utils.get_fullname(document.changes_requested_by) or document.changes_requested_by,
		"on": frappe.utils.format_datetime(document.changes_requested_on)
		if document.changes_requested_on
		else "",
		"reason": document.get("changes_requested_reason") or "",
	}


def _listings_waiting(product_model):
	"""How many listings of a product wait for review and for approval.

	A listing is reviewed and approved on its own. Team 2's pilot (24 and 25 Nov 2026) twice
	reviewed a product and left its listing waiting, and nothing on the product said so.
	Counted only for someone who may read listings, and only among those they may read.
	"""
	if not frappe.has_permission("PIM Listing", "read"):
		return None
	waiting = {}
	for key, state in (("review", "Ready for Review"), ("approval", "Reviewed")):
		waiting[key] = len(
			frappe.get_list(
				"PIM Listing",
				filters={"product_model": product_model, "editorial_state": state, "enabled": 1},
				pluck="name",
				limit_page_length=0,
			)
		)
	return waiting


# Who sends a product for review (Begin Enrichment, Submit for Review), and so is told what to check on
# an imported one. A PIM Manager has neither step; the panel tells them whose turn it is.
PRODUCT_WORKERS = frozenset({"PIM Editor"})


def _imported_note(document):
	"""Where and when a product nobody has worked on yet was taken in, for the person who works on it.

	Only while the mark says Imported, not yet refined, and only for a PIM Editor: they check it and
	send it for review. The store is named as the PIM names it (its External
	Instance); the PIM names no store app screen (checker's W23, 30 Nov 2026).
	"""
	from cetech_pim.services.imported import IMPORTED

	if document.get("imported_state") != IMPORTED:
		return None
	if frappe.session.user != "Administrator" and not PRODUCT_WORKERS.intersection(frappe.get_roles()):
		return None
	store = None
	if document.get("imported_from"):
		store = (
			frappe.db.get_value("PIM External Instance", document.imported_from, "instance_name")
			or document.imported_from
		)
	taken_in_on = document.get("imported_on")
	return {
		"store": store or "",
		"on": frappe.utils.format_date(taken_in_on) if taken_in_on else "",
	}


@frappe.whitelist()
def read_review_guidance(editorial_state=None, record_kind=None, is_new=0, name=None):
	"""Next review sentence for the signed-in roles. This does not change workflow.

	Roles come from the session. A saved name is read from the document. The
	client cannot supply a role or an approval-current flag.
	"""
	kind = record_kind if record_kind in ("product", "listing") else "product"
	doctype = "PIM Listing" if kind == "listing" else "PIM Product Model"
	unsaved = bool(int(is_new or 0))
	state = editorial_state or "Draft"
	approval_current = None
	own_submission = False
	change_request = None
	listings_waiting = None
	imported_note = None
	if name and not unsaved:
		if not frappe.has_permission(doctype, "read", doc=name):
			frappe.throw(_("You cannot read this record."), frappe.PermissionError)
		document = frappe.get_doc(doctype, name)
		state = document.editorial_state or "Draft"
		if state in ("Ready for Review", "Reviewed"):
			own_submission = bool(_own_submission(document))
		if state == "Approved" and document.meta.has_field("approval_current"):
			approval_current = bool(document.approval_current)
		change_request = _change_request(document, state)
		if kind == "product":
			listings_waiting = _listings_waiting(name)
			imported_note = _imported_note(document)
	roles = frappe.get_roles()
	return {
		"state": state,
		"actions": actions_for(state, roles, own_submission),
		"approval_current": approval_current,
		"own_submission": own_submission,
		"change_request": change_request,
		"listings_waiting": listings_waiting,
		"imported": imported_note,
		"lines": review_lines(
			state,
			roles,
			record_kind=kind,
			is_new=unsaved,
			approval_current=approval_current,
			own_submission=own_submission,
		),
	}


@frappe.whitelist()
def read_listing_status(name):
	"""Separate listing approval, product freshness, and combined preparation."""
	if not name or not frappe.has_permission("PIM Listing", "read", doc=name):
		frappe.throw(
			_("Your login may not open this listing. Ask a PIM Manager if it should."), frappe.PermissionError
		)
	listing = frappe.get_doc("PIM Listing", name)
	from cetech_pim.services.listings import listing_readiness

	readiness = listing_readiness(listing)
	listing_current = (
		listing.editorial_state == "Approved"
		and int(listing.approved_revision or 0) == int(listing.editorial_revision or 0)
		and readiness.ready
	)
	facts = {
		"editorial_state": listing.editorial_state,
		"listing_approval_current": listing_current,
		"listing_readiness": readiness.state,
		"not_ready_because": [str(reason) for reason in readiness.reasons],
		"product_unreadable": True,
		"product_approval_current": False,
		"eligible": False,
		"reasons": [],
	}
	if listing.product_model and frappe.has_permission(
		"PIM Product Model", "read", doc=listing.product_model
	):
		from cetech_pim.services.review import evaluate_publication_eligibility

		result = evaluate_publication_eligibility(listing.name)
		facts.update(
			{
				"product_unreadable": False,
				"product_approval_current": bool(result.product_approval_current),
				"listing_approval_current": bool(result.listing_approval_current),
				"listing_readiness": result.listing_readiness,
				"eligible": bool(result.eligible),
				"reasons": [str(reason) for reason in result.reasons],
			}
		)
	from cetech_pim.services.catalogue_guidance import listing_status_lines

	return {
		"lines": listing_status_lines(facts),
		"facts": facts,
		"names_in_english": _names_in_english(listing.name),
	}


# The order in which the panel names them: as the staff guide's words come.
NAME_KINDS = ("attribute", "option", "unit", "offer")


def _names_in_english(listing_name):
	"""The names this listing leaves in English, for its panel: ``[{"kind", "name"}]``.

	None when a record behind the listing cannot be read by this person; the panel then says
	nothing about names rather than something that may not be true.
	"""
	from cetech_pim.publication.contract import names_left_in_english

	messages = len(frappe.local.message_log or [])
	try:
		fell_back = names_left_in_english(listing_name)
	except (frappe.PermissionError, frappe.DoesNotExistError, frappe.ValidationError):
		# A refusal while reading is not a message for this person: the panel is only guidance.
		frappe.local.message_log = (frappe.local.message_log or [])[:messages]
		return None
	rows = [
		{"kind": entry.get("kind"), "name": entry.get("name") or entry.get("code") or ""}
		for entry in fell_back
		if entry.get("kind") in NAME_KINDS
	]
	return sorted(rows, key=lambda row: NAME_KINDS.index(row["kind"]))
