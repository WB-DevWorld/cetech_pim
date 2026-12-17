# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The code of an Item a PIM SKU holds is kept (audit item E10)."""

import frappe

from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	make_attribute,
	make_family,
	make_group,
	make_item,
	make_model,
	make_sku,
)


class TestItemCodeKept(PIMTestCase):
	def _model(self, code, product_name):
		group = make_group(f"{code}_group", "Item code kept")
		note = make_attribute(f"{code}_note", "Note", group.name, "Text")
		family = make_family(f"{code}_family", product_name, [{"attribute": note.name}])
		return make_model(
			code, product_name, family.name, [{"attribute": note.name, "value_text": "Standard"}]
		)

	def test_an_item_a_sku_holds_cannot_be_renamed(self):
		item = make_item("E10-KEPT-1", item_name="Kept one")
		model = self._model("e10_kept_one", "Kept One")
		sku = make_sku(model.name, item.name)
		with self.assertRaises(frappe.ValidationError) as caught:
			frappe.rename_doc("Item", item.name, "E10-RENAMED-1", force=True)
		self.assertIn(sku.name, str(caught.exception))
		self.assertTrue(frappe.db.exists("Item", "E10-KEPT-1"))
		self.assertFalse(frappe.db.exists("Item", "E10-RENAMED-1"))
		self.assertEqual(frappe.db.get_value("PIM SKU", sku.name, "erp_item"), "E10-KEPT-1")

	def test_an_item_a_sku_holds_cannot_be_merged_away(self):
		kept = make_item("E10-KEPT-2", item_name="Kept two")
		other = make_item("E10-OTHER-2", item_name="Other two")
		model = self._model("e10_kept_two", "Kept Two")
		make_sku(model.name, kept.name)
		with self.assertRaises(frappe.ValidationError):
			frappe.rename_doc("Item", kept.name, other.name, merge=True, force=True)
		self.assertTrue(frappe.db.exists("Item", "E10-KEPT-2"))

	def test_an_item_no_sku_holds_is_renamed_as_erpnext_allows(self):
		item = make_item("E10-FREE-3", item_name="Free three")
		frappe.rename_doc("Item", item.name, "E10-FREE-3B", force=True)
		self.assertTrue(frappe.db.exists("Item", "E10-FREE-3B"))

	def test_the_hook_is_registered(self):
		hooks = frappe.get_hooks("doc_events").get("Item", {})
		self.assertIn(
			"cetech_pim.services.items.refuse_rename_of_linked_item", hooks.get("before_rename", [])
		)
