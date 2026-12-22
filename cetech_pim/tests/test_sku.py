# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe

from cetech_pim.services.sku import item_link_query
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

	def test_a_template_is_not_offered_and_is_refused(self):
		"""An ERPNext template groups its variants; it has no stock or sale of its own (22 Dec 2026)."""
		model = self._model()
		template = make_item("PIM-TEMPLATE-001", item_name="Template Paint")
		variant = make_item("PIM-TEMPLATE-001-RED", item_name="Template Paint Red")
		frappe.db.set_value("Item", template.name, "has_variants", 1)
		offered = [row[0] for row in item_link_query("Item", "PIM-TEMPLATE-001", "name", 0, 20, {})]
		self.assertEqual(offered, [variant.name])
		with self.assertRaises(frappe.ValidationError) as caught:
			make_sku(model.name, template.name)
		self.assertIn("Choose the variant", str(caught.exception))
		sku = make_sku(model.name, variant.name)
		# An Item turned into a template later does not lock the SKU that already has it.
		frappe.db.set_value("Item", variant.name, "has_variants", 1)
		sku.reload()
		sku.save()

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

	def test_active_item_key_follows_the_enabled_flag(self):
		model = self._model()
		item = make_item("PIM-KEY-001", stock_uom=default_uom())
		sku = make_sku(model.name, item.name)
		self.assertEqual(sku.active_item_key, item.name)
		sku.enabled = 0
		sku.save()
		self.assertIsNone(frappe.db.get_value("PIM SKU", sku.name, "active_item_key"))
		# Disabled SKUs for one Item can repeat; only one enabled SKU can hold the key.
		second = make_sku(model.name, item.name, enabled=0)
		self.assertIsNone(frappe.db.get_value("PIM SKU", second.name, "active_item_key"))
		sku.enabled = 1
		sku.save()
		self.assertEqual(frappe.db.get_value("PIM SKU", sku.name, "active_item_key"), item.name)

	def test_database_refuses_a_second_enabled_sku_when_the_app_check_is_passed(self):
		"""Two saves racing past the application check: the unique key still stops the second."""
		from unittest.mock import patch

		model = self._model()
		item = make_item("PIM-RACE-001", stock_uom=default_uom())
		make_sku(model.name, item.name, variant_label="First")
		with patch("cetech_pim.services.sku._reject_duplicate_active_mapping", lambda doc: None):
			with self.assertRaises(frappe.ValidationError) as caught:
				make_sku(model.name, item.name, variant_label="Second")
		self.assertIn("already linked to an active PIM SKU", str(caught.exception))
		self.assertEqual(frappe.db.count("PIM SKU", {"erp_item": item.name, "enabled": 1}), 1)

	def test_backfill_patch_fills_the_key_and_names_a_conflict(self):
		from cetech_pim.patches.v0_9.backfill_sku_active_item_key import execute

		model = self._model()
		item = make_item("PIM-FILL-001", stock_uom=default_uom())
		other = make_item("PIM-FILL-002", stock_uom=default_uom())
		enabled = make_sku(model.name, item.name)
		disabled = make_sku(model.name, other.name, enabled=0)
		frappe.db.sql("update `tabPIM SKU` set active_item_key = null")
		execute()
		self.assertEqual(frappe.db.get_value("PIM SKU", enabled.name, "active_item_key"), item.name)
		self.assertIsNone(frappe.db.get_value("PIM SKU", disabled.name, "active_item_key"))
		# A site that somehow holds two enabled SKUs on one Item is told which, and nothing is changed.
		frappe.db.sql("update `tabPIM SKU` set active_item_key = null")
		frappe.db.sql(
			"update `tabPIM SKU` set enabled = 1, erp_item = %s where name = %s", (item.name, disabled.name)
		)
		with self.assertRaises(frappe.ValidationError) as caught:
			execute()
		self.assertIn(item.name, str(caught.exception))
		self.assertIn(enabled.name, str(caught.exception))
		self.assertIsNone(frappe.db.get_value("PIM SKU", enabled.name, "active_item_key"))
