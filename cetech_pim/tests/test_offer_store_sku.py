# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Each offer has its own Store SKU, and no Store SKU says what is in the pack.

One stock unit of an item carries the item's PIM code. A pack of it is given a
plain code of its own from the same counter: a box of 50 of PIM-000123 may be
PIM-000124. The PIM writes it, and the item and quantity behind it stay as they
are once a listing of the offer has been approved.
"""

import json
import os
import unittest
from decimal import Decimal

import frappe
from frappe.model.workflow import apply_workflow

from cetech_pim.services.sku_codes import (
	CODE_PATTERN,
	PACK_UNITS,
	code_number,
	is_example_code,
	is_plain_code,
	is_single_unit,
	pack_key,
	store_sku_for,
)
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	add_item_conversion,
	ensure_uom,
	make_attribute,
	make_catalogue_complete,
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


class TestStoreSkuRule(unittest.TestCase):
	"""The rule itself needs no site data."""

	def test_one_unit_carries_the_item_code_and_a_pack_is_not_worked_out(self):
		self.assertEqual(store_sku_for("PIM-000123", {"quantity": 1}), "PIM-000123")
		self.assertEqual(store_sku_for("PIM-000123", {"quantity": 1, "pack_unit": "Set"}), "PIM-000123")
		self.assertEqual(store_sku_for("PIM-000123"), "PIM-000123")
		# A pack's code is given, never built from the pack.
		self.assertIsNone(store_sku_for("PIM-000123", {"quantity": 50, "pack_unit": "Box"}))
		self.assertIsNone(store_sku_for("PIM-000123", {"quantity": 10}))
		self.assertIsNone(store_sku_for(None, {"quantity": 1}))

	def test_one_stock_unit_is_the_item_itself_whatever_it_is_called(self):
		self.assertTrue(is_single_unit({"quantity": 1}))
		self.assertTrue(is_single_unit({"quantity": 1.0, "pack_unit": "Pair"}))
		self.assertTrue(is_single_unit({"quantity": "1.000", "erp_uom": "Piece", "base_uom": "Piece"}))
		self.assertFalse(is_single_unit({"quantity": 50}))
		self.assertFalse(is_single_unit({"quantity": Decimal("0.5")}))

	def test_two_offers_are_the_same_pack_by_quantity_and_pack_unit(self):
		box = pack_key({"quantity": 50.0, "pack_unit": "Box"})
		self.assertEqual(box, pack_key({"quantity": "50.000000000", "pack_unit": "box"}))
		self.assertNotEqual(box, pack_key({"quantity": 50, "pack_unit": "Carton"}))
		self.assertNotEqual(box, pack_key({"quantity": 100, "pack_unit": "Box"}))
		self.assertNotEqual(box, pack_key({"quantity": 50}))
		# The ERPNext unit names the pack where no pack unit is chosen, unless it is the stock unit.
		self.assertEqual(box, pack_key({"quantity": 50, "erp_uom": "Box", "base_uom": "Piece"}))
		self.assertEqual(
			pack_key({"quantity": 50}), pack_key({"quantity": 50, "erp_uom": "Piece", "base_uom": "Piece"})
		)
		# One unit is one unit under any name.
		self.assertEqual(pack_key({"quantity": 1}), pack_key({"quantity": 1, "pack_unit": "Pair"}))
		self.assertEqual(pack_key(None), ("1", ""))

	def test_a_plain_code_is_pim_and_six_digits_and_nothing_else(self):
		self.assertTrue(is_plain_code("PIM-000123"))
		self.assertTrue(is_plain_code("CT-000123"))
		self.assertTrue(is_example_code("CT-990001"))
		for value in ("PIM-000123-BX50", "PIM-123", "ct-000123", "", None, "PIM-0001234"):
			self.assertFalse(is_plain_code(value), value)
		self.assertTrue(is_example_code("PIM-990001"))
		self.assertFalse(is_example_code("PIM-000123"))
		self.assertFalse(is_example_code("PIM-990001-BX12"))

	def test_pack_units_are_words_and_carry_no_letters_for_a_code(self):
		self.assertIsInstance(PACK_UNITS, tuple)
		self.assertEqual(len(PACK_UNITS), len(set(PACK_UNITS)))
		self.assertIn("Box", PACK_UNITS)
		self.assertIn("Carton", PACK_UNITS)

	def test_the_form_offers_exactly_the_known_pack_units(self):
		path = os.path.join(
			os.path.dirname(os.path.dirname(__file__)),
			"pim",
			"doctype",
			"pim_sellable_offer",
			"pim_sellable_offer.json",
		)
		with open(path, encoding="utf-8") as handle:
			meta = json.load(handle)
		fields = {field["fieldname"]: field for field in meta["fields"]}
		self.assertEqual(fields["pack_unit"]["options"].split("\n"), ["", *PACK_UNITS])
		self.assertEqual(fields["store_sku"]["read_only"], 1)
		self.assertEqual(fields["store_sku_locked"]["read_only"], 1)
		self.assertIn("store_sku", meta["search_fields"].split(","))
		# No line under a field explains a code by letters any more.
		for name in ("pack_unit", "store_sku"):
			self.assertNotRegex(fields[name]["description"], r"BX|PK\b|CTN")
		# The offer's record code is given by the PIM and is not on the form.
		self.assertEqual(int(fields["offer_code"].get("reqd") or 0), 0)
		self.assertEqual(int(fields["offer_code"].get("hidden") or 0), 1)


class TestOfferStoreSku(PIMTestCase):
	def setUp(self):
		super().setUp()
		group = make_group("pack_group", "Packs")
		note = make_attribute("pack_note", "Pack Note", group.name, "Text")
		family = make_family("pack_family", "Pack Family", [{"attribute": note.name}])
		self.model = make_model(
			"pack_model", "Bronze Wood Screw", family.name, [{"attribute": note.name, "value_text": "x"}]
		)
		self.item = make_item("PACK-SCREW-1", stock_uom=ensure_uom("Piece"))
		self.sku = make_sku(self.model.name, self.item.name)
		self.code = self.sku.sku_code

	def _number(self, code):
		self.assertRegex(code, CODE_PATTERN)
		return code_number(code)

	def test_piece_box_and_carton_of_one_item_each_get_their_own_plain_code(self):
		piece = make_offer("PACK-EACH", self.sku.name, "1 piece", quantity=1)
		box = make_offer("PACK-BOX", self.sku.name, "Box of 50", quantity=50, pack_unit="Box")
		carton = make_offer("PACK-CARTON", self.sku.name, "Carton of 500", quantity=500, pack_unit="Carton")
		loose = make_offer("PACK-TEN", self.sku.name, "Pack of 10", quantity=10)
		self.assertRegex(self.code, r"^PIM-\d{6}$")
		self.assertEqual(piece.store_sku, self.code)
		item_number = self._number(self.code)
		# Each pack has the next code from the same counter as the items: no letters, no quantity.
		self.assertEqual(
			[self._number(offer.store_sku) for offer in (box, carton, loose)],
			[item_number + 1, item_number + 2, item_number + 3],
		)
		self.assertEqual(frappe.db.get_value("PIM Sellable Offer", box.name, "store_sku"), box.store_sku)
		for offer in (piece, box, carton, loose):
			self.assertEqual(int(offer.store_sku_locked or 0), 0)
		# The next item does not get a code a pack already has.
		other = make_sku(self.model.name, make_item("PACK-SCREW-NEXT", stock_uom=ensure_uom("Piece")).name)
		self.assertEqual(self._number(other.sku_code), item_number + 4)
		# Nothing was added to the Item, and it still has one code.
		self.assertEqual(frappe.db.get_value("Item", self.item.name, "item_code"), "PACK-SCREW-1")
		self.assertFalse(
			frappe.db.exists(
				"UOM Conversion Detail", {"parent": self.item.name, "uom": ["in", ["Box", "Carton"]]}
			)
		)

	def test_one_unit_carries_the_item_code_under_any_name(self):
		box = ensure_uom("Box")
		add_item_conversion(self.item.name, box, 50)
		each = make_offer("PACK-ERP-EACH", self.sku.name, "Single", quantity=1, erp_uom="Piece")
		boxed = make_offer("PACK-ERP-BOX", self.sku.name, "Box of 50", quantity=50, erp_uom=box)
		self.assertEqual(each.store_sku, self.code)
		self.assertTrue(is_plain_code(boxed.store_sku))
		self.assertNotEqual(boxed.store_sku, self.code)

	def test_the_store_sku_is_given_by_the_pim_and_a_pack_keeps_its_code_until_approval(self):
		offer = make_offer(
			"PACK-FORGED",
			self.sku.name,
			"Box of 50",
			quantity=50,
			pack_unit="Box",
			store_sku="MY-OWN-SKU",
			store_sku_locked=1,
		)
		given = offer.store_sku
		self.assertTrue(is_plain_code(given))
		self.assertNotEqual(given, self.code)
		self.assertEqual(int(offer.store_sku_locked), 0)
		# The code says nothing about the pack, so a new quantity or name leaves it alone.
		offer.quantity = 100
		offer.store_sku = "MY-OWN-SKU"
		offer.save()
		self.assertEqual(offer.store_sku, given)
		offer.pack_unit = "Carton"
		offer.save()
		self.assertEqual(offer.store_sku, given)
		# One unit is the item itself and carries the item's code.
		offer.pack_unit = ""
		offer.quantity = 1
		offer.save()
		self.assertEqual(offer.store_sku, self.code)
		# A pack again: a new code. The first one is not given a second time.
		offer.quantity = 25
		offer.save()
		self.assertTrue(is_plain_code(offer.store_sku))
		self.assertGreater(self._number(offer.store_sku), self._number(given))

	def test_the_item_and_quantity_are_fixed_once_a_listing_is_approved(self):
		offer, listing = self._approved_box()
		offer.reload()
		given = offer.store_sku
		self.assertEqual(int(offer.store_sku_locked), 1)
		self.assertTrue(is_plain_code(given))

		for value in (100, 1):
			changed = frappe.get_doc("PIM Sellable Offer", offer.name)
			changed.quantity = value
			with self.assertRaises(frappe.ValidationError) as caught:
				changed.save()
			self.assertIn(given, str(caught.exception))
			self.assertIn("create a new offer", str(caught.exception))
		other_item = make_item("PACK-SCREW-2", stock_uom=ensure_uom("Piece"))
		other = make_sku(self.model.name, other_item.name)
		moved = frappe.get_doc("PIM Sellable Offer", offer.name)
		moved.sku = other.name
		with self.assertRaises(frappe.ValidationError):
			moved.save()
		self.assertEqual(
			frappe.db.get_value("PIM Sellable Offer", offer.name, ["store_sku", "quantity", "sku"]),
			(given, 50.0, self.sku.name),
		)

		# What the pack is called is a word, not the code: it can still change.
		kept = frappe.get_doc("PIM Sellable Offer", offer.name)
		kept.display_label = "Carton (50 pieces)"
		kept.pack_unit = "Carton"
		kept.minimum_quantity = 2
		kept.store_sku_locked = 0
		kept.store_sku = "MY-OWN-SKU"
		kept.save()
		self.assertEqual(int(kept.store_sku_locked), 1)
		self.assertEqual(kept.store_sku, given)
		kept.enabled = 0
		kept.save()
		self.assertEqual(kept.store_sku, given)
		# The different pack is a new offer with a code of its own.
		bigger = make_offer("PACK-BOX-100", self.sku.name, "Box of 100", quantity=100, pack_unit="Box")
		self.assertTrue(is_plain_code(bigger.store_sku))
		self.assertNotEqual(bigger.store_sku, given)
		self.assertEqual(int(bigger.store_sku_locked or 0), 0)
		self.assertTrue(frappe.db.exists("PIM Listing", listing.name))

	def test_review_alone_does_not_fix_the_offer(self):
		offer, _listing = self._approved_box(stop_before_approval=True)
		offer.reload()
		given = offer.store_sku
		self.assertEqual(int(offer.store_sku_locked or 0), 0)
		offer.quantity = 60
		offer.save()
		self.assertEqual(offer.store_sku, given)

	def test_a_pack_of_an_example_item_takes_its_code_from_the_example_range(self):
		from cetech_pim.services.sku_codes import SERIES_KEY

		frappe.flags.pim_example_codes = True
		try:
			item = make_item("PACK-EXAMPLE-1", stock_uom=ensure_uom("Piece"))
			example = make_sku(self.model.name, item.name)
		finally:
			frappe.flags.pim_example_codes = False
		self.assertTrue(is_example_code(example.sku_code))
		before = frappe.db.sql("select `current` from `tabSeries` where name = %s", (SERIES_KEY,))[0][0]
		box = make_offer("PACK-EXAMPLE-BOX", example.name, "Box of 12", quantity=12, pack_unit="Box")
		self.assertTrue(is_example_code(box.store_sku))
		self.assertNotEqual(box.store_sku, example.sku_code)
		after = frappe.db.sql("select `current` from `tabSeries` where name = %s", (SERIES_KEY,))[0][0]
		self.assertEqual(before, after)

	def test_an_offer_gets_its_record_code_from_the_pim_when_none_is_sent(self):
		first = frappe.get_doc(
			{
				"doctype": "PIM Sellable Offer",
				"display_label": "1 piece",
				"sku": self.sku.name,
				"quantity": 1,
				"enabled": 1,
			}
		).insert()
		second = frappe.get_doc(
			{
				"doctype": "PIM Sellable Offer",
				"display_label": "Box of 50",
				"sku": self.sku.name,
				"quantity": 50,
				"pack_unit": "Box",
				"enabled": 1,
			}
		).insert()
		for offer in (first, second):
			self.assertRegex(offer.name, r"^PIM-OFFER-\d{5}$")
			self.assertEqual(offer.offer_code, offer.name)
		self.assertNotEqual(first.name, second.name)
		# A code that is sent is still kept, as older sheets and scripts do.
		named = make_offer("PACK-NAMED", self.sku.name, "Pack of 10", quantity=10)
		self.assertEqual(named.name, "PACK-NAMED")

	def test_existing_offers_are_given_their_store_sku_and_approved_ones_are_fixed(self):
		from cetech_pim.patches.v0_9.backfill_offer_store_sku import execute

		approved, _listing = self._approved_box()
		piece = make_offer("PACK-OLD-EACH", self.sku.name, "1 piece", quantity=1)
		ten = make_offer("PACK-OLD-TEN", self.sku.name, "Pack of 10", quantity=10)
		frappe.db.sql("update `tabPIM Sellable Offer` set store_sku = null, store_sku_locked = 0")
		modified = frappe.db.get_value("PIM Sellable Offer", ten.name, "modified")
		execute()
		read = lambda name: frappe.db.get_value(  # noqa: E731
			"PIM Sellable Offer", name, ["store_sku", "store_sku_locked"]
		)
		# The 0.9 step gives one unit the item's code. A pack is given its code by the 0.13 step.
		self.assertEqual(read(piece.name), (self.code, 0))
		self.assertEqual(read(approved.name), (None, 0))
		self.assertEqual(read(ten.name), (None, 0))
		self.assertEqual(frappe.db.get_value("PIM Sellable Offer", ten.name, "modified"), modified)
		# A Store SKU already there is kept.
		frappe.db.sql(
			"update `tabPIM Sellable Offer` set store_sku = 'KEPT-AS-IT-WAS' where name = %s", (ten.name,)
		)
		execute()
		self.assertEqual(read(ten.name), ("KEPT-AS-IT-WAS", 0))

	def test_packs_made_before_get_a_plain_code_and_their_listings_follow(self):
		from cetech_pim.patches.v0_13.plain_pack_codes import execute

		approved, listing = self._approved_box()
		piece = make_offer("PACK-OLD-EACH", self.sku.name, "1 piece", quantity=1)
		pair = make_offer("PACK-OLD-PAIR", self.sku.name, "1 pair", quantity=1, pack_unit="Pair", enabled=0)
		ten = make_offer("PACK-OLD-TEN", self.sku.name, "Pack of 10", quantity=10)
		# As 0.12 left them: the pack spelt in letters after the item's code.
		old = {
			approved.name: f"{self.code}-BX50",
			pair.name: f"{self.code}-PR1",
			ten.name: f"{self.code}-PK10",
		}
		for name, value in old.items():
			frappe.db.set_value("PIM Sellable Offer", name, "store_sku", value, update_modified=False)
		frappe.db.set_value(
			"PIM Listing", listing.name, "store_sku", old[approved.name], update_modified=False
		)
		modified = frappe.db.get_value("PIM Sellable Offer", ten.name, "modified")

		execute()
		read = lambda name: frappe.db.get_value("PIM Sellable Offer", name, "store_sku")  # noqa: E731
		self.assertEqual(read(piece.name), self.code)
		# One unit under another name is the item itself.
		self.assertEqual(read(pair.name), self.code)
		new_box, new_ten = read(approved.name), read(ten.name)
		for value in (new_box, new_ten):
			self.assertTrue(is_plain_code(value), value)
			self.assertNotEqual(value, self.code)
		self.assertNotEqual(new_box, new_ten)
		# Oldest first, and the approved offer stays fixed under its new code.
		self.assertLess(self._number(new_box), self._number(new_ten))
		self.assertEqual(int(frappe.db.get_value("PIM Sellable Offer", approved.name, "store_sku_locked")), 1)
		self.assertEqual(frappe.db.get_value("PIM Listing", listing.name, "store_sku"), new_box)
		self.assertEqual(frappe.db.get_value("PIM Sellable Offer", ten.name, "modified"), modified)
		# The counter moved past them: the next item gets a code no pack has.
		later = make_sku(self.model.name, make_item("PACK-SCREW-LATER", stock_uom=ensure_uom("Piece")).name)
		self.assertGreater(self._number(later.sku_code), self._number(new_ten))
		# Run again: nothing changes.
		execute()
		self.assertEqual(
			(read(approved.name), read(ten.name), read(pair.name)), (new_box, new_ten, self.code)
		)

	def test_the_snapshot_carries_the_offers_store_sku_and_pack(self):
		from cetech_pim.publication.contract import build_publication_contract

		offer, listing = self._approved_box()
		offer.reload()
		identity = build_publication_contract(listing.name)["identity"]
		self.assertEqual(
			identity,
			{
				"sku_code": self.code,
				"store_sku": offer.store_sku,
				"pack_unit": "Box",
				"single_unit": False,
			},
		)
		self.assertTrue(is_plain_code(identity["store_sku"]))
		# The stored, approved value is what the shop is told, not a fresh calculation.
		frappe.db.set_value(
			"PIM Sellable Offer", offer.name, "store_sku", "AS-APPROVED", update_modified=False
		)
		self.assertEqual(build_publication_contract(listing.name)["identity"]["store_sku"], "AS-APPROVED")

	def _approved_box(self, stop_before_approval=False):
		make_catalogue_complete(self.model)
		offer = make_offer("PACK-APPROVED-BOX", self.sku.name, "Box of 50", quantity=50, pack_unit="Box")
		system = make_system("pack_system", "Pack system")
		instance = make_instance("pack_instance", "Pack instance", system.name, environment="Staging")
		surface = make_surface("pack_surface", "Pack surface", instance.name, audiences=["retail"])
		listing = make_listing(offer.name, surface.name, locale="en-GH", audiences=["retail"])
		editor = make_user("pack.editor@example.com", "PIM Editor")
		reviewer = make_user("pack.reviewer@example.com", "PIM Reviewer")
		manager = make_user("pack.manager@example.com", "PIM Manager")
		steps = [("Begin Enrichment", editor), ("Submit for Review", editor), ("Mark Reviewed", reviewer)]
		for doctype, name in (("PIM Product Model", self.model.name), ("PIM Listing", listing.name)):
			last = doctype == "PIM Listing"
			for action, user in [*steps, ("Approve", manager)]:
				if last and stop_before_approval and action == "Approve":
					break
				frappe.set_user(user.name)
				apply_workflow(frappe.get_doc(doctype, name), action)
			frappe.set_user("Administrator")
		return offer, listing
