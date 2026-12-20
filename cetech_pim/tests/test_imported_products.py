# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Products taken in from a store as they were there: the mark, and their items' ERPNext Items.

The mark says nobody has refined the product yet, and ends when it is first sent for review.
An item is linked to the ERPNext Item that already has the store's code, which writes nothing to
the Item; only where none has it does the PIM make the Item (decision D14).
"""

import sys
import types
from unittest.mock import patch

import frappe
from frappe.model.workflow import apply_workflow

from cetech_pim.services import imported
from cetech_pim.services.imported import (
	IMPORTED,
	REFINED,
	ItemNotTakenIn,
	add_store_text_as_evidence,
	mark_imported,
	remove_imported_item,
	take_in_item,
)
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	default_uom,
	leaf_item_group,
	make_attribute,
	make_catalogue_complete,
	make_family,
	make_group,
	make_instance,
	make_item,
	make_model,
	make_offer,
	make_option,
	make_sku,
	make_system,
	make_user,
)

MODEL = "PIM Product Model"


class ImportedCase(PIMTestCase):
	def setUp(self):
		super().setUp()
		system = make_system("imported_shop", "Imported Shop")
		self.store = make_instance("imported_store", "Imported Store", system.name).name
		group = make_group("imported_group", "Imported")
		self.colour = make_attribute("imported_colour", "Hose Colour", group.name, "Select").name
		self.red = make_option(self.colour, "imported_red", "Red").name
		self.family = make_family(
			"imported_family", "Imported Hoses", [{"attribute": self.colour, "variant_dimension": 1}]
		).name
		self.model = make_model("imported_hose", "Gas Hose", self.family)
		# Every site starts with the PIM not making Items; a site where it is ticked must not decide.
		frappe.db.set_single_value("PIM Settings", "make_erp_items", 0)

	def tearDown(self):
		frappe.db.set_single_value("PIM Settings", "make_erp_items", 0)
		super().tearDown()

	def switch_on(self):
		frappe.db.set_single_value("PIM Settings", "make_erp_items", 1)
		frappe.db.set_single_value("PIM Settings", "new_item_group", leaf_item_group())
		frappe.db.set_single_value("PIM Settings", "new_item_stock_uom", default_uom())

	def mark(self, name=None):
		return frappe.db.get_value(
			MODEL, name or self.model.name, ["imported_state", "imported_from", "imported_on"], as_dict=True
		)


class TestTheMark(ImportedCase):
	def test_marking_sets_the_store_and_the_time_and_makes_no_new_revision(self):
		revision = frappe.db.get_value(MODEL, self.model.name, "editorial_revision")
		mark_imported(self.model.name, self.store)
		mark = self.mark()
		self.assertEqual(mark.imported_state, IMPORTED)
		self.assertEqual(mark.imported_from, self.store)
		self.assertTrue(mark.imported_on)
		self.assertEqual(frappe.db.get_value(MODEL, self.model.name, "editorial_revision"), revision)
		self.assertTrue(imported.is_not_yet_refined(self.model.name))

	def test_the_mark_cannot_be_typed_or_cleared_from_a_form(self):
		new = frappe.get_doc(
			{
				"doctype": MODEL,
				"product_name": "Typed Hose",
				"product_family": self.family,
				"imported_state": IMPORTED,
				"imported_from": self.store,
			}
		).insert()
		self.assertFalse(self.mark(new.name).imported_state)
		self.assertFalse(self.mark(new.name).imported_from)

		mark_imported(self.model.name, self.store)
		doc = frappe.get_doc(MODEL, self.model.name)
		doc.imported_state = REFINED
		doc.imported_from = None
		doc.product_name = "Gas Hose, refined"
		doc.save()
		self.assertEqual(self.mark().imported_state, IMPORTED)
		self.assertEqual(self.mark().imported_from, self.store)

	def test_the_mark_ends_when_the_product_is_first_sent_for_review(self):
		editor = make_user("imported.editor@example.com", "PIM Editor")
		reviewer = make_user("imported.reviewer@example.com", "PIM Reviewer")
		item = make_item("IMPORTED-HOSE-RED")
		sku = make_sku(
			self.model.name,
			item.name,
			variant_values=[{"attribute": self.colour, "value_option": self.red}],
		)
		make_offer("imported-hose-each", sku.name, "Each", quantity=1)
		make_catalogue_complete(self.model)
		mark_imported(self.model.name, self.store)

		def act(action, user):
			frappe.set_user(user)
			try:
				apply_workflow(frappe.get_doc(MODEL, self.model.name), action)
			finally:
				frappe.set_user("Administrator")

		act("Begin Enrichment", editor.name)
		self.assertEqual(self.mark().imported_state, IMPORTED)
		act("Submit for Review", editor.name)
		self.assertEqual(self.mark().imported_state, REFINED)
		act("Request Changes", reviewer.name)
		self.assertEqual(self.mark().imported_state, REFINED)
		self.assertEqual(self.mark().imported_from, self.store)

	def test_a_product_never_imported_keeps_no_mark(self):
		doc = frappe.get_doc(MODEL, self.model.name)
		doc.product_name = "Gas Hose, by hand"
		doc.save()
		self.assertFalse(self.mark().imported_state)

	def test_the_panel_tells_who_works_on_it_where_it_came_from_until_it_is_sent_for_review(self):
		# Checker's W23 (30 Nov 2026): the mark said what it is, not what to do.
		from cetech_pim.services.form_guidance import read_review_guidance

		editor = make_user("imported.panel.editor@example.com", "PIM Editor")
		manager = make_user("imported.panel.manager@example.com", "PIM Manager")
		reviewer = make_user("imported.panel.reviewer@example.com", "PIM Reviewer")

		def note(user):
			frappe.set_user(user)
			try:
				return read_review_guidance(record_kind="product", name=self.model.name)["imported"]
			finally:
				frappe.set_user("Administrator")

		self.assertIsNone(note(editor.name))
		mark_imported(self.model.name, self.store)
		taken_in_on = frappe.utils.format_date(self.mark().imported_on)
		self.assertEqual(note(editor.name), {"store": "Imported Store", "on": taken_in_on})
		# Only the Editor sends it for review. The Manager and the Reviewer have no step before review;
		# the panel tells them whose turn it is.
		self.assertIsNone(note(manager.name))
		self.assertIsNone(note(reviewer.name))
		frappe.db.set_value(MODEL, self.model.name, "imported_state", REFINED, update_modified=False)
		self.assertIsNone(note(editor.name))

	def test_an_editor_without_the_right_to_change_the_product_cannot_mark_it(self):
		reviewer = make_user("imported.onlyreads@example.com", "PIM Reviewer")
		frappe.set_user(reviewer.name)
		try:
			with (
				patch.object(frappe, "has_permission", return_value=False),
				self.assertRaises(frappe.PermissionError),
			):
				mark_imported(self.model.name, self.store)
		finally:
			frappe.set_user("Administrator")
		self.assertFalse(self.mark().imported_state)


class TestItemsOfImportedProducts(ImportedCase):
	def values(self):
		return {self.colour: self.red}

	def test_an_item_is_linked_to_the_erpnext_item_with_the_stores_code_and_the_item_is_not_written(self):
		item = make_item("4711", item_name="Gas Hose red")
		before = frappe.db.get_value("Item", item.name, ["modified", "item_name", "stock_uom"], as_dict=True)
		items_before = frappe.db.count("Item")
		result = take_in_item(self.model.name, ["", "4711"], variant_values=self.values())
		self.assertEqual(result["how"], "linked")
		self.assertEqual(result["code"], "4711")
		sku = frappe.get_doc("PIM SKU", result["sku"])
		self.assertEqual(sku.erp_item, "4711")
		self.assertEqual(sku.item_made_by_pim, 0)
		self.assertTrue(sku.sku_code.startswith("PIM-"))
		self.assertEqual(frappe.db.count("Item"), items_before)
		self.assertEqual(
			frappe.db.get_value("Item", item.name, ["modified", "item_name", "stock_uom"], as_dict=True),
			before,
		)

	def test_the_codes_are_tried_in_order(self):
		make_item("4712")
		result = take_in_item(self.model.name, ["HOSE-SKU-NOT-AN-ITEM", "4712"], variant_values=self.values())
		self.assertEqual((result["how"], result["erp_item"], result["code"]), ("linked", "4712", "4712"))

	def test_a_code_in_other_capitals_is_not_taken_for_the_item(self):
		make_item("HOSE-AB")
		skus = frappe.db.count("PIM SKU")
		with self.assertRaises(ItemNotTakenIn) as caught:
			take_in_item(self.model.name, ["hose-ab"], variant_values=self.values())
		self.assertIn("HOSE-AB", str(caught.exception))
		self.assertEqual(frappe.db.count("PIM SKU"), skus)

	def test_an_item_already_used_by_another_product_is_not_linked_twice(self):
		item = make_item("4713")
		other_family = make_family("imported_other", "Imported Other", [])
		other = make_model("imported_other_hose", "Other Hose", other_family.name)
		make_sku(other.name, item.name)
		with self.assertRaises(ItemNotTakenIn) as caught:
			take_in_item(self.model.name, ["4713"], variant_values=self.values())
		self.assertIn("Other Hose", str(caught.exception))

	def test_with_no_item_the_pim_makes_it_when_settings_allow_and_not_otherwise(self):
		items_before = frappe.db.count("Item")
		with self.assertRaises(frappe.ValidationError):
			take_in_item(self.model.name, ["NO-SUCH-ITEM-4714"], variant_values=self.values())
		self.assertEqual(frappe.db.count("Item"), items_before)
		self.assertFalse(frappe.db.exists("PIM SKU", {"product_model": self.model.name}))

		self.switch_on()
		result = take_in_item(self.model.name, ["NO-SUCH-ITEM-4714"], variant_values=self.values())
		self.assertEqual(result["how"], "made")
		self.assertEqual(result["erp_item"], result["sku_code"])
		self.assertEqual(frappe.db.get_value("PIM SKU", result["sku"], "item_made_by_pim"), 1)
		self.assertEqual(frappe.db.count("Item"), items_before + 1)

	def test_removing_a_linked_item_leaves_the_erpnext_item(self):
		make_item("4715")
		result = take_in_item(self.model.name, ["4715"], variant_values=self.values())
		self.assertIsNone(remove_imported_item(result["sku"]))
		self.assertFalse(frappe.db.exists("PIM SKU", result["sku"]))
		self.assertTrue(frappe.db.exists("Item", "4715"))

	def test_removing_a_made_item_removes_its_erpnext_item_too(self):
		self.switch_on()
		result = take_in_item(self.model.name, [], variant_values=self.values())
		self.assertEqual(remove_imported_item(result["sku"]), result["erp_item"])
		self.assertFalse(frappe.db.exists("PIM SKU", result["sku"]))
		self.assertFalse(frappe.db.exists("Item", result["erp_item"]))

	def test_a_made_item_with_a_price_is_not_removed_and_its_sku_stays(self):
		self.switch_on()
		result = take_in_item(self.model.name, [], variant_values=self.values())
		price_list = (
			frappe.db.get_value("Price List", {"selling": 1}, "name")
			or frappe.get_doc(
				{
					"doctype": "Price List",
					"price_list_name": "Imported Test Selling",
					"selling": 1,
					"currency": "GHS",
				}
			)
			.insert()
			.name
		)
		frappe.get_doc(
			{
				"doctype": "Item Price",
				"item_code": result["erp_item"],
				"price_list": price_list,
				"price_list_rate": 5,
			}
		).insert()
		with self.assertRaises(frappe.LinkExistsError) as caught:
			remove_imported_item(result["sku"])
		self.assertIn("a price", str(caught.exception))
		self.assertTrue(frappe.db.exists("PIM SKU", result["sku"]))
		self.assertTrue(frappe.db.exists("Item", result["erp_item"]))
		self.assertTrue(frappe.db.exists("Item Price", {"item_code": result["erp_item"]}))

	def test_an_item_someone_made_in_erpnext_is_never_removed_by_the_pim(self):
		from cetech_pim.services.items import remove_item_made_by_pim

		make_item("HANDMADE-4716")
		with self.assertRaises(frappe.ValidationError):
			remove_item_made_by_pim("HANDMADE-4716")
		self.assertTrue(frappe.db.exists("Item", "HANDMADE-4716"))

	def test_an_editor_cannot_have_the_pim_remove_an_item(self):
		from cetech_pim.services.items import remove_item_made_by_pim

		self.switch_on()
		result = take_in_item(self.model.name, [], variant_values=self.values())
		frappe.db.delete("PIM SKU", {"name": result["sku"]})
		editor = make_user("imported.remove.editor@example.com", "PIM Editor")
		frappe.set_user(editor.name)
		try:
			with self.assertRaises(frappe.PermissionError):
				remove_item_made_by_pim(result["erp_item"])
		finally:
			frappe.set_user("Administrator")
		self.assertTrue(frappe.db.exists("Item", result["erp_item"]))


class TestStoreTextAsEvidence(ImportedCase):
	def test_without_evidence_on_this_site_nothing_is_kept_and_nothing_fails(self):
		import cetech_pim.services as services

		# A PIM without the write-ups has neither the module nor the package's name for it. Where the
		# write-ups are installed, the package already holds the module, so both are hidden here.
		saved = services.__dict__.pop("evidence", None)
		try:
			with patch.dict(sys.modules, {"cetech_pim.services.evidence": None}):
				self.assertFalse(add_store_text_as_evidence(self.model.name, "A red gas hose.", "staging"))
		finally:
			if saved is not None:
				services.evidence = saved
		self.assertFalse(frappe.db.exists("PIM Product Evidence", {"product_model": self.model.name}))

	def test_with_evidence_the_text_is_kept_as_the_stores_text(self):
		kept = []
		stand_in = types.ModuleType("cetech_pim.services.evidence")
		stand_in.add_evidence = lambda product, kind, **kwargs: kept.append((product, kind, kwargs))
		with patch.dict(sys.modules, {"cetech_pim.services.evidence": stand_in}):
			import cetech_pim.services as services

			with patch.object(services, "evidence", stand_in, create=True):
				self.assertTrue(add_store_text_as_evidence(self.model.name, "A red gas hose.", "staging"))
				self.assertFalse(add_store_text_as_evidence(self.model.name, "  ", "staging"))
		self.assertEqual(
			kept,
			[
				(
					self.model.name,
					imported.STORE_TEXT_EVIDENCE,
					{"text": "A red gas hose.", "source": "staging"},
				)
			],
		)
