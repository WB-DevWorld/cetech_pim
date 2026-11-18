# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Example products: one click to load, one click to remove, nothing real touched."""

from unittest.mock import patch

import frappe

from cetech_pim.services import examples
from cetech_pim.services.examples import EXAMPLE_ITEMS, example_status, load_examples, remove_examples
from cetech_pim.services.sku_codes import EXAMPLE_FIRST_NUMBER, ensure_code_counter, format_sku_code
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	ensure_uom,
	make_attribute,
	make_family,
	make_group,
	make_instance,
	make_item,
	make_listing,
	make_model,
	make_offer,
	make_sku,
	make_surface,
	make_system,
	make_user,
)

CORE = ("PIM Product Model", "PIM SKU", "PIM Sellable Offer", "PIM Product Media", "PIM Media Asset")


def _snapshot(listing):
	"""A snapshot row on a listing, without the approval a real one needs: only its links matter."""
	doc = frappe.get_doc({"doctype": "PIM Publication Snapshot", "listing": listing})
	doc.flags.ignore_validate = True
	doc.insert(ignore_permissions=True, ignore_mandatory=True)
	return doc.name


def _log_on(snapshot):
	"""A log line that points at a snapshot and at nothing else."""
	return (
		frappe.get_doc(
			{
				"doctype": "PIM Sync Log",
				"correlation_id": f"test-{snapshot}",
				"direction": "Outbound",
				"event_type": "Snapshot Prepared",
				"status": "Prepared",
				"publication_snapshot": snapshot,
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


def _counter(key="CETECH-PIM-SKU-CODE"):
	return int(frappe.db.sql("select `current` from `tabSeries` where `name` = %s", (key,))[0][0])


class TestExampleProducts(PIMTestCase):
	def setUp(self):
		super().setUp()
		ensure_code_counter()
		self.manager = make_user("ex.manager@example.com", "PIM Manager")
		self.editor = make_user("ex.editor@example.com", "PIM Editor")
		frappe.clear_cache()

	def _items(self):
		for code, name in EXAMPLE_ITEMS:
			make_item(code, item_name=name, stock_uom=ensure_uom("Nos"))

	def _as(self, user):
		frappe.set_user(user.name)
		self.addCleanup(frappe.set_user, "Administrator")

	def _counts(self):
		return {
			doctype: frappe.db.count(doctype) for doctype in (*CORE, "PIM Product Family", "PIM Attribute")
		}

	def test_without_the_items_nothing_is_loaded_and_the_message_says_what_to_do(self):
		self._as(self.manager)
		status = example_status()
		self.assertFalse(status["loaded"])
		self.assertEqual(status["missing_items"], [code for code, _name in EXAMPLE_ITEMS])
		self.assertIn("EXAMPLE-GLOVE-S,Example Work Glove S,Products,Nos,0", status["items_csv"])
		before = self._counts()
		with self.assertRaises(frappe.ValidationError) as caught:
			load_examples()
		self.assertIn("The PIM does not create Items", str(caught.exception))
		self.assertEqual(self._counts(), before)
		self.assertEqual(frappe.db.count("Item", {"item_code": ["like", "EXAMPLE-%"]}), 0)

	def test_one_click_loads_two_draft_products_with_codes_from_the_example_range(self):
		self._items()
		real_before = _counter()
		self._as(self.manager)
		status = load_examples()

		self.assertTrue(status["loaded"])
		self.assertEqual(status["products"], ["example_work_gloves", "example_heavy_duty_gloves"])
		# The dialog shows the names staff will look for in the list.
		self.assertEqual(status["product_names"], ["Example: Work Gloves", "Example: Heavy Duty Gloves"])
		self.assertEqual(status["missing_items"], [])
		gloves = frappe.get_doc("PIM Product Model", "example_work_gloves")
		self.assertEqual(gloves.editorial_state, "Draft")
		self.assertEqual(gloves.product_family, examples.FAMILY)
		self.assertEqual(gloves.primary_category, examples.CATEGORY)
		codes = frappe.get_all(
			"PIM SKU",
			filters={"product_model": ["in", status["products"]]},
			pluck="sku_code",
			order_by="creation asc",
		)
		self.assertEqual(codes, [format_sku_code(EXAMPLE_FIRST_NUMBER + n) for n in range(4)])
		# The real counter did not move: no gap is left in the real codes.
		self.assertEqual(_counter(), real_before)
		store_skus = sorted(
			frappe.get_all(
				"PIM Sellable Offer", filters={"item_code": ["like", "EXAMPLE-%"]}, pluck="store_sku"
			)
		)
		# A pair is one unit and carries the item's code. The box of 12 pairs is a pack: it has
		# the next code of the example range, and no code spells what is in it.
		box = format_sku_code(EXAMPLE_FIRST_NUMBER + 4)
		self.assertEqual(store_skus, sorted([*codes, box]))
		self.assertEqual(
			frappe.db.get_value(
				"PIM Sellable Offer", {"item_code": "EXAMPLE-HD-GLOVE-L", "quantity": 12}, "store_sku"
			),
			box,
		)
		for product in status["products"]:
			self.assertTrue(
				frappe.db.exists(
					"PIM Product Media",
					{"product_model": product, "media_role": "primary_image", "enabled": 1},
				)
			)
			self.assertTrue(frappe.db.exists("PIM Localized Content", {"product_model": product}))
		# Nothing was written to ERPNext's Item.
		self.assertEqual(frappe.db.count("Item", {"item_code": ["like", "EXAMPLE-%"]}), 4)
		with self.assertRaises(frappe.ValidationError):
			load_examples()

	def test_a_real_item_made_while_examples_are_loaded_gets_the_next_real_code(self):
		self._items()
		real_before = _counter()
		self._as(self.manager)
		load_examples()
		frappe.set_user("Administrator")
		group = make_group("ex_real_group", "Real")
		note = make_attribute("ex_real_note", "Note", group.name, "Text")
		family = make_family("ex_real_family", "Real Family", [{"attribute": note.name}])
		model = make_model("ex_real_product", "Real Product", family.name, [])
		sku = make_sku(model.name, make_item("EX-REAL-ITEM").name)
		self.assertEqual(sku.sku_code, format_sku_code(real_before + 1))

	def test_remove_deletes_the_examples_and_what_was_built_on_them_and_nothing_else(self):
		self._items()
		before = self._counts()
		listings_before = frappe.db.count("PIM Listing")
		self._as(self.manager)
		load_examples()
		frappe.set_user("Administrator")
		# Someone tries the examples out: a listing on one of the example offers.
		system = make_system("ex_sys", "Example System")
		instance = make_instance("ex_inst", "Example Instance", system.name)
		surface = make_surface("ex_surface", "Example Surface", instance.name)
		offer = frappe.db.get_value("PIM Sellable Offer", {"item_code": "EXAMPLE-GLOVE-S"}, "name")
		make_listing(offer, surface.name)
		self.assertEqual(frappe.db.count("PIM Listing"), listings_before + 1)

		self._as(self.manager)
		result = remove_examples()
		self.assertFalse(result["status"]["loaded"])
		self.assertEqual(self._counts(), before)
		self.assertEqual(frappe.db.count("PIM Listing"), listings_before)
		self.assertEqual(frappe.db.count("PIM Example Record"), 0)
		self.assertFalse(frappe.db.exists("PIM Category", examples.CATEGORY))
		self.assertEqual(
			frappe.db.count("PIM Quality Issue", {"entity_name": ["like", "example_%"]}),
			0,
		)
		# The Items stay: the PIM does not delete what it did not create.
		self.assertEqual(frappe.db.count("Item", {"item_code": ["like", "EXAMPLE-%"]}), 4)
		# And they can be loaded again, with new codes.
		again = load_examples()
		self.assertTrue(again["loaded"])
		first = frappe.db.get_value("PIM SKU", {"erp_item": "EXAMPLE-GLOVE-S"}, "sku_code")
		# Four items and one pack took codes the first time; none of them is given again.
		self.assertEqual(first, format_sku_code(EXAMPLE_FIRST_NUMBER + 5))

	def test_what_is_built_on_an_example_snapshot_goes_with_it_and_a_real_one_stays(self):
		# Found on the practice site on 14 Nov: a record built on an example listing's snapshot
		# (there a store plan, here the PIM's own log line) stopped the removal.
		self._items()
		self._as(self.manager)
		load_examples()
		frappe.set_user("Administrator")
		system = make_system("ex_sys", "Example System")
		instance = make_instance("ex_inst", "Example Instance", system.name)
		surface = make_surface("ex_surface", "Example Surface", instance.name)
		offer = frappe.db.get_value("PIM Sellable Offer", {"item_code": "EXAMPLE-GLOVE-S"}, "name")
		example_snapshot = _snapshot(make_listing(offer, surface.name).name)
		example_log = _log_on(example_snapshot)
		# A real product beside it, with its own listing, snapshot and log line.
		real = self._real_listing(surface.name)
		real_snapshot = _snapshot(real)
		real_log = _log_on(real_snapshot)

		self._as(self.manager)
		result = remove_examples()
		self.assertFalse(result["status"]["loaded"])
		self.assertFalse(frappe.db.exists("PIM Publication Snapshot", example_snapshot))
		self.assertFalse(frappe.db.exists("PIM Sync Log", example_log))
		self.assertTrue(frappe.db.exists("PIM Listing", real))
		self.assertTrue(frappe.db.exists("PIM Publication Snapshot", real_snapshot))
		self.assertTrue(frappe.db.exists("PIM Sync Log", real_log))

	def test_a_record_reached_from_the_examples_is_told_so_when_it_is_deleted(self):
		self._items()
		self._as(self.manager)
		load_examples()
		frappe.set_user("Administrator")
		seen = []
		original = frappe.delete_doc

		def watching(doctype, name, *args, **kwargs):
			seen.append((doctype, (kwargs.get("flags") or {}).get(examples.REMOVAL_FLAG)))
			return original(doctype, name, *args, **kwargs)

		self._as(self.manager)
		with patch.object(frappe, "delete_doc", watching):
			remove_examples()
		told = {doctype for doctype, flag in seen if flag}
		self.assertIn("PIM Product Model", told)
		self.assertIn("PIM SKU", told)
		# The list of what was loaded is the removal's own bookkeeping, not an example record.
		self.assertNotIn(examples.RECORD, told)

	def _real_listing(self, surface):
		family = make_family("ex_real_family", "Real Family", [])
		model = make_model("ex_real_product", "Real Product", family.name, [])
		item = make_item("EX-REAL-ITEM", item_name="Real Item", stock_uom=ensure_uom("Nos"))
		sku = make_sku(model.name, item.name)
		offer = make_offer("ex_real_offer", sku.name, "1 piece")
		return make_listing(offer.name, surface).name

	def test_a_real_product_in_the_example_family_stops_the_removal_and_nothing_is_removed(self):
		self._items()
		self._as(self.manager)
		load_examples()
		frappe.set_user("Administrator")
		make_model("ex_staff_product", "Staff Product", examples.FAMILY, [])
		loaded = self._counts()
		self._as(self.manager)
		with self.assertRaises(frappe.ValidationError) as caught:
			remove_examples()
		self.assertIn("nothing was changed", str(caught.exception))
		self.assertEqual(self._counts(), loaded)
		self.assertTrue(frappe.db.exists("PIM Product Model", "example_work_gloves"))
		self.assertTrue(example_status()["loaded"])

	def test_only_a_manager_can_load_or_remove(self):
		self._items()
		self._as(self.editor)
		for call in (example_status, load_examples, remove_examples):
			with self.assertRaises(frappe.PermissionError):
				call()
