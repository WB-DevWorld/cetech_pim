# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe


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
	"""Return an enabled UOM, creating it when the site has not seeded units yet."""
	if frappe.db.exists("UOM", preferred):
		enabled = (
			frappe.db.get_value("UOM", preferred, "enabled")
			if frappe.get_meta("UOM").has_field("enabled")
			else 1
		)
		if enabled:
			return preferred
	created = frappe.get_doc({"doctype": "UOM", "uom_name": preferred, "enabled": 1}).insert()
	return created.name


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
