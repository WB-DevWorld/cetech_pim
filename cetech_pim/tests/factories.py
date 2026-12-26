# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe
from frappe import _


def make_group(code="identity", group_name="Identity", **kwargs):
	doc = frappe.get_doc(
		{
			"doctype": "PIM Attribute Group",
			"group_code": code,
			"group_name": group_name,
			"enabled": 1,
			**kwargs,
		}
	)
	return doc.insert()


def make_attribute(code, attribute_name, group, data_type, **kwargs):
	doc = frappe.get_doc(
		{
			"doctype": "PIM Attribute",
			"attribute_code": code,
			"attribute_name": attribute_name,
			"attribute_group": group,
			"data_type": data_type,
			"enabled": 1,
			**kwargs,
		}
	)
	return doc.insert()


def make_option(attribute, code, label, **kwargs):
	doc = frappe.get_doc(
		{
			"doctype": "PIM Attribute Option",
			"attribute": attribute,
			"option_code": code,
			"option_label": label,
			"enabled": 1,
			**kwargs,
		}
	)
	return doc.insert()


def make_family(code, family_name, attributes, **kwargs):
	doc = frappe.get_doc(
		{
			"doctype": "PIM Product Family",
			"family_code": code,
			"family_name": family_name,
			"enabled": 1,
			"family_attributes": attributes,
			**kwargs,
		}
	)
	return doc.insert()


def make_model(code, product_name, family, values=None, **kwargs):
	doc = frappe.get_doc(
		{
			"doctype": "PIM Product Model",
			"product_model_code": code,
			"product_name": product_name,
			"product_family": family,
			"lifecycle_status": kwargs.pop("lifecycle_status", "Active"),
			"enabled": kwargs.pop("enabled", 1),
			"attribute_values": values or [],
			**kwargs,
		}
	)
	return doc.insert()


def leaf_item_group():
	"""Return a non-group Item Group, creating the ERPNext tree if the site has none.

	A fresh v16 site does not seed Item Groups until the setup wizard runs.
	"""
	name = frappe.db.get_value("Item Group", {"is_group": 0}, "name")
	if name:
		return name
	root = frappe.db.get_value("Item Group", {"is_group": 1}, "name")
	if not root:
		root = (
			frappe.get_doc(
				{
					"doctype": "Item Group",
					"item_group_name": "All Item Groups",
					"is_group": 1,
				}
			)
			.insert()
			.name
		)
	return (
		frappe.get_doc(
			{
				"doctype": "Item Group",
				"item_group_name": "PIM Test Products",
				"parent_item_group": root,
				"is_group": 0,
			}
		)
		.insert()
		.name
	)


def default_uom(preferred="Nos"):
	"""Return an enabled UOM, creating it when the site has not seeded units yet.

	A unit made here is counted whole where ERPNext's own set-up counts it whole. Another app's tests can
	run on the same site afterwards and must find the unit as on a real site: on 26 Dec 2026 a test of the
	store app met "Nos" without that tick on the image's test site, where these tests had run first.
	"""
	if frappe.db.exists("UOM", preferred):
		enabled = (
			frappe.db.get_value("UOM", preferred, "enabled")
			if frappe.get_meta("UOM").has_field("enabled")
			else 1
		)
		if enabled:
			return preferred
	created = frappe.get_doc(
		{
			"doctype": "UOM",
			"uom_name": preferred,
			"enabled": 1,
			"must_be_whole_number": whole_in_erpnext(preferred),
		}
	).insert()
	return created.name


def whole_in_erpnext(unit):
	"""1 where ERPNext's own list of units (its set-up wizard's `uom_data.json`) counts `unit` whole, else 0."""
	import json

	try:
		path = frappe.get_app_path("erpnext", "setup", "setup_wizard", "data", "uom_data.json")
		with open(path, encoding="utf-8") as f:
			units = json.load(f)
	except (OSError, ValueError):
		return 0
	for row in units:
		if row.get("uom_name") == unit:
			return 1 if row.get("must_be_whole_number") else 0
	return 0


def make_item(item_code, **kwargs):
	payload = {
		"doctype": "Item",
		"item_code": item_code,
		"item_name": kwargs.pop("item_name", item_code),
		"item_group": kwargs.pop("item_group", leaf_item_group()),
		"stock_uom": kwargs.pop("stock_uom", default_uom()),
		"is_stock_item": 1,
	}
	payload.update(kwargs)
	return frappe.get_doc(payload).insert()


def make_sku(product_model, erp_item, **kwargs):
	doc = frappe.get_doc(
		{
			"doctype": "PIM SKU",
			"product_model": product_model,
			"erp_item": erp_item,
			"enabled": 1,
			**kwargs,
		}
	)
	return doc.insert()


def make_offer(code, sku, label, quantity=1, **kwargs):
	doc = frappe.get_doc(
		{
			"doctype": "PIM Sellable Offer",
			"offer_code": code,
			"sku": sku,
			"display_label": label,
			"quantity": quantity,
			"enabled": kwargs.pop("enabled", 1),
			**kwargs,
		}
	)
	return doc.insert()


def ensure_uom(name):
	if frappe.db.exists("UOM", name):
		return name
	created = frappe.get_doc({"doctype": "UOM", "uom_name": name, "enabled": 1}).insert()
	return created.name


def add_item_conversion(item_name, uom, factor):
	"""Test setup only. Sellable Offer validation must not call this."""
	item = frappe.get_doc("Item", item_name)
	item.append("uoms", {"uom": uom, "conversion_factor": factor})
	item.save()
	return item


def ensure_language(code, language_name=None, enabled=None):
	"""Return a Language code, creating it enabled unless enabled is passed.

	A call that only needs the language to exist must not turn a disabled
	language back on. Tests that want a specific flag pass enabled.
	"""
	if frappe.db.exists("Language", code):
		if enabled is not None:
			current = frappe.db.get_value("Language", code, "enabled", cache=False)
			if int(current or 0) != int(enabled):
				doc = frappe.get_doc("Language", code)
				doc.enabled = enabled
				doc.save(ignore_permissions=True)
		return code
	doc = frappe.get_doc(
		{
			"doctype": "Language",
			"language_code": code,
			"language_name": language_name or code,
			"enabled": 1 if enabled is None else enabled,
		}
	)
	doc.insert(ignore_permissions=True)
	return doc.name


def make_category(code, category_name, parent=None, is_group=0, **kwargs):
	doc = frappe.get_doc(
		{
			"doctype": "PIM Category",
			"category_code": code,
			"category_name": category_name,
			"parent_pim_category": parent,
			"is_group": is_group,
			"enabled": kwargs.pop("enabled", 1),
			"description": kwargs.pop("description", None),
			**kwargs,
		}
	)
	return doc.insert()


def make_application(code, application_name, **kwargs):
	doc = frappe.get_doc(
		{
			"doctype": "PIM Application",
			"application_code": code,
			"application_name": application_name,
			"enabled": kwargs.pop("enabled", 1),
			"description": kwargs.pop("description", None),
			**kwargs,
		}
	)
	return doc.insert()


def make_localized_content(product_model, locale="en-GH", **kwargs):
	ensure_language(locale)
	benefits = kwargs.pop("benefits", None)
	doc = frappe.get_doc(
		{
			"doctype": "PIM Localized Content",
			"product_model": product_model,
			"locale": locale,
			"title": kwargs.pop("title", None),
			"short_description": kwargs.pop("short_description", None),
			"long_description": kwargs.pop("long_description", None),
			"applications_text": kwargs.pop("applications_text", None),
			"seo_title": kwargs.pop("seo_title", None),
			"meta_description": kwargs.pop("meta_description", None),
			"slug": kwargs.pop("slug", None),
			"benefits": benefits or [],
			**kwargs,
		}
	)
	return doc.insert()


def make_catalogue_complete(model):
	"""Fill the Phase 4 requirements that older completeness tests did not know about."""
	if not model.primary_category:
		category = make_category(f"{model.name}_cat", model.product_name or model.name)
		model.primary_category = category.name
		model.save()
	ensure_primary_media(model)
	if not frappe.db.exists("PIM Localized Content", {"product_model": model.name, "locale": "en-GH"}):
		slug = str(model.name).replace("_", "-")
		make_localized_content(
			model.name,
			locale="en-GH",
			title=model.product_name or model.name,
			short_description="Short description",
			long_description="Long description",
			seo_title=model.product_name or model.name,
			meta_description="Meta description",
			slug=slug,
		)
	return model


def make_private_file(file_name, content=b"pim-test-file", is_private=1):
	"""Disposable Frappe File. The bytes stay on the site, not in git."""
	file_doc = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": file_name,
			"content": content,
			"is_private": is_private,
			"decode": False,
		}
	)
	file_doc.insert(ignore_permissions=True)
	return file_doc


def make_media_asset(code, asset_name, kind="Image", **kwargs):
	doc = frappe.get_doc(
		{
			"doctype": "PIM Media Asset",
			"asset_code": code,
			"asset_name": asset_name,
			"asset_kind": kind,
			"source_type": kwargs.pop("source_type", "Frappe File"),
			"enabled": kwargs.pop("enabled", 1),
			"file": kwargs.pop("file", None),
			"external_url": kwargs.pop("external_url", None),
			**kwargs,
		}
	)
	doc = doc.insert()
	if doc.file:
		attach_fixture_file(doc.file, "PIM Media Asset", doc.name, "file")
	return doc


def attach_fixture_file(file_name, attached_to_doctype, attached_to_name, attached_to_field):
	"""Explicit test setup for a file the current user already owns or administers.

	Production media save does not call this and does not adopt another owner's file.
	"""
	row = frappe.db.get_value("File", file_name, ["owner", "attached_to_doctype"], as_dict=True)
	if not row:
		return None
	user = frappe.session.user
	if user != "Administrator" and user != row.owner:
		frappe.throw(_("You cannot read this record."), frappe.PermissionError)
	if user != "Administrator" and not frappe.has_permission("File", "read", doc=file_name):
		frappe.throw(_("You cannot read this record."), frappe.PermissionError)
	if row.attached_to_doctype:
		return frappe.get_doc("File", file_name)
	frappe.db.set_value(
		"File",
		file_name,
		{
			"attached_to_doctype": attached_to_doctype,
			"attached_to_name": attached_to_name,
			"attached_to_field": attached_to_field,
		},
		update_modified=False,
	)
	return frappe.get_doc("File", file_name)


def make_product_media(product_model, media_asset, media_role, **kwargs):
	doc = frappe.get_doc(
		{
			"doctype": "PIM Product Media",
			"product_model": product_model,
			"media_asset": media_asset,
			"media_role": media_role,
			"enabled": kwargs.pop("enabled", 1),
			"sort_order": kwargs.pop("sort_order", 0),
			**kwargs,
		}
	)
	return doc.insert()


def ensure_primary_media(model):
	if frappe.db.exists(
		"PIM Product Media",
		{"product_model": model.name, "media_role": "primary_image", "enabled": 1},
	):
		return model
	file_doc = make_private_file(f"{model.name}.png")
	asset = make_media_asset(f"{model.name}_primary", model.product_name or model.name, file=file_doc.name)
	make_product_media(model.name, asset.name, "primary_image")
	return model


def ensure_uom_category(name):
	if frappe.db.exists("UOM Category", name):
		return name
	frappe.get_doc({"doctype": "UOM Category", "category_name": name}).insert(ignore_permissions=True)
	return name


def ensure_measured_uom(name, category):
	ensure_uom_category(category)
	if frappe.db.exists("UOM", name):
		doc = frappe.get_doc("UOM", name)
		if doc.category != category or not int(doc.enabled or 0):
			doc.category = category
			doc.enabled = 1
			doc.save(ignore_permissions=True)
		return name
	created = frappe.get_doc({"doctype": "UOM", "uom_name": name, "enabled": 1, "category": category}).insert(
		ignore_permissions=True
	)
	return created.name


def make_sku_logistics(sku, **kwargs):
	return frappe.get_doc({"doctype": "PIM SKU Logistics", "sku": sku, **kwargs}).insert()


def make_offer_logistics(offer, **kwargs):
	return frappe.get_doc({"doctype": "PIM Offer Logistics", "sellable_offer": offer, **kwargs}).insert()


def make_system(code, system_name, kind="Commerce", **kwargs):
	return frappe.get_doc(
		{
			"doctype": "PIM External System",
			"system_code": code,
			"system_name": system_name,
			"system_kind": kind,
			"enabled": kwargs.pop("enabled", 1),
			**kwargs,
		}
	).insert()


def make_instance(code, instance_name, system, environment="Staging", **kwargs):
	return frappe.get_doc(
		{
			"doctype": "PIM External Instance",
			"instance_code": code,
			"instance_name": instance_name,
			"external_system": system,
			"environment": environment,
			"base_url": kwargs.pop("base_url", None),
			"enabled": kwargs.pop("enabled", 1),
			**kwargs,
		}
	).insert()


def make_surface(code, surface_name, instance, audiences=None, **kwargs):
	if audiences is None:
		audiences = ["retail"]
	rows = [{"audience": audience} for audience in audiences]
	return frappe.get_doc(
		{
			"doctype": "PIM Sales Surface",
			"surface_code": code,
			"surface_name": surface_name,
			"external_instance": instance,
			"surface_kind": kwargs.pop("surface_kind", "Ecommerce"),
			"enabled": kwargs.pop("enabled", 1),
			"transactional": kwargs.pop("transactional", 1),
			"requires_erp_uom_mapping": kwargs.pop("requires_erp_uom_mapping", 0),
			"allowed_audiences": rows,
			**kwargs,
		}
	).insert()


def make_listing(offer, surface, locale="en-GH", audiences=None, **kwargs):
	ensure_language(locale)
	rows = [{"audience": audience} for audience in (audiences or [])]
	return frappe.get_doc(
		{
			"doctype": "PIM Listing",
			"sellable_offer": offer,
			"sales_surface": surface,
			"locale": locale,
			"enabled": kwargs.pop("enabled", 1),
			"listing_audiences": rows,
			"product_model": kwargs.pop("product_model", None),
			"item_code": kwargs.pop("item_code", None),
			"listing_readiness": kwargs.pop("listing_readiness", "Ready"),
			**kwargs,
		}
	).insert()


def make_mapping(instance, internal_doctype, internal_name, external_id, entity_type="listing", **kwargs):
	return frappe.get_doc(
		{
			"doctype": "PIM External Entity Mapping",
			"external_instance": instance,
			"internal_doctype": internal_doctype,
			"internal_name": internal_name,
			"external_entity_type": entity_type,
			"external_id": external_id,
			"locale": kwargs.pop("locale", None),
			**kwargs,
		}
	).insert()


def make_user(email, role):
	user = frappe.get_doc(
		{
			"doctype": "User",
			"email": email,
			"first_name": role,
			"send_welcome_email": 0,
			"user_type": "System User",
			"roles": [{"doctype": "Has Role", "role": role}],
		}
	)
	user.insert(ignore_permissions=True)
	return user
