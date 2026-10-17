# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Load approved snapshots and local mappings, then build a WooCommerce plan.

The plan is computed. It is not stored, and it is not a remote publication.
"""

import frappe
from frappe import _

from cetech_pim.publication.snapshots import latest_snapshot, snapshot_is_current
from cetech_pim.publication.sync_log import append_sync_log
from cetech_pim.publication.woocommerce.transform import WooCommerceAdapter

CREATE_ROLES = frozenset({"PIM Manager", "System Manager"})


def preflight_woocommerce_plan(profile_name):
	"""Return the deterministic plan. This writes nothing."""
	return WooCommerceAdapter().to_provider_plan(_spec(profile_name))


def prepare_woocommerce_plan(profile_name):
	"""Build the plan and record a local ledger row."""
	_require_manager()
	plan = preflight_woocommerce_plan(profile_name)
	profile = frappe.get_doc("PIM WooCommerce Publication Profile", profile_name)
	event = "Provider Plan Prepared" if plan["transformable"] else "Provider Plan Blocked"
	status = "Prepared" if plan["transformable"] else "Failed"
	append_sync_log(
		event_type=event,
		status=status,
		external_instance=profile.external_instance,
		sales_surface=profile.sales_surface,
		listing=_first_listing(profile),
		payload_hash=plan["provider_document_hash"],
		retryable=0 if plan["transformable"] else 1,
		error_code=None if plan["transformable"] else "provider_plan_blocked",
		error_message=None if plan["transformable"] else _blocked_message(plan),
	)
	return plan


def _spec(profile_name):
	profile = frappe.get_doc("PIM WooCommerce Publication Profile", profile_name)
	snapshots = []
	for row in sorted(profile.participating_listings or [], key=lambda item: item.listing or ""):
		if not row.listing:
			continue
		latest = latest_snapshot(row.listing)
		current = bool(latest and snapshot_is_current(latest))
		payload = None
		if latest and latest.canonical_payload:
			payload = frappe.parse_json(latest.canonical_payload)
		snapshots.append(
			{
				"name": latest.name if latest else None,
				"snapshot_key": latest.snapshot_key if latest else None,
				"payload_hash": latest.payload_hash if latest else None,
				"current": current,
				"payload": payload,
			}
		)
	family_code = None
	for row in snapshots:
		family_code = ((row.get("payload") or {}).get("product") or {}).get("family_code")
		if family_code:
			break
	return {
		"adapter_contract": WooCommerceAdapter.adapter_contract,
		"topology": profile.topology,
		"profile": profile.name,
		"variant_dimensions": _variant_dimensions(family_code),
		"mappings": _mappings(profile, snapshots),
		"snapshots": snapshots,
	}


def _variant_dimensions(family_code):
	if not family_code or not frappe.db.exists("PIM Product Family", family_code):
		return []
	family = frappe.get_doc("PIM Product Family", family_code)
	rows = []
	for row in family.family_attributes or []:
		if not int(row.variant_dimension or 0) or not row.attribute:
			continue
		name = frappe.db.get_value("PIM Attribute", row.attribute, "attribute_name")
		rows.append({"attribute_code": row.attribute, "attribute_name": name or row.attribute})
	rows.sort(key=lambda item: item["attribute_code"])
	return rows


def _mappings(profile, snapshots):
	instance = profile.external_instance
	locale = profile.locale
	categories = {}
	media = {}
	listings = {}
	products = {}
	for row in snapshots:
		payload = row.get("payload") or {}
		for code in _category_codes(payload):
			categories.setdefault(code, _category_mapping(instance, code, locale))
		for asset_code in _asset_codes(payload):
			media.setdefault(
				asset_code, _named_mapping(instance, "PIM Media Asset", asset_code, "media", locale)
			)
		listing = (payload.get("listing") or {}).get("listing")
		if listing:
			entity = "variation" if profile.topology == "Variable" else "product"
			listings[listing] = _named_mapping(instance, "PIM Listing", listing, entity, locale)
		product_code = (payload.get("product") or {}).get("product_model_code")
		if product_code:
			products[product_code] = _named_mapping(
				instance, "PIM Product Model", profile.product_model, "product", locale
			)
	return {"categories": categories, "media": media, "listings": listings, "products": products}


def _category_codes(payload):
	taxonomy = payload.get("taxonomy") or {}
	codes = [node.get("category_code") for node in taxonomy.get("primary_category_path") or []]
	codes.extend(node.get("category_code") for node in taxonomy.get("additional_categories") or [])
	return [code for code in codes if code]


def _asset_codes(payload):
	return [row.get("asset_code") for row in payload.get("media") or [] if row.get("asset_code")]


def _category_mapping(instance, category_code, locale):
	name = frappe.db.get_value("PIM Category", {"category_code": category_code}, "name")
	if not name:
		return {}
	return _named_mapping(instance, "PIM Category", name, "category", locale)


def _named_mapping(instance, doctype, internal_name, entity_type, locale):
	"""Prefer the listing locale, then a locale-blank mapping on the same instance."""
	for candidate in (locale, None):
		found = frappe.db.get_value(
			"PIM External Entity Mapping",
			{
				"external_instance": instance,
				"internal_doctype": doctype,
				"internal_name": internal_name,
				"external_entity_type": entity_type,
				"locale": candidate,
			},
			"external_id",
		)
		if found:
			return {"external_id": found}
	return {}


def _first_listing(profile):
	rows = [row.listing for row in profile.participating_listings or [] if row.listing]
	return sorted(rows)[0] if rows else None


def _blocked_message(plan):
	messages = [row.get("message") for row in plan.get("blocking_dependencies") or [] if row.get("message")]
	return " ".join(messages) or "Provider plan is not transformable."


def _require_manager():
	if frappe.session.user == "Administrator":
		return
	if CREATE_ROLES.intersection(frappe.get_roles()):
		return
	frappe.throw(_("Only a PIM Manager can prepare a WooCommerce plan."), frappe.PermissionError)
