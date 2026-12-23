# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Which version a picture shows, and the order of a product's pictures (D43)."""

import json

import frappe

from cetech_pim import api
from cetech_pim.publication.contract import _walk
from cetech_pim.services import version_pictures
from cetech_pim.services.shop_media import OWN, choose
from cetech_pim.services.simple import product
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	make_attribute,
	make_catalogue_complete,
	make_family,
	make_group,
	make_instance,
	make_item,
	make_listing,
	make_media_asset,
	make_model,
	make_offer,
	make_option,
	make_product_media,
	make_sku,
	make_surface,
	make_system,
	make_user,
)


class TestVersionPictures(PIMTestCase):
	def setUp(self):
		super().setUp()
		group = make_group("vp_group", "Version pictures")
		self.colour = make_attribute("vp_colour", "Colour", group.name, "Select").name
		self.volume = make_attribute("vp_volume", "Volume", group.name, "Decimal").name
		self.red = make_option(self.colour, "red", "Red").name
		self.blue = make_option(self.colour, "blue", "Blue").name
		family = make_family(
			"vp_family",
			"Version pictures",
			[
				{"attribute": self.colour, "variant_dimension": 1, "sort_order": 1},
				{"attribute": self.volume, "variant_dimension": 1, "sort_order": 2},
			],
		)
		self.model = make_model("vp_model", "Paint", family.name, manufacturer_model="VP-1").name
		self.skus = {}
		for colour, option in (("red", self.red), ("blue", self.blue)):
			for volume in (1, 4):
				code = f"{colour}-{volume}"
				self.skus[code] = make_sku(
					self.model,
					make_item(f"VP-{code}", item_name=code).name,
					variant_values=[
						{"attribute": self.colour, "value_option": option},
						{"attribute": self.volume, "value_decimal": volume},
					],
				).name
		make_catalogue_complete(frappe.get_doc("PIM Product Model", self.model))
		self.main = frappe.db.get_value(
			"PIM Product Media", {"product_model": self.model, "media_role": "primary_image"}
		)
		self.red_picture = self._place("vp_red", 10)
		self.blue_picture = self._place("vp_blue", 20)
		self.side = self._place("vp_side", 30)
		instance = make_instance(
			"vp_store", "VP", make_system("woocommerce", "WooCommerce").name, base_url="https://s.example"
		)
		self.web = make_surface("vp_web", "Web store", instance.name).name

	def _place(self, code, order):
		asset = make_media_asset(
			code, code, source_type="External URL", external_url=f"https://p.example/{code}.jpg"
		)
		return make_product_media(self.model, asset.name, "alternate_image", sort_order=order).name

	def _mark(self, placement, *keys):
		return version_pictures.mark(
			placement, json.dumps([{"attribute": attribute, "key": key} for attribute, key in keys])
		)

	def _sealed(self, code):
		sku = self.skus[code]
		offer = frappe.db.exists("PIM Sellable Offer", {"sku": sku})
		offer = offer or make_offer(f"vp-{code}", sku, "Each").name
		listing = frappe.db.exists("PIM Listing", {"sellable_offer": offer})
		listing = listing or make_listing(offer, self.web).name
		return _walk(listing, require_content=False)

	def _codes(self, code):
		return self._sealed(code)["variant"].get("pictures")

	def test_a_shop_is_told_the_pictures_of_each_version(self):
		self.assertIsNone(self._codes("red-1"), "nothing is said until a picture is marked")
		self._mark(self.red_picture, (self.colour, self.red))
		self.assertEqual(self._codes("red-1"), ["vp_red"])
		self.assertEqual(self._codes("red-4"), ["vp_red"], "the mark is on the colour, whatever the size")
		self.assertEqual(self._codes("blue-1"), [])
		self.assertEqual(self._sealed("blue-1")["variant"]["pictures_of_others"], ["vp_red"])
		self.assertEqual(len(self._sealed("blue-1")["media"]), 4, "the product keeps all its pictures")

	def test_two_colours_are_or_and_a_size_is_and(self):
		self._mark(self.side, (self.colour, self.red), (self.colour, self.blue), (self.volume, "4"))
		self.assertEqual(self._codes("red-4"), ["vp_side"])
		self.assertEqual(self._codes("blue-4"), ["vp_side"])
		self.assertEqual(self._codes("red-1"), [])

	def test_only_pictures_the_shop_shows_and_in_its_order(self):
		self._mark(self.red_picture, (self.colour, self.red))
		self._mark(self.side, (self.colour, self.red))
		choose(
			self.model, self.web, pictures=OWN, chosen=json.dumps([self.main, self.side, self.red_picture])
		)
		self.assertEqual(self._codes("red-1"), ["vp_side", "vp_red"])
		choose(self.model, self.web, chosen=json.dumps([self.main]))
		self.assertIsNone(self._codes("red-1"))

	def test_the_first_picture_of_each_item_for_other_apps(self):
		self._mark(self.red_picture, (self.colour, self.red))
		found = api.first_version_pictures()
		asset = frappe.db.get_value("PIM Product Media", self.red_picture, "media_asset")
		self.assertEqual({found.get(self.skus["red-1"]), found.get(self.skus["red-4"])}, {asset})
		self.assertNotIn(self.skus["blue-1"], found)
		frappe.db.set_value("PIM Product Media", self.red_picture, "only_where_chosen", 1)
		self.assertNotIn(self.skus["red-1"], api.first_version_pictures())

	def test_the_product_page(self):
		page = self._mark(self.red_picture, (self.colour, self.red))
		marked = {row["product_media"]: row["versions"] for row in page["pictures"]}
		self.assertEqual(
			marked[self.red_picture], [{"attribute": self.colour, "key": self.red, "label": "Red"}]
		)
		self.assertEqual(marked[self.side], [])
		self.assertEqual(
			[[value["label"] for value in kind["values"]] for kind in page["picture_versions"]],
			[["Red", "Blue"], ["1", "4"]],
		)
		page = self._mark(self.red_picture)
		self.assertFalse(any(row["versions"] for row in page["pictures"]))

	def test_a_value_no_version_has_is_refused(self):
		green = make_option(self.colour, "green", "Green").name
		with self.assertRaises(frappe.ValidationError):
			self._mark(self.red_picture, (self.colour, green))

	def test_a_mark_stays_and_the_picture_can_be_saved_after_its_version_went(self):
		self._mark(self.red_picture, (self.colour, self.red))
		for code in ("red-1", "red-4"):
			frappe.db.set_value("PIM SKU", self.skus[code], "enabled", 0)
		doc = frappe.get_doc("PIM Product Media", self.red_picture)
		doc.alt_text = "A red tin"
		doc.save()
		self.assertEqual(doc.shown_versions[0].value_label, "Red")
		self.assertEqual(len(product(self.model)["pictures"]), 4)

	def test_a_renamed_option_keeps_its_pictures(self):
		self._mark(self.red_picture, (self.colour, self.red))
		frappe.rename_doc("PIM Attribute Option", self.red, f"{self.colour}-crimson", force=True)
		self.assertEqual(self._codes("red-1"), ["vp_red"])

	def test_arranging_the_shared_pictures(self):
		page = version_pictures.arrange(
			self.model, json.dumps([self.side, self.main, self.blue_picture, self.red_picture])
		)
		wanted = [self.main, self.side, self.blue_picture, self.red_picture]
		self.assertEqual(
			[row["product_media"] for row in page["pictures"]], wanted, "the main one stays first"
		)
		shops = {row["surface"]: row for row in page["shops"]["rows"]}
		self.assertEqual(shops[self.web]["shown"]["pictures"], wanted)
		sent = [
			row["asset_code"]
			for row in self._sealed("red-1")["media"]
			if row["media_role"] != "primary_image"
		]
		self.assertEqual(sent, ["vp_side", "vp_blue", "vp_red"])
		with self.assertRaises(frappe.ValidationError):
			version_pictures.arrange(self.model, json.dumps([self.main, self.side]))

	def test_who_may_change_it_and_when(self):
		reader = make_user("vp-reviewer@example.com", "PIM Reviewer")
		frappe.set_user(reader.name)
		with self.assertRaises(frappe.PermissionError):
			self._mark(self.red_picture, (self.colour, self.red))
		with self.assertRaises(frappe.PermissionError):
			version_pictures.arrange(
				self.model, json.dumps([self.main, self.side, self.blue_picture, self.red_picture])
			)
		frappe.set_user("Administrator")
		frappe.db.set_value("PIM Product Model", self.model, "editorial_state", "Approved")
		with self.assertRaises(frappe.ValidationError):
			self._mark(self.red_picture, (self.colour, self.red))
