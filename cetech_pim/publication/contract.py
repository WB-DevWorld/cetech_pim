# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Build the channel-independent publication envelope for one Listing.

The envelope is the catalogue lane. It carries presentation, taxonomy,
attributes, media metadata, packaging, and an ERP identity reference.
It does not carry price, stock, valuation, tax, or accounting.

Role separation stays as Phase 7 left it. This module does not require the
reviewer and the approver to be different people.
"""

import frappe
from frappe import _

from cetech_pim.publication import CONTRACT_NAME, CONTRACT_VERSION
from cetech_pim.publication.canonical import as_bool, as_decimal, as_integer

FORBIDDEN_SECRET_KEYS = frozenset(
	{
		"password",
		"api" + "_key",
		"api" + "_secret",
		"consumer" + "_key",
		"consumer" + "_secret",
		"authori" + "zation",
		"access" + "_token",
		"refresh" + "_token",
		"private" + "_key",
		"session" + "_cookie",
	}
)


def build_publication_contract(listing_name):
	"""Return the canonical dict for an existing Listing.

	Callers that create an official snapshot must already have checked
	eligibility. This function does not fall back from the listing locale to
	en-GH, and it does not open a connection.
	"""
	listing = frappe.get_doc("PIM Listing", listing_name)
	offer = frappe.get_doc("PIM Sellable Offer", listing.sellable_offer)
	sku = frappe.get_doc("PIM SKU", offer.sku)
	product = frappe.get_doc("PIM Product Model", sku.product_model)
	surface = frappe.get_doc("PIM Sales Surface", listing.sales_surface)
	instance = frappe.get_doc("PIM External Instance", surface.external_instance)
	system = frappe.get_doc("PIM External System", instance.external_system)
	content = _content_for_locale(product.name, listing.locale)
	family = frappe.get_doc("PIM Product Family", product.product_family)
	return {
		"contract": {"contract_name": CONTRACT_NAME, "contract_version": CONTRACT_VERSION},
		"target": _target(system, instance, surface, listing),
		"listing": _listing(listing, surface),
		"product": _product(product, family),
		"offer": _offer(offer),
		"content": _content(content),
		"taxonomy": _taxonomy(product),
		"attributes": _attributes(product, family),
		"media": _media(product.name),
		"logistics": _logistics(sku.name, offer.name),
		"erp_reference": _erp_reference(offer),
	}


def assert_no_secrets(payload):
	"""Reject credential-shaped keys. Customer copy may say "password"."""
	if isinstance(payload, str):
		payload = frappe.parse_json(payload)
	found = sorted(_forbidden_keys(payload))
	if found:
		frappe.throw(
			_("Publication payload contains a forbidden credential field: {0}.").format(", ".join(found)),
			frappe.ValidationError,
		)


def _forbidden_keys(value):
	found = set()
	if isinstance(value, dict):
		for key, child in value.items():
			if str(key).lower() in FORBIDDEN_SECRET_KEYS:
				found.add(str(key).lower())
			found.update(_forbidden_keys(child))
	elif isinstance(value, list):
		for child in value:
			found.update(_forbidden_keys(child))
	return found


def _target(system, instance, surface, listing):
	return {
		"external_system_code": system.system_code,
		"external_instance_code": instance.instance_code,
		"environment": instance.environment,
		"sales_surface_code": surface.surface_code,
		"surface_kind": surface.surface_kind,
		"locale": listing.locale,
		"audiences": _audience_codes(listing),
	}


def _listing(listing, surface):
	return {
		"listing": listing.name,
		"enabled": bool(int(listing.enabled or 0)),
		"locale": listing.locale,
		"audience_codes": _audience_codes(listing),
		"sales_surface_code": surface.surface_code,
	}


def _product(product, family):
	return {
		"product_model_code": product.product_model_code,
		"product_name": product.product_name,
		"brand": product.brand or None,
		"manufacturer_model": product.manufacturer_model or None,
		"family_code": family.family_code,
		"family_name": family.family_name,
	}


def _offer(offer):
	return {
		"offer_code": offer.offer_code,
		"display_label": offer.display_label,
		"quantity": as_decimal(offer.quantity),
		"base_uom": offer.base_uom,
		"offer_mapping": offer.offer_mapping,
		"erp_uom": offer.erp_uom or None,
		"erp_conversion_factor": as_decimal(offer.erp_conversion_factor),
		"minimum_quantity": as_decimal(offer.minimum_quantity),
		"multiple_of": as_decimal(offer.multiple_of),
	}


def _content_for_locale(product_model, locale):
	name = frappe.db.get_value(
		"PIM Localized Content",
		{"product_model": product_model, "locale": locale},
		"name",
	)
	if not name:
		frappe.throw(
			_("Listing locale {0} has no localized content. en-GH is not used as a substitute.").format(
				locale
			),
			frappe.ValidationError,
		)
	return frappe.get_doc("PIM Localized Content", name)


def _content(content):
	benefits = sorted(
		((int(row.sort_order or 0), row.benefit_text or "") for row in content.benefits or []),
		key=lambda item: (item[0], item[1]),
	)
	return {
		"locale": content.locale,
		"title": content.title or None,
		"short_description": content.short_description or None,
		"long_description": content.long_description or None,
		"benefits": [text for _order, text in benefits],
		"applications_text": content.applications_text or None,
		"seo_title": content.seo_title or None,
		"meta_description": content.meta_description or None,
		"slug": content.slug or None,
	}


def _taxonomy(product):
	additional = []
	for row in product.additional_categories or []:
		if row.category:
			additional.append(_category_node(row.category))
	additional.sort(key=lambda item: item["category_code"])
	applications = []
	for row in product.applications or []:
		if not row.application:
			continue
		code, label = frappe.db.get_value(
			"PIM Application",
			row.application,
			["application_code", "application_name"],
		)
		applications.append({"application_code": code, "application_name": label})
	applications.sort(key=lambda item: item["application_code"])
	primary = _category_path(product.primary_category) if product.primary_category else []
	return {
		"primary_category_code": primary[-1]["category_code"] if primary else None,
		"primary_category_path": primary,
		"additional_categories": additional,
		"applications": applications,
	}


def _category_path(name):
	nodes = []
	seen = set()
	current = name
	while current and current not in seen:
		seen.add(current)
		nodes.append(_category_node(current))
		current = frappe.db.get_value("PIM Category", current, "parent_pim_category")
	nodes.reverse()
	return nodes


def _category_node(name):
	code, label = frappe.db.get_value("PIM Category", name, ["category_code", "category_name"])
	return {"category_code": code, "category_name": label}


def _attributes(product, family):
	grouped = {}
	for row in product.attribute_values or []:
		if row.attribute:
			grouped.setdefault(row.attribute, []).append(row)
	ordered = sorted(
		(row for row in family.family_attributes or [] if row.attribute),
		key=lambda row: (int(row.sort_order or 0), row.attribute),
	)
	seen = set()
	emitted = []
	for schema in ordered:
		seen.add(schema.attribute)
		emitted.extend(_attribute_entries(schema.attribute, grouped.get(schema.attribute) or []))
	for attribute in sorted(set(grouped) - seen):
		emitted.extend(_attribute_entries(attribute, grouped[attribute]))
	return emitted


def _attribute_entries(attribute_name, rows):
	if not rows:
		return []
	meta = frappe.db.get_value(
		"PIM Attribute",
		attribute_name,
		["attribute_code", "attribute_name", "data_type"],
		as_dict=True,
	)
	if not meta:
		return []
	built = [_one_attribute(meta, row) for row in rows]
	if len(built) == 1:
		return built
	return sorted(built, key=lambda item: json_sort_key(item.get("option_code") or item.get("value")))


def _one_attribute(meta, row):
	value, unit, option_code = _typed_value(meta.data_type, row)
	return {
		"attribute_code": meta.attribute_code,
		"attribute_name": meta.attribute_name,
		"data_type": meta.data_type,
		"value": value,
		"unit": unit,
		"option_code": option_code,
	}


def _typed_value(data_type, row):
	if data_type == "Text":
		return row.value_text or None, None, None
	if data_type == "Long Text":
		return row.value_long_text or None, None, None
	if data_type == "Integer":
		return as_integer(row.value_integer), None, None
	if data_type == "Decimal":
		return as_decimal(row.value_decimal), None, None
	if data_type == "Boolean":
		return as_bool(row.value_boolean), None, None
	if data_type == "Date":
		return str(row.value_date) if row.value_date else None, None, None
	if data_type in {"Select", "Multi Select"}:
		option_code = None
		if row.value_option:
			option_code = frappe.db.get_value("PIM Attribute Option", row.value_option, "option_code")
		return option_code, None, option_code
	if data_type == "Measurement":
		return as_decimal(row.measurement_value), row.measurement_uom or None, None
	if data_type == "Link":
		if not row.value_link_doctype and not row.value_link_name:
			return None, None, None
		return {"doctype": row.value_link_doctype, "name": row.value_link_name}, None, None
	if data_type == "URL":
		return row.value_url or None, None, None
	return None, None, None


def _media(product_model):
	"""Publish only placements the media service already counts as usable."""
	from cetech_pim.services.media import load_media_state, placement_counts

	placements, assets, roles = load_media_state(product_model)
	entries = []
	for row in placements:
		if not int(row.enabled or 0):
			continue
		asset_row = assets.get(row.media_asset)
		role = roles.get(row.media_role)
		if not asset_row or not role or not placement_counts(asset_row, role):
			continue
		asset = frappe.db.get_value(
			"PIM Media Asset",
			row.media_asset,
			[
				"asset_code",
				"asset_kind",
				"source_type",
				"file",
				"external_url",
				"file_name",
				"file_type",
				"is_private",
				"content_hash",
			],
			as_dict=True,
		)
		if not asset:
			continue
		private = bool(int(asset.is_private or 0))
		file_backed = asset.source_type == "Frappe File"
		entries.append(
			{
				"asset_code": asset.asset_code,
				"media_role": row.media_role,
				"asset_kind": asset.asset_kind,
				"sort_order": int(row.sort_order or 0),
				"source_type": asset.source_type,
				"file": asset.file or None,
				"external_url": asset.external_url or None,
				"file_name": asset.file_name or None,
				"file_type": asset.file_type or None,
				"is_private": private,
				"content_hash": asset.content_hash or None,
				"export_required": bool(file_backed and private),
			}
		)
	entries.sort(key=lambda item: (item["sort_order"], item["media_role"] or "", item["asset_code"] or ""))
	return entries


def _logistics(sku, offer):
	"""PIM dimensions and package weight only.

	ERPNext Item weight is operational reference data. It is not part of the
	catalogue hash, so an Item weight edit does not look like a catalogue change.
	"""
	return {"sku": _sku_logistics(sku), "offer": _offer_logistics(offer)}


def _sku_logistics(sku):
	if not frappe.db.exists("PIM SKU Logistics", sku):
		return None
	row = frappe.db.get_value(
		"PIM SKU Logistics",
		sku,
		["length", "width", "height", "dimension_uom"],
		as_dict=True,
	)
	return {
		"length": as_decimal(row.length),
		"width": as_decimal(row.width),
		"height": as_decimal(row.height),
		"dimension_uom": row.dimension_uom or None,
	}


def _offer_logistics(offer):
	if not frappe.db.exists("PIM Offer Logistics", offer):
		return None
	row = frappe.db.get_value(
		"PIM Offer Logistics",
		offer,
		[
			"package_length",
			"package_width",
			"package_height",
			"dimension_uom",
			"gross_weight",
			"weight_uom",
			"fragile",
			"fulfillment_class",
			"special_handling",
			"special_handling_notes",
		],
		as_dict=True,
	)
	return {
		"package_length": as_decimal(row.package_length),
		"package_width": as_decimal(row.package_width),
		"package_height": as_decimal(row.package_height),
		"dimension_uom": row.dimension_uom or None,
		"gross_weight": as_decimal(row.gross_weight),
		"weight_uom": row.weight_uom or None,
		"fragile": bool(int(row.fragile or 0)),
		"fulfillment_class": row.fulfillment_class or None,
		"special_handling": bool(int(row.special_handling or 0)),
		"special_handling_notes": row.special_handling_notes or None,
	}


def _erp_reference(offer):
	return {
		"item_code": offer.item_code,
		"stock_uom": offer.base_uom,
		"erp_uom": offer.erp_uom or None,
		"erp_conversion_factor": as_decimal(offer.erp_conversion_factor),
	}


def _audience_codes(listing):
	return sorted({row.audience for row in listing.listing_audiences or [] if row.audience})


def json_sort_key(value):
	if value is None:
		return ""
	if isinstance(value, dict):
		return str(sorted(value.items()))
	return str(value)
