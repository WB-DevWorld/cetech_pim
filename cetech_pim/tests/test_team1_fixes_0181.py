# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""What team 1's pilot of 23 and 24 November 2026 found, put right in 0.18.1.

- Delete on an approved listing offered Frappe 16.60's "Delete All" before the PIM refused (J3).
- A second product of the same name was accepted in the same family (A2).
- Items saved with no offer were not said to have none, and could not be given one in one step (A2, C4).
- "Not base-catalogue ready" did not say what was missing (A2 step 8).
- A sales surface is shown with its store, so Retail and Retail (staging) are told apart (A1, C3).
"""

import frappe
from frappe.handler import execute_cmd
from frappe.model.workflow import apply_workflow

from cetech_pim.services.bulk_items import create_items, create_listings, create_offers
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

LINKED_TO_DELETE = "frappe.desk.form.linked_with.get_linked_docs_to_delete"
DELETE_ALL = "frappe.desk.form.linked_with.delete_all_linked_docs"


def _family(code):
	group = make_group(f"{code}_group", "Team one")
	note = make_attribute(f"{code}_note", "Note", group.name, "Text")
	return make_family(f"{code}_family", f"Team one {code}", [{"attribute": note.name}]), note


class TeamOneCase(PIMTestCase):
	def setUp(self):
		super().setUp()
		self.editor = make_user("t1.editor@example.com", "PIM Editor")
		self.manager = make_user("t1.manager@example.com", "PIM Manager")
		frappe.clear_cache()

	def _as(self, user, fn, *args, **kwargs):
		frappe.set_user(user.name)
		try:
			return fn(*args, **kwargs)
		finally:
			frappe.set_user("Administrator")

	def _listing(self, code):
		family, note = _family(code)
		model = make_model(code, code, family.name, [{"attribute": note.name, "value_text": "Standard"}])
		item = make_item(code.upper(), item_name=code)
		sku = make_sku(model.name, item.name)
		offer = make_offer(f"{code}-each", sku.name, "Each", quantity=1)
		system = make_system(f"{code}_sys", "Team one system")
		instance = make_instance(f"{code}_inst", "Team one store", system.name)
		surface = make_surface(f"{code}_surf", "Team one surface", instance.name)
		return model, offer, make_listing(offer.name, surface.name, audiences=["retail"])

	def _mark_approved(self, doctype, name):
		frappe.db.set_value(
			doctype,
			name,
			{
				"editorial_state": "Approved",
				"approved_by": "Administrator",
				"approved_on": frappe.utils.now(),
			},
			update_modified=False,
		)


class TestDeleteAllIsRefusedForApprovedRecords(TeamOneCase):
	"""Through Frappe's own route handling, as the Delete button of a form calls it."""

	def setUp(self):
		# Asked before anything is written: a test that is skipped in its set-up gets no
		# tear-down, and what it had written by then stopped the next test from starting
		# (seen on Frappe 16.52 on 25 Nov 2026: one skipped, five errors).
		if not hasattr(frappe.get_module("frappe.desk.form.linked_with"), "get_linked_docs_to_delete"):
			self.skipTest("This Frappe asks for linked records only from 16.60 on.")
		super().setUp()

	def _call(self, user, route, **form):
		frappe.set_user(user.name if user else "Administrator")
		previous = frappe.local.form_dict
		had_request = hasattr(frappe.local, "request")
		frappe.local.form_dict = frappe._dict(cmd=route, **form)
		if not had_request:
			frappe.local.request = frappe._dict(method="POST")
		try:
			return execute_cmd(route)
		finally:
			frappe.local.form_dict = previous
			if not had_request:
				del frappe.local.request
			frappe.set_user("Administrator")
			frappe.clear_messages()

	def test_the_routes_are_ours(self):
		hooks = frappe.get_hooks("override_whitelisted_methods")
		self.assertEqual(
			hooks[LINKED_TO_DELETE][-1], "cetech_pim.services.deleting.get_linked_docs_to_delete"
		)
		self.assertEqual(hooks[DELETE_ALL][-1], "cetech_pim.services.deleting.delete_all_linked_docs")

	def test_delete_on_an_approved_listing_is_refused_before_any_list_is_offered(self):
		_model, _offer, listing = self._listing("t1_del_listing")
		self._mark_approved("PIM Listing", listing.name)
		with self.assertRaises(frappe.ValidationError) as caught:
			self._call(self.manager, LINKED_TO_DELETE, doctype="PIM Listing", name=listing.name)
		self.assertIn("untick Enabled", str(caught.exception))
		with self.assertRaises(frappe.ValidationError):
			self._call(
				self.manager,
				DELETE_ALL,
				docs=frappe.as_json([]),
				root_doctype="PIM Listing",
				root_name=listing.name,
			)
		self.assertTrue(frappe.db.exists("PIM Listing", listing.name))

	def test_an_approved_listing_is_not_deleted_with_its_offer(self):
		_model, offer, listing = self._listing("t1_del_offer")
		self._mark_approved("PIM Listing", listing.name)
		with self.assertRaises(frappe.ValidationError) as caught:
			self._call(self.manager, LINKED_TO_DELETE, doctype="PIM Sellable Offer", name=offer.name)
		self.assertIn("would be deleted with it", str(caught.exception))
		self.assertIn(listing.listing_title, str(caught.exception))
		with self.assertRaises(frappe.ValidationError):
			self._call(
				self.manager,
				DELETE_ALL,
				docs=frappe.as_json([{"doctype": "PIM Listing", "name": listing.name}]),
				root_doctype="PIM Sellable Offer",
				root_name=offer.name,
			)
		self.assertTrue(frappe.db.exists("PIM Sellable Offer", offer.name))
		self.assertTrue(frappe.db.exists("PIM Listing", listing.name))

	def test_an_approved_product_is_refused_too(self):
		model, _offer, _listing = self._listing("t1_del_product")
		self._mark_approved("PIM Product Model", model.name)
		with self.assertRaises(frappe.ValidationError) as caught:
			self._call(self.manager, LINKED_TO_DELETE, doctype="PIM Product Model", name=model.name)
		self.assertIn("Discontinued or Archived", str(caught.exception))

	def test_what_was_never_approved_is_listed_as_before(self):
		_model, offer, listing = self._listing("t1_del_draft")
		answer = self._call(self.manager, LINKED_TO_DELETE, doctype="PIM Sellable Offer", name=offer.name)
		self.assertIn(
			("PIM Listing", listing.name), {(row["doctype"], row["name"]) for row in answer["docs"]}
		)

	def test_a_system_manager_is_not_held_back(self):
		_model, _offer, listing = self._listing("t1_del_admin")
		self._mark_approved("PIM Listing", listing.name)
		answer = self._call(None, LINKED_TO_DELETE, doctype="PIM Listing", name=listing.name)
		self.assertIn("docs", answer)


class TestOneProductOfANameInAFamily(TeamOneCase):
	def test_a_second_product_of_the_same_name_is_refused_and_names_the_first(self):
		family, _note = _family("t1_same")
		first = make_model("t1_same_first", "High Visibility Safety Overall", family.name)
		with self.assertRaises(frappe.ValidationError) as caught:
			make_model("t1_same_second", "high visibility safety overall ", family.name)
		self.assertIn("already a product called", str(caught.exception))
		self.assertIn(first.name, str(caught.exception))

	def test_the_same_name_in_another_family_is_allowed(self):
		one, _note = _family("t1_same_a")
		two, _note = _family("t1_same_b")
		make_model("t1_same_a_model", "Work Gloves", one.name)
		make_model("t1_same_b_model", "Work Gloves", two.name)

	def test_renaming_into_another_products_name_is_refused(self):
		family, _note = _family("t1_rename")
		make_model("t1_rename_first", "Bronze Screws", family.name)
		second = make_model("t1_rename_second", "Brass Screws", family.name)
		second.product_name = "Bronze Screws"
		with self.assertRaises(frappe.ValidationError):
			second.save()

	def test_two_made_before_the_rule_can_each_still_be_saved(self):
		family, _note = _family("t1_before")
		first = make_model("t1_before_first", "Old Name", family.name)
		second = make_model("t1_before_second", "Other Name", family.name)
		frappe.db.set_value(
			"PIM Product Model", second.name, "product_name", "Old Name", update_modified=False
		)
		first.reload()
		first.save()
		second.reload()
		second.save()


class TestItemsWithoutOffers(TeamOneCase):
	def setUp(self):
		super().setUp()
		family, _note = _family("t1_offers")
		self.model = make_model("t1_offers_model", "Team One Overall", family.name)
		self.items = [make_item(f"T1-OVERALL-{n}", stock_uom=ensure_uom("Piece")).name for n in range(3)]

	def test_items_saved_without_an_offer_are_counted(self):
		outcome = self._as(
			self.editor, create_items, self.model.name, [{"erp_item": item} for item in self.items[:2]], ""
		)
		self.assertEqual((outcome["created"], outcome["without_offer"]), (2, 2))
		named = self._as(self.editor, create_items, self.model.name, [{"erp_item": self.items[2]}], "1 piece")
		self.assertEqual((named["created"], named["without_offer"]), (1, 0))

	def test_each_item_without_one_gets_an_offer_in_one_step(self):
		self._as(
			self.editor, create_items, self.model.name, [{"erp_item": item} for item in self.items[:2]], ""
		)
		self._as(self.editor, create_items, self.model.name, [{"erp_item": self.items[2]}], "1 piece")
		outcome = self._as(self.editor, create_offers, self.model.name, "1 piece")
		self.assertEqual((outcome["created"], outcome["skipped"], outcome["failed"]), (2, 1, 0))
		skus = frappe.get_all("PIM SKU", filters={"product_model": self.model.name}, pluck="name")
		offers = frappe.get_all(
			"PIM Sellable Offer",
			filters={"sku": ["in", skus]},
			fields=["sku", "display_label", "quantity", "store_sku"],
		)
		self.assertEqual(len(offers), 3)
		self.assertTrue(all(row.display_label == "1 piece" and row.quantity == 1 for row in offers))
		# One unit carries the item's own code (D21).
		codes = dict(
			frappe.get_all(
				"PIM SKU", filters={"name": ["in", skus]}, fields=["name", "sku_code"], as_list=True
			)
		)
		self.assertTrue(all(row.store_sku == codes[row.sku] for row in offers))
		again = self._as(self.editor, create_offers, self.model.name, "1 piece")
		self.assertEqual((again["created"], again["skipped"]), (0, 3))

	def test_listings_without_offers_say_how_to_add_them(self):
		system = make_system("t1_offers_sys", "Team one system")
		instance = make_instance("t1_offers_inst", "Team one store", system.name)
		surface = make_surface("t1_offers_surf", "Team one surface", instance.name)
		self._as(self.editor, create_items, self.model.name, [{"erp_item": self.items[0]}], "")
		with self.assertRaises(frappe.ValidationError) as caught:
			self._as(self.editor, create_listings, self.model.name, surface.name)
		self.assertIn("Add an offer to each item", str(caught.exception))

	def test_an_offer_needs_a_name_and_the_right_to_add_it(self):
		reviewer = make_user("t1.reviewer@example.com", "PIM Reviewer")
		with self.assertRaises(frappe.ValidationError):
			self._as(self.editor, create_offers, self.model.name, "  ")
		with self.assertRaises(frappe.PermissionError):
			self._as(reviewer, create_offers, self.model.name, "1 piece")


class TestNotReadySaysWhatIsMissing(TeamOneCase):
	def test_submitting_a_product_that_is_not_ready_lists_what_is_missing(self):
		family, _note = _family("t1_ready")
		model = make_model("t1_ready_model", "Team One Unready", family.name)
		self.assertNotEqual(model.base_publication_readiness, "Ready")
		frappe.set_user(self.editor.name)
		try:
			apply_workflow(frappe.get_doc("PIM Product Model", model.name), "Begin Enrichment")
			with self.assertRaises(frappe.ValidationError) as caught:
				apply_workflow(frappe.get_doc("PIM Product Model", model.name), "Submit for Review")
		finally:
			frappe.set_user("Administrator")
		text = str(caught.exception)
		self.assertIn("is not ready", text)
		self.assertIn("Still needed:", text)
		self.assertIn("is missing", text)
		self.assertIn("under Catalogue Health", text)


class TestSalesSurfaceShowsItsStore(TeamOneCase):
	def test_a_surface_carries_its_stores_name_and_is_found_with_it(self):
		system = make_system("t1_store_sys", "Team one system")
		staging = make_instance("t1_store_staging", "CETECH staging shop", system.name)
		surface = make_surface("t1_store_surf", "Retail (staging)", staging.name)
		self.assertEqual(surface.store_name, "CETECH staging shop")
		meta = frappe.get_meta("PIM Sales Surface")
		self.assertIn("store_name", (meta.search_fields or "").split(","))

	def test_the_patch_fills_surfaces_made_before(self):
		from cetech_pim.patches.v0_18 import backfill_surface_store_name

		system = make_system("t1_patch_sys", "Team one system")
		online = make_instance("t1_patch_online", "CETECH online shop", system.name)
		surface = make_surface("t1_patch_surf", "Retail", online.name)
		frappe.db.set_value("PIM Sales Surface", surface.name, "store_name", None, update_modified=False)
		backfill_surface_store_name.execute()
		self.assertEqual(
			frappe.db.get_value("PIM Sales Surface", surface.name, "store_name"), "CETECH online shop"
		)
		backfill_surface_store_name.execute()
		self.assertEqual(
			frappe.db.get_value("PIM Sales Surface", surface.name, "store_name"), "CETECH online shop"
		)
