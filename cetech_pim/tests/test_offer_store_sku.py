# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Each offer has its own Store SKU.

The single unit of an item carries the item's PIM code. A pack of it carries
the code, a short pack unit and the quantity: a box of 50 of CT-000123 is
CT-000123-BX50. The PIM writes it, and it stays as it is once a listing of
the offer has been approved.
"""

import json
import os
import unittest
from decimal import Decimal

import frappe
from frappe.model.workflow import apply_workflow

from cetech_pim.services.sku_codes import PACK_UNITS, pack_code_for, store_sku_for, unit_code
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

	def test_one_unit_is_the_item_code_and_a_pack_adds_unit_and_quantity(self):
		self.assertEqual(store_sku_for("CT-000123", {"quantity": 1}), "CT-000123")
		self.assertEqual(store_sku_for("CT-000123", {"quantity": 50, "pack_unit": "Box"}), "CT-000123-BX50")
		self.assertEqual(
			store_sku_for("CT-000123", {"quantity": 500, "pack_unit": "Carton"}), "CT-000123-CTN500"
		)
		self.assertEqual(store_sku_for("CT-000123", {"quantity": 10}), "CT-000123-PK10")
		self.assertEqual(store_sku_for("CT-000123", {"quantity": 1, "pack_unit": "Set"}), "CT-000123-ST1")
		self.assertEqual(store_sku_for("CT-000123"), "CT-000123")
		self.assertIsNone(store_sku_for(None, {"quantity": 50, "pack_unit": "Box"}))

	def test_the_erp_unit_is_used_when_no_pack_unit_is_chosen(self):
		piece = {"quantity": 1, "erp_uom": "Piece", "base_uom": "Piece"}
		self.assertEqual(store_sku_for("CT-000123", piece), "CT-000123")
		box = {"quantity": 50, "erp_uom": "Box", "base_uom": "Piece"}
		self.assertEqual(store_sku_for("CT-000123", box), "CT-000123-BX50")
		chosen = {"quantity": 50, "erp_uom": "Box", "base_uom": "Piece", "pack_unit": "Carton"}
		self.assertEqual(store_sku_for("CT-000123", chosen), "CT-000123-CTN50")
		half = {"quantity": Decimal("0.5"), "erp_uom": "Half Yard", "base_uom": "Yard"}
		self.assertEqual(store_sku_for("CT-000123", half), "CT-000123-HY0.5")

	def test_quantities_read_without_trailing_zeros(self):
		self.assertEqual(pack_code_for({"quantity": 50.0, "pack_unit": "Box"}), "BX50")
		self.assertEqual(pack_code_for({"quantity": "100.000000000", "pack_unit": "Box"}), "BX100")
		self.assertEqual(pack_code_for({"quantity": 0.5}), "PK0.5")
		self.assertEqual(pack_code_for({"quantity": 2.25, "pack_unit": "Roll"}), "RL2.25")
		self.assertIsNone(pack_code_for({"quantity": 1.0}))
		self.assertIsNone(pack_code_for({"quantity": "1.000"}))
		self.assertIsNone(pack_code_for(None))

	def test_unit_codes_are_short_capitals(self):
		self.assertEqual(unit_code("Box"), "BX")
		self.assertEqual(unit_code("box"), "BX")
		self.assertEqual(unit_code("Carton"), "CTN")
		self.assertEqual(unit_code("Half Yard"), "HY")
		self.assertEqual(unit_code("Yard"), "YRD")
		self.assertEqual(unit_code("Kg"), "KG")
		self.assertEqual(unit_code(""), "PK")
		codes = list(PACK_UNITS.values())
		self.assertEqual(len(codes), len(set(codes)))
		for code in codes:
			self.assertRegex(code, r"^[A-Z]{2,3}$")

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

	def test_piece_box_and_carton_of_one_item_each_get_their_own(self):
		piece = make_offer("PACK-EACH", self.sku.name, "1 piece", quantity=1)
		box = make_offer("PACK-BOX", self.sku.name, "Box of 50", quantity=50, pack_unit="Box")
		carton = make_offer("PACK-CARTON", self.sku.name, "Carton of 500", quantity=500, pack_unit="Carton")
		loose = make_offer("PACK-TEN", self.sku.name, "Pack of 10", quantity=10)
		self.assertRegex(self.code, r"^CT-\d{6}$")
		self.assertEqual(piece.store_sku, self.code)
		self.assertEqual(box.store_sku, f"{self.code}-BX50")
		self.assertEqual(carton.store_sku, f"{self.code}-CTN500")
		self.assertEqual(loose.store_sku, f"{self.code}-PK10")
		self.assertEqual(
			frappe.db.get_value("PIM Sellable Offer", box.name, "store_sku"), f"{self.code}-BX50"
		)
		for offer in (piece, box, carton, loose):
			self.assertEqual(int(offer.store_sku_locked or 0), 0)
		# Nothing was added to the Item, and it still has one code.
		self.assertEqual(frappe.db.get_value("Item", self.item.name, "item_code"), "PACK-SCREW-1")
		self.assertFalse(
			frappe.db.exists(
				"UOM Conversion Detail", {"parent": self.item.name, "uom": ["in", ["Box", "Carton"]]}
			)
		)

	def test_an_erp_unit_names_the_pack_when_none_is_chosen(self):
		box = ensure_uom("Box")
		add_item_conversion(self.item.name, box, 50)
		each = make_offer("PACK-ERP-EACH", self.sku.name, "Single", quantity=1, erp_uom="Piece")
		boxed = make_offer("PACK-ERP-BOX", self.sku.name, "Box of 50", quantity=50, erp_uom=box)
		self.assertEqual(each.store_sku, self.code)
		self.assertEqual(boxed.store_sku, f"{self.code}-BX50")

	def test_the_store_sku_is_written_by_the_pim_and_follows_the_pack_until_approval(self):
		offer = make_offer(
			"PACK-FORGED",
			self.sku.name,
			"Box of 50",
			quantity=50,
			pack_unit="Box",
			store_sku="MY-OWN-SKU",
			store_sku_locked=1,
		)
		self.assertEqual(offer.store_sku, f"{self.code}-BX50")
		self.assertEqual(int(offer.store_sku_locked), 0)
		offer.quantity = 100
		offer.store_sku = "MY-OWN-SKU"
		offer.save()
		self.assertEqual(offer.store_sku, f"{self.code}-BX100")
		offer.pack_unit = "Carton"
		offer.save()
		self.assertEqual(offer.store_sku, f"{self.code}-CTN100")
		offer.pack_unit = ""
		offer.quantity = 1
		offer.save()
		self.assertEqual(offer.store_sku, self.code)

	def test_the_store_sku_is_fixed_once_a_listing_is_approved(self):
		offer, listing = self._approved_box()
		offer.reload()
		self.assertEqual(int(offer.store_sku_locked), 1)
		self.assertEqual(offer.store_sku, f"{self.code}-BX50")

		for field, value in (("quantity", 100), ("pack_unit", "Carton"), ("pack_unit", "")):
			changed = frappe.get_doc("PIM Sellable Offer", offer.name)
			changed.set(field, value)
			with self.assertRaises(frappe.ValidationError) as caught:
				changed.save()
			self.assertIn(f"{self.code}-BX50", str(caught.exception))
			self.assertIn("create a new offer", str(caught.exception))
		other_item = make_item("PACK-SCREW-2", stock_uom=ensure_uom("Piece"))
		other = make_sku(self.model.name, other_item.name)
		moved = frappe.get_doc("PIM Sellable Offer", offer.name)
		moved.sku = other.name
		with self.assertRaises(frappe.ValidationError):
			moved.save()
		self.assertEqual(
			frappe.db.get_value("PIM Sellable Offer", offer.name, ["store_sku", "quantity", "sku"]),
			(f"{self.code}-BX50", 50.0, self.sku.name),
		)

		# What does not change the Store SKU is still allowed.
		kept = frappe.get_doc("PIM Sellable Offer", offer.name)
		kept.display_label = "Box (50 pieces)"
		kept.minimum_quantity = 2
		kept.store_sku_locked = 0
		kept.save()
		self.assertEqual(int(kept.store_sku_locked), 1)
		self.assertEqual(kept.store_sku, f"{self.code}-BX50")
		kept.enabled = 0
		kept.save()
		self.assertEqual(kept.store_sku, f"{self.code}-BX50")
		# The different pack is a new offer with its own Store SKU.
		bigger = make_offer("PACK-BOX-100", self.sku.name, "Box of 100", quantity=100, pack_unit="Box")
		self.assertEqual(bigger.store_sku, f"{self.code}-BX100")
		self.assertEqual(int(bigger.store_sku_locked or 0), 0)
		self.assertTrue(frappe.db.exists("PIM Listing", listing.name))

	def test_review_alone_does_not_fix_the_store_sku(self):
		offer, _listing = self._approved_box(stop_before_approval=True)
		offer.reload()
		self.assertEqual(int(offer.store_sku_locked or 0), 0)
		offer.quantity = 60
		offer.save()
		self.assertEqual(offer.store_sku, f"{self.code}-BX60")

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
		self.assertEqual(read(approved.name), (f"{self.code}-BX50", 1))
		self.assertEqual(read(piece.name), (self.code, 0))
		self.assertEqual(read(ten.name), (f"{self.code}-PK10", 0))
		self.assertEqual(frappe.db.get_value("PIM Sellable Offer", ten.name, "modified"), modified)
		# A Store SKU already there is kept, also when the rule would now say something else.
		frappe.db.sql(
			"update `tabPIM Sellable Offer` set store_sku = 'KEPT-AS-IT-WAS' where name = %s", (ten.name,)
		)
		execute()
		self.assertEqual(read(ten.name), ("KEPT-AS-IT-WAS", 0))

	def test_the_snapshot_carries_the_offers_store_sku_and_pack(self):
		from cetech_pim.publication.contract import build_publication_contract

		offer, listing = self._approved_box()
		identity = build_publication_contract(listing.name)["identity"]
		self.assertEqual(
			identity,
			{
				"sku_code": self.code,
				"store_sku": f"{self.code}-BX50",
				"pack_unit": "Box",
				"pack_code": "BX50",
			},
		)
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
