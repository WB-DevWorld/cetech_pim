# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe

from cetech_pim.services.health import refresh_all
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	make_attribute,
	make_family,
	make_group,
	make_item,
	make_model,
	make_option,
)

OPERATIONAL_FIELDS = (
	"item_code",
	"item_name",
	"item_group",
	"stock_uom",
	"is_stock_item",
	"disabled",
	"valuation_rate",
	"standard_rate",
	"valuation_method",
	"has_batch_no",
	"has_serial_no",
	"is_purchase_item",
	"is_sales_item",
	"opening_stock",
	"modified",
)


def _item_snapshot(item_name):
	meta = frappe.get_meta("Item")
	fields = [field for field in OPERATIONAL_FIELDS if field == "modified" or meta.has_field(field)]
	return frappe.db.get_value("Item", item_name, fields, as_dict=True)


class TestPIMSafetyBoundary(PIMTestCase):
	def test_pim_operations_do_not_mutate_stock_gl_or_item(self):
		"""Stock ledger, GL, and ERP Item state stay unchanged across PIM edits.

		This is the regression test for catalogue saves, including PIM SKU linking.
		"""
		item = make_item("PIM-SAFE-001", item_name="Safety Drill", is_stock_item=1)
		before_item = _item_snapshot(item.name)
		before = {
			"stock_ledger": frappe.db.count("Stock Ledger Entry"),
			"gl_entry": frappe.db.count("GL Entry"),
			"bin": frappe.db.count("Bin"),
			"item_price": frappe.db.count("Item Price"),
			"pricing_rule": frappe.db.count("Pricing Rule"),
			"item_group": frappe.db.count("Item Group"),
			"warehouse": frappe.db.count("Warehouse"),
		}

		group = make_group("safety", "Safety")
		voltage = make_attribute("safety_voltage", "Voltage", group.name, "Decimal", filterable=1)
		colour = make_attribute("safety_colour", "Colour", group.name, "Select")
		red = make_option(colour.name, "red", "Red")
		family = make_family(
			"safety_family",
			"Safety Family",
			[
				{"attribute": voltage.name, "required": 1, "sort_order": 1},
				{"attribute": colour.name, "required": 1, "sort_order": 2},
			],
		)
		model = make_model(
			"safety_model",
			"Safety Drill Model",
			family.name,
			[
				{"attribute": voltage.name, "value_decimal": 18},
				{"attribute": colour.name, "value_option": red.name},
			],
			manufacturer_model="SAFE-18",
		)
		sku = frappe.get_doc(
			{
				"doctype": "PIM SKU",
				"product_model": model.name,
				"erp_item": item.name,
				"item_code": "MUTATED",
				"stock_uom": "Box",
				"variant_label": "Retail pack",
				"enabled": 1,
			}
		).insert()
		sku.variant_label = "Retail pack revised"
		sku.stock_uom = "Box"
		sku.item_code = "MUTATED-AGAIN"
		sku.save()
		model.reload()
		model.attribute_values[0].value_decimal = 20
		model.save()

		after_item = _item_snapshot(item.name)
		self.assertEqual(before_item, after_item)
		self.assertEqual(frappe.db.count("Stock Ledger Entry"), before["stock_ledger"])
		self.assertEqual(frappe.db.count("GL Entry"), before["gl_entry"])
		self.assertEqual(frappe.db.count("Bin"), before["bin"])
		self.assertEqual(frappe.db.count("Item Price"), before["item_price"])
		self.assertEqual(frappe.db.count("Pricing Rule"), before["pricing_rule"])
		self.assertEqual(frappe.db.count("Item Group"), before["item_group"])
		self.assertEqual(frappe.db.count("Warehouse"), before["warehouse"])
		self.assertEqual(sku.item_code, item.item_code)
		self.assertEqual(sku.stock_uom, item.stock_uom)
		self.assertFalse(frappe.db.exists("Stock Ledger Entry", {"item_code": item.item_code}))
		self.assertFalse(frappe.db.exists("GL Entry", {"against": item.item_code}))

		model.reload()
		for row in list(model.attribute_values):
			if row.attribute == voltage.name:
				model.remove(row)
		model.save()
		refresh_all()
		self.assertEqual(model.base_publication_readiness, "Not Ready")
		self.assertGreater(model.blocking_quality_issue_count, 0)
		self.assertTrue(
			frappe.db.exists(
				"PIM Quality Issue",
				{"entity_name": model.name, "status": "Open", "blocks_readiness": 1},
			)
		)
		self.assertEqual(_item_snapshot(item.name), before_item)
		self.assertEqual(frappe.db.count("Stock Ledger Entry"), before["stock_ledger"])
		self.assertEqual(frappe.db.count("GL Entry"), before["gl_entry"])
		self.assertEqual(frappe.db.count("Bin"), before["bin"])
		self.assertEqual(frappe.db.count("Item Price"), before["item_price"])
		self.assertEqual(frappe.db.count("Pricing Rule"), before["pricing_rule"])
		self.assertEqual(frappe.db.count("Item Group"), before["item_group"])
		self.assertEqual(frappe.db.count("Warehouse"), before["warehouse"])
