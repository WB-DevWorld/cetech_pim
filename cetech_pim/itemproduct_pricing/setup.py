# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Set-up of ItemProduct Pricing, run on install and on every migrate (safe to run again).

- the role Pricing Approver;
- three fields on Item, in their own section: Landed Cost, Keep This Item's Price, and the table of floors (shown by
  public/js/itemproduct_pricing_item.js);
- the settings record, starting at "Do nothing";
- who may see them: the section is on its own permission level (COST_LEVEL), which only
  COST_ROLES may read and change. A cashier or an ordinary Item editor does not see the cost
  and cannot lower it (staging check, 21 Dec 2026: the till role could edit Items).

Fields are Custom Fields made through Frappe, never edits to ERPNext's Item, so an ERPNext
upgrade keeps them.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

ROLE = "Pricing Approver"

# Permission level of the Pricing section on Item. ERPNext uses level 1 on Item for its company
# restrictions, so the section has a level of its own.
COST_LEVEL = 2

# Roles that may read and change Landed Cost and see the lowest selling prices on the Item.
COST_ROLES = (ROLE, "Accounts Manager", "Purchase Manager", "System Manager")

# The first of these that the Item has is where the section goes.
PLACES = ("valuation_rate", "standard_rate", "description")


def item_fields():
	meta = frappe.get_meta("Item")
	after = next((name for name in PLACES if meta.has_field(name)), None)
	section = {
		"fieldname": "itemproduct_pricing_section",
		"fieldtype": "Section Break",
		"label": "Pricing",
		"collapsible": 0,
		"permlevel": COST_LEVEL,
	}
	if after:
		section["insert_after"] = after
	return {
		"Item": [
			section,
			{
				"fieldname": "itemproduct_landed_cost",
				"fieldtype": "Currency",
				"label": "Landed Cost",
				"insert_after": "itemproduct_pricing_section",
				"description": "What one stock unit costs to bring in: price paid, freight, duty and clearing. The lowest selling prices are worked out from this and the pricing policy of the Item's business.",
				"no_copy": 1,
				"non_negative": 1,
				"permlevel": COST_LEVEL,
			},
			{
				"fieldname": "itemproduct_keep_price",
				"fieldtype": "Check",
				"label": "Keep This Item's Price As It Is",
				"insert_after": "itemproduct_landed_cost",
				"description": "Tick when a person decided the price. The system still shows the worked-out price, but never changes this one by itself.",
				"no_copy": 1,
				"permlevel": COST_LEVEL,
			},
			{
				"fieldname": "itemproduct_floor_column",
				"fieldtype": "Column Break",
				"insert_after": "itemproduct_keep_price",
				"permlevel": COST_LEVEL,
			},
			{
				"fieldname": "itemproduct_price_floors",
				"fieldtype": "HTML",
				"label": "Lowest Selling Prices",
				"insert_after": "itemproduct_floor_column",
				"permlevel": COST_LEVEL,
			},
		]
	}


def ensure_role():
	if not frappe.db.exists("Role", ROLE):
		frappe.get_doc({"doctype": "Role", "role_name": ROLE, "desk_access": 1}).insert(
			ignore_permissions=True
		)


def ensure_cost_permissions():
	"""Give COST_ROLES read and write on Item at COST_LEVEL, and nobody else.

	``add_permission`` copies ERPNext's standard Item rules into Custom DocPerm the first time
	(production and staging already have Custom DocPerm rows on Item), then adds the row. A row
	at COST_LEVEL for any other role is not touched: a site may choose to widen it.
	"""
	from frappe.permissions import add_permission, update_permission_property

	for role in COST_ROLES:
		if not frappe.db.exists("Role", role):
			continue
		exists = frappe.db.get_value(
			"Custom DocPerm",
			{"parent": "Item", "role": role, "permlevel": COST_LEVEL, "if_owner": 0},
			"name",
		)
		if not exists:
			add_permission("Item", role, COST_LEVEL, "read")
		update_permission_property("Item", role, COST_LEVEL, "read", 1, validate=False)
		update_permission_property("Item", role, COST_LEVEL, "write", 1, validate=False)
	frappe.clear_cache(doctype="Item")


def fill_new_settings():
	"""Give a settings choice added after a site was set up its starting value.

	Frappe does not put a new field's default into a single record that already exists, so the
	required box would stand empty and the page could not be saved until someone chose.
	"""
	from cetech_pim.itemproduct_pricing import engine

	doctype = "ItemProduct Pricing Settings"
	if not frappe.db.exists("DocType", doctype):
		return
	meta = frappe.get_meta(doctype)
	for fieldname, start in (("cost_source", engine.TYPED_COST), ("apply_floor", engine.SHOW_ONLY)):
		if meta.has_field(fieldname) and not frappe.db.get_single_value(doctype, fieldname):
			frappe.db.set_single_value(doctype, fieldname, start)


def may_see_cost(user=None):
	"""Whether the person may see Landed Cost and the lowest selling prices on the Item."""
	return COST_LEVEL in frappe.get_meta("Item").get_permlevel_access("read", user=user)


def ensure_pricing_setup():
	if not frappe.db.exists("DocType", "Item"):
		return
	ensure_role()
	create_custom_fields(item_fields(), ignore_validate=True, update=True)
	fill_new_settings()
	ensure_cost_permissions()
	from cetech_pim.itemproduct_pricing.engine import refresh_policy_titles

	refresh_policy_titles()


def after_install():
	ensure_pricing_setup()


def after_migrate():
	ensure_pricing_setup()
