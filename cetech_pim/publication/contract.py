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
from cetech_pim.publication.access import read_authorized
from cetech_pim.publication.canonical import as_bool, as_decimal, as_integer
from cetech_pim.services.name_translations import NameBook
from cetech_pim.services.offers import sold_to
from cetech_pim.services.unit_pictures import codes_for as unit_codes_for
from cetech_pim.services.version_pictures import codes_for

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


def authorize_publication_sources(listing_name):
	"""Read every catalogue record this payload consumes, before eligibility.

	A missing exact-locale content row is left for the builder. An unreadable
	row raises PermissionError here and does not assemble a payload.
	"""
	_walk(listing_name, require_content=False)


def build_publication_contract(listing_name):
	"""Return the canonical dict for an existing Listing.

	Callers that create an official snapshot must already have checked
	eligibility. This function does not fall back from the listing locale to
	en-GH, and it does not open a connection.
	"""
	return _walk(listing_name, require_content=True)


def _walk(listing_name, require_content):
	listing = _required("PIM Listing", listing_name)
	offer = _required("PIM Sellable Offer", listing.sellable_offer)
	sku = _required("PIM SKU", offer.sku)
	product = _required("PIM Product Model", sku.product_model)
	surface = _required("PIM Sales Surface", listing.sales_surface)
	instance = _required("PIM External Instance", surface.external_instance)
	system = _required("PIM External System", instance.external_system)
	family = _required("PIM Product Family", product.product_family)
	content = _authorized_content(product.name, listing.locale)
	_audience_codes(listing)
	taxonomy = _taxonomy(product)
	# The names of specifications, choices, units and the offer, in the listing's language.
	names = NameBook(listing.locale, read=read_authorized)
	attributes = _attributes(product, family, names)
	variant = _variant(sku, family, names)
	identity = _identity(sku, offer)
	offer_part = _offer(offer, names)
	media, media_choice = product_media(product.name, surface.name)
	# Only where a picture is marked with its version, so that older sealed copies stay current.
	of_version = codes_for(sku.name, product.name, media)
	variant.update(of_version)
	# The same for the way of selling it shows, such as the carton (D77).
	offer_part.update(unit_codes_for(offer, product.name, media, of_version.get("pictures_of_others", ())))
	logistics = _logistics(sku.name, offer.name, family)
	erp_reference = _erp_reference(offer)
	if content is None:
		if require_content:
			frappe.throw(
				_(
					"This listing is in the language {0}, and its product has no text in that language. Add that text on the product; text in another language is not used in its place."
				).format(listing.locale),
				frappe.ValidationError,
			)
		return None
	return {
		"contract": {"contract_name": CONTRACT_NAME, "contract_version": CONTRACT_VERSION},
		"target": _target(system, instance, surface, listing),
		"listing": _listing(listing, surface),
		"product": _product(product, family),
		"offer": offer_part,
		"content": _content(content),
		"taxonomy": taxonomy,
		"attributes": attributes,
		"variant": variant,
		"identity": identity,
		"media": media,
		# Only where this shop differs from the shared set, so that older sealed copies stay current.
		**({"media_choice": media_choice} if media_choice else {}),
		"logistics": logistics,
		"erp_reference": erp_reference,
		"names": names.summary(),
	}


def names_left_in_english(listing_name):
	"""The names a listing's catalogue snapshot would leave in English, read as the snapshot reads them.

	For the listing's panel, so that a Manager or Editor sees them before a snapshot is prepared
	(checker's W27, 30 Nov 2026: they were only in the snapshot's raw record). The same NameBook
	walks the product's specifications, the item's variant values and the offer. Empty for a
	listing in the catalogue's main language. Each entry is ``{"kind", "code", "name"}`` as in
	the payload's ``names.fell_back``.
	"""
	listing = _required("PIM Listing", listing_name)
	names = NameBook(listing.locale, read=read_authorized)
	if not names.translating or not listing.sellable_offer:
		return []
	offer = _required("PIM Sellable Offer", listing.sellable_offer)
	sku = _required("PIM SKU", offer.sku)
	product = _required("PIM Product Model", sku.product_model)
	family = _required("PIM Product Family", product.product_family)
	_attributes(product, family, names)
	_variant(sku, family, names)
	_offer(offer, names)
	return names.summary()["fell_back"]


def _required(doctype, name):
	document = read_authorized(doctype, name)
	if document:
		return document
	return frappe.get_doc(doctype, name)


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
		"google_product_category": _google_product_category(product),
	}


def _google_product_category(product):
	"""The product's Google category once a person has confirmed it (contract 1.4), else None.

	Google's number, and the path in English and in French as Google writes them. A proposal
	is not carried: it is not the catalogue's word until a person has confirmed it.
	"""
	from cetech_pim.services.google_categories import confirmed_google_category

	name = confirmed_google_category(product)
	if not name:
		return None
	category = read_authorized("PIM Google Category", name)
	if not category:
		return None
	return {
		"id": int(category.google_id),
		"path": category.path,
		"path_fr": category.path_fr or None,
	}


def google_product_category(payload):
	"""Read the Google category from a payload of any contract version: the dict, or None.

	Payloads made under contract 1.0 to 1.3 have no such key and are read as having none.
	"""
	if isinstance(payload, str):
		payload = frappe.parse_json(payload)
	product = (payload or {}).get("product") or {}
	value = product.get("google_product_category")
	return value if isinstance(value, dict) and value.get("id") is not None else None


def _offer(offer, names):
	return {
		"offer_code": offer.offer_code,
		"display_label": names.offer(offer),
		"quantity": as_decimal(offer.quantity),
		"base_uom": offer.base_uom,
		"offer_mapping": offer.offer_mapping,
		"erp_uom": offer.erp_uom or None,
		"erp_conversion_factor": as_decimal(offer.erp_conversion_factor),
		"minimum_quantity": as_decimal(offer.minimum_quantity),
		"multiple_of": as_decimal(offer.multiple_of),
		# Only where it is not for everyone (D77), so that older sealed copies stay current.
		**({"sold_to": sold_to(offer)} if sold_to(offer) else {}),
	}


def _authorized_content(product_model, locale):
	name = frappe.db.get_value(
		"PIM Localized Content",
		{"product_model": product_model, "locale": locale},
		"name",
	)
	if not name:
		return None
	return read_authorized("PIM Localized Content", name)


def _content(content):
	benefits = sorted(
		((int(row.sort_order or 0), row.benefit_text or "") for row in content.benefits or []),
		key=lambda item: (item[0], item[1]),
	)
	copy = {
		"locale": content.locale,
		"title": content.title or None,
		"short_description": content.short_description or None,
		"long_description": content.long_description or None,
		"benefits": [text for _order, text in benefits],
		"applications_text": content.applications_text or None,
		"seo_title": content.seo_title or None,
		"meta_description": content.meta_description or None,
		"search_keyword": content.get("search_keyword") or None,
		"slug": content.slug or None,
	}
	# The short description with its bold and italic, only where it has some, so that older sealed
	# copies stay current. `short_description` is always the plain words (D59).
	if content.get("short_description_html"):
		copy["short_description_html"] = content.short_description_html
	return copy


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
		application = read_authorized("PIM Application", row.application)
		if application:
			code, label = application.application_code, application.application_name
		else:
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
		category = read_authorized("PIM Category", current)
		if not category:
			break
		nodes.append({"category_code": category.category_code, "category_name": category.category_name})
		current = category.parent_pim_category
	nodes.reverse()
	return nodes


def _category_node(name):
	category = read_authorized("PIM Category", name)
	if not category:
		code, label = frappe.db.get_value("PIM Category", name, ["category_code", "category_name"])
		return {"category_code": code, "category_name": label}
	return {"category_code": category.category_code, "category_name": category.category_name}


def _attributes(product, family, names):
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
		emitted.extend(_attribute_entries(schema.attribute, grouped.get(schema.attribute) or [], names))
	for attribute in sorted(set(grouped) - seen):
		emitted.extend(_attribute_entries(attribute, grouped[attribute], names))
	return emitted


def _attribute_entries(attribute_name, rows, names):
	if not rows:
		return []
	meta = read_authorized("PIM Attribute", attribute_name)
	if not meta:
		return []
	built = [_one_attribute(meta, row, names) for row in rows]
	if len(built) == 1:
		return built
	return sorted(built, key=lambda item: json_sort_key(item.get("option_code") or item.get("value")))


def _one_attribute(meta, row, names):
	"""One specification or choice. Names are in the listing's language (1.4); codes and the unit stay as they are."""
	value, unit, option_code = _typed_value(meta.data_type, row)
	return {
		"attribute_code": meta.attribute_code,
		"attribute_name": names.attribute(meta),
		"data_type": meta.data_type,
		"value": value,
		"unit": unit,
		"unit_name": names.unit(unit),
		"unit_symbol": _unit_symbol(unit),
		"option_code": option_code,
		"option_label": _option_label(row, meta.attribute_code, names) if option_code else None,
		"option_sort_order": _option_sort_order(row) if option_code else None,
	}


def _identity(sku, offer):
	"""The item's permanent PIM code, and the SKU a shop is given for this offer.

	The ERPNext Item code stays under `erp_reference`: it is where stock and price
	come from, and it is no longer what the shop is told.
	"""
	from cetech_pim.services.sku_codes import is_single_unit, store_sku_for

	sku_code = (sku.get("sku_code") or "").strip() or None
	# The offer's stored answer wins: it stays as it was approved. One stock unit saved before
	# offers stored it carries the item's code. A pack has no code until its offer is saved.
	stored = (offer.get("store_sku") or "").strip()
	return {
		"sku_code": sku_code,
		"store_sku": stored or store_sku_for(sku_code, offer),
		"pack_unit": (offer.get("pack_unit") or "").strip() or None,
		"single_unit": is_single_unit(offer),
	}


def _unit_symbol(unit):
	"""The short form ERPNext keeps for a unit, such as L or V. None when it has none."""
	if not unit or not frappe.get_meta("UOM").has_field("symbol"):
		return None
	symbol = frappe.db.get_value("UOM", unit, "symbol")
	return (symbol or "").strip() or None


def _option_label(row, attribute_code, names):
	"""The words staff chose for a Select option, in the listing's language. The code stays the stable identity."""
	if not row.value_option:
		return None
	option = read_authorized("PIM Attribute Option", row.value_option)
	label = (option.option_label or "").strip() if option else ""
	return names.option(option, attribute_code, label or None)


def _option_sort_order(row):
	"""Where staff placed this option among the others. Zero when no order was given."""
	if not row.value_option:
		return None
	option = read_authorized("PIM Attribute Option", row.value_option)
	try:
		return int(option.sort_order or 0) if option else 0
	except TypeError, ValueError:
		return 0


def _variant(sku, family, names):
	"""What makes this item different from the product's other items.

	One typed entry for each of the family's variant dimensions the SKU has a
	value for, in the family's order. A product without variants has an empty
	list and whatever label was typed.
	"""
	rows = {row.attribute: row for row in sku.get("variant_values") or [] if row.attribute}
	ordered = sorted(
		(row for row in family.family_attributes or [] if row.attribute and int(row.variant_dimension or 0)),
		key=lambda row: (int(row.sort_order or 0), row.attribute),
	)
	values = []
	for schema in ordered:
		row = rows.get(schema.attribute)
		if not row:
			continue
		meta = read_authorized("PIM Attribute", schema.attribute)
		if meta:
			values.append(_one_attribute(meta, row, names))
	return {"label": (sku.variant_label or "").strip() or None, "values": values}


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
			option = read_authorized("PIM Attribute Option", row.value_option)
			option_code = option.option_code if option else None
		return option_code, None, option_code
	if data_type == "Measurement":
		return as_decimal(row.measurement_value), row.measurement_uom or None, None
	if data_type == "Link":
		if not row.value_link_doctype and not row.value_link_name:
			return None, None, None
		if (
			row.value_link_doctype
			and row.value_link_name
			and frappe.db.exists(row.value_link_doctype, row.value_link_name)
		):
			read_authorized(row.value_link_doctype, row.value_link_name)
		return {"doctype": row.value_link_doctype, "name": row.value_link_name}, None, None
	if data_type == "URL":
		return row.value_url or None, None, None
	return None, None, None


def product_media(product_model, sales_surface):
	"""What this shop shows of the product, and the words for its choice (None while all is shared).

	Only placements the media service already counts as usable. Which of them the shop shows, and in
	what order, is chosen for each product and shop (D42, ``services/shop_media.py``).
	"""
	from cetech_pim.services.shop_media import choice_for, for_shop

	placed = _placed_media(product_model)
	shown, choice = for_shop(placed, choice_for(product_model, sales_surface))
	shown.sort(key=_shared_order)
	return shown, choice


def _shared_order(item):
	return (item["sort_order"], item["media_role"] or "", item["asset_code"] or "")


def _placed_media(product_model):
	from cetech_pim.services.media import kind_allowed, placement_counts

	candidates = frappe.db.get_all(
		"PIM Product Media",
		filters={"product_model": product_model},
		fields=["name", "enabled"],
	)
	placed = []
	for candidate in candidates:
		if not int(candidate.enabled or 0):
			continue
		row = read_authorized("PIM Product Media", candidate.name)
		if not row or not int(row.enabled or 0) or not row.media_asset or not row.media_role:
			continue
		asset = read_authorized("PIM Media Asset", row.media_asset)
		role = read_authorized("PIM Media Role", row.media_role)
		if not asset or not role:
			continue
		asset_view = frappe._dict(
			{
				"enabled": asset.enabled,
				"asset_kind": asset.asset_kind,
				"source_type": asset.source_type,
				"file": asset.file,
				"external_url": asset.external_url,
			}
		)
		role_view = frappe._dict(
			{
				"enabled": role.enabled,
				"allows_image": role.allows_image,
				"allows_document": role.allows_document,
				"allows_video": role.allows_video,
			}
		)
		if (
			int(asset.enabled or 0)
			and int(role.enabled or 0)
			and kind_allowed(role_view, asset.asset_kind)
			and asset.source_type == "Frappe File"
			and asset.file
			and frappe.db.exists("File", asset.file)
		):
			read_authorized("File", asset.file)
		if not placement_counts(asset_view, role_view):
			continue
		private = bool(int(asset.is_private or 0))
		file_backed = asset.source_type == "Frappe File"
		entry = {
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
		placed.append((row.name, int(row.only_where_chosen or 0), entry))
	placed.sort(key=lambda row: _shared_order(row[2]))
	return placed


def _logistics(sku, offer, family=None):
	"""PIM dimensions and package weight, and how the pack is handled on delivery (1.5).

	ERPNext Item weight is operational reference data. It is not part of the
	catalogue hash, so an Item weight edit does not look like a catalogue change.
	"""
	offer_part = _offer_logistics(offer)
	return {
		"sku": _sku_logistics(sku),
		"offer": offer_part,
		"handling": handling(family, offer_part),
	}


def handling(family, offer_part):
	"""The family's logistics profile, and each flag ticked on the family or on the pack (1.5)."""
	offer_part = offer_part or {}

	def flag(fieldname):
		return bool(int((family.get(fieldname) if family else 0) or 0)) or bool(offer_part.get(fieldname))

	return {
		"logistics_profile": (family.get("logistics_profile") if family else None) or None,
		"fragile": flag("fragile"),
		"contains_battery": flag("contains_battery"),
		"flammable": flag("flammable"),
	}


def _sku_logistics(sku):
	if not frappe.db.exists("PIM SKU Logistics", sku):
		return None
	row = read_authorized("PIM SKU Logistics", sku)
	if not row:
		return None
	return {
		"length": as_decimal(row.length),
		"width": as_decimal(row.width),
		"height": as_decimal(row.height),
		"dimension_uom": row.dimension_uom or None,
		"measurement_source": row.get("measurement_source") or None,
	}


def _offer_logistics(offer):
	if not frappe.db.exists("PIM Offer Logistics", offer):
		return None
	row = read_authorized("PIM Offer Logistics", offer)
	if not row:
		return None
	return {
		"package_length": as_decimal(row.package_length),
		"package_width": as_decimal(row.package_width),
		"package_height": as_decimal(row.package_height),
		"dimension_uom": row.dimension_uom or None,
		"gross_weight": as_decimal(row.gross_weight),
		"weight_uom": row.weight_uom or None,
		"fragile": bool(int(row.fragile or 0)),
		"contains_battery": bool(int(row.get("contains_battery") or 0)),
		"flammable": bool(int(row.get("flammable") or 0)),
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
	codes = sorted({row.audience for row in listing.listing_audiences or [] if row.audience})
	for code in codes:
		if frappe.db.exists("PIM Audience", code):
			read_authorized("PIM Audience", code)
	return codes


def json_sort_key(value):
	if value is None:
		return ""
	if isinstance(value, dict):
		return str(sorted(value.items()))
	return str(value)
