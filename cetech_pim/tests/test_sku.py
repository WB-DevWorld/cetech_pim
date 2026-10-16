# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe

from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	default_uom,
	make_attribute,
	make_family,
	make_group,
	make_item,
	make_model,
	make_sku,
)


class TestPIMSKU(PIMTestCase):
	def _model(self):
		group = make_group("sku_group", "SKU Group")
		attribute = make_attribute("sku_note", "SKU Note", group.name, "Text")
		family = make_family("sku_family", "SKU Family", [{"attribute": attribute.name}])
		return make_model(
			"sku_model",
			"SKU Model",
			family.name,
			[{"attribute": attribute.name, "value_text": "Standard"}],
		)

	def test_sku_links_erpnext_item(self):
		model = self._model()
		item = make_item("PIM-LINK-001", item_name="Linked Drill")
		sku = frappe.get_doc(
			{
				"doctype": "PIM SKU",
				"product_model": model.name,
				"erp_item": item.name,
				"item_code": "HACKED-CODE",
				"item_name": "Hacked Name",
				"stock_uom": "Kg" if item.stock_uom != "Kg" else "Nos",
				"variant_label": "Bare tool",
				"enabled": 1,
			}
		).insert()
		self.assertEqual(sku.erp_item, item.name)
		self.assertEqual(sku.item_code, item.item_code)
		self.assertEqual(sku.item_name, item.item_name)
		self.assertEqual(sku.stock_uom, item.stock_uom)
		self.assertNotEqual(sku.item_code, "HACKED-CODE")
		self.assertEqual(frappe.db.get_value("Item", item.name, "item_code"), item.item_code)
		self.assertEqual(frappe.db.get_value("Item", item.name, "stock_uom"), item.stock_uom)

		with self.assertRaises(frappe.ValidationError):
			make_sku(model.name, "MISSING-ERP-ITEM")
		model.enabled = 0
		model.save()
		other = make_item("PIM-LINK-002")
		with self.assertRaises(frappe.ValidationError):
			make_sku(model.name, other.name)

	def test_duplicate_erp_item_mapping_rejected(self):
		model = self._model()
		second = make_model(
			"sku_model_2",
			"SKU Model 2",
			model.product_family,
			[{"attribute": "sku_note", "value_text": "Other"}],
		)
		item = make_item("PIM-DUP-001", stock_uom=default_uom())
		first = make_sku(model.name, item.name, variant_label="First")
		with self.assertRaises(frappe.ValidationError):
			make_sku(second.name, item.name, variant_label="Second")
		first.enabled = 0
		first.save()
		replacement = make_sku(second.name, item.name, variant_label="Replacement")
		self.assertEqual(replacement.erp_item, item.name)
		self.assertTrue(replacement.enabled)
