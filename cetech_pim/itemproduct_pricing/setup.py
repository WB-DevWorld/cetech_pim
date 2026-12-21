# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Set-up of ItemProduct Pricing, run on install and on every migrate (safe to run again).

- the role Pricing Approver;
- two fields on Item, in their own section: Landed Cost, and the table of floors (shown by
  public/js/itemproduct_pricing_item.js);
- the settings record, starting at "Do nothing".

Fields are Custom Fields made through Frappe, never edits to ERPNext's Item, so an ERPNext
upgrade keeps them.
"""

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

ROLE = "Pricing Approver"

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
			},
			{
				"fieldname": "itemproduct_floor_column",
				"fieldtype": "Column Break",
				"insert_after": "itemproduct_landed_cost",
			},
			{
				"fieldname": "itemproduct_price_floors",
				"fieldtype": "HTML",
				"label": "Lowest Selling Prices",
				"insert_after": "itemproduct_floor_column",
			},
		]
	}


def ensure_role():
	if not frappe.db.exists("Role", ROLE):
		frappe.get_doc({"doctype": "Role", "role_name": ROLE, "desk_access": 1}).insert(
			ignore_permissions=True
		)


def ensure_pricing_setup():
	if not frappe.db.exists("DocType", "Item"):
		return
	ensure_role()
	create_custom_fields(item_fields(), ignore_validate=True, update=True)


def after_install():
	ensure_pricing_setup()


def after_migrate():
	ensure_pricing_setup()
