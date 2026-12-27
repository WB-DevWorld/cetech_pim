# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Goods that are not new, or have a lowest age to buy, stay off a shop that has not said it can show
them (D82). The till is not asked."""

import frappe

from cetech_pim import api
from cetech_pim.patches.v0_44.listings_of_goods_a_shop_cannot_show import execute
from cetech_pim.services.where_sold import sale_bar
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	make_attribute,
	make_catalogue_complete,
	make_family,
	make_group,
	make_instance,
	make_item,
	make_listing,
	make_model,
	make_offer,
	make_option,
	make_sku,
	make_surface,
	make_system,
)


class TestGoodsAShopCanShow(PIMTestCase):
	def setUp(self):
		super().setUp()
		self.group = make_group("gs_group", "Goods")
		self._choice("condition", "Condition", (("new", "New"), ("used", "Used"), ("open_box", "Open box")))
		self._choice("age_limit", "Lowest age to buy", (("18", "18"), ("none", "None")))
		system = make_system("woocommerce", "WooCommerce")
		instance = make_instance("gs_store", "GS Store", system.name, base_url="https://store.example")
		self.web = make_surface("gs_web", "Web store", instance.name)
		self.app = make_surface("gs_app", "Matlao app", instance.name, surface_kind="Marketplace")
		self.till = make_surface("gs_till", "Shop till", instance.name, surface_kind="POS")

	def _choice(self, code, name, options):
		if not frappe.db.exists("PIM Attribute", code):
			make_attribute(code, name, self.group.name, "Select")
		for option, label in options:
			if not frappe.db.exists("PIM Attribute Option", f"{code}-{option}"):
				make_option(code, option, label)

	def _product(self, by_version=False):
		family = make_family(
			"gs_family",
			"Goods",
			[
				{"attribute": "condition", "variant_dimension": int(by_version)},
				{"attribute": "age_limit"},
			],
		)
		model = make_model("gs_model", "Goods", family.name, manufacturer_model="GS-1")
		make_catalogue_complete(model)
		self.model = model.name
		return model

	def _offer(self, **values):
		sku = make_sku(self.model, make_item("GS-ITEM", item_name="Goods").name, **values)
		return make_offer("gs-each", sku.name, "Each", quantity=1)

	def _say(self, code, option):
		product = frappe.get_doc("PIM Product Model", self.model)
		rows = [row for row in product.attribute_values if row.attribute != code]
		product.set("attribute_values", rows)
		if option:
			product.append("attribute_values", {"attribute": code, "value_option": f"{code}-{option}"})
		product.save()

	def _tick(self, surface, field):
		doc = frappe.get_doc("PIM Sales Surface", surface.name)
		doc.set(field, 1)
		doc.save()

	def _readiness(self, listing):
		return frappe.db.get_value("PIM Listing", listing.name, "listing_readiness")

	def test_goods_that_are_not_new(self):
		self._product()
		offer = self._offer()
		on_web, on_app, on_till = (
			make_listing(offer.name, place.name, audiences=["retail"])
			for place in (self.web, self.app, self.till)
		)
		self.assertIsNone(sale_bar(self.model, self.web.name), "nobody has said what it is")
		self._say("condition", "new")
		self.assertIsNone(sale_bar(self.model, self.web.name))
		self.assertEqual(self._readiness(on_web), "Ready")
		for option, label in (("used", "Used"), ("open_box", "Open box")):
			self._say("condition", option)
			why = sale_bar(self.model, self.web.name)
			self.assertIn(label, why)
			self.assertIn("Web store", why)
			self.assertFalse(api.may_be_sold_on(self.model, self.app.name))
			self.assertIsNone(sale_bar(self.model, self.till.name))
			self.assertEqual(self._readiness(on_web), "Not Ready")
			self.assertEqual(self._readiness(on_till), "Ready")
		# One shop says it can show them. The other still can't.
		self._tick(self.web, "shows_goods_not_new")
		self.assertIsNone(sale_bar(self.model, self.web.name))
		self.assertEqual(self._readiness(on_web), "Ready")
		self.assertEqual(self._readiness(on_app), "Not Ready")

	def test_goods_with_a_lowest_age(self):
		self._product()
		listing = make_listing(self._offer().name, self.web.name, audiences=["retail"])
		self._say("age_limit", "none")
		self.assertIsNone(sale_bar(self.model, self.web.name))
		self._say("age_limit", "18")
		self.assertIn("18", sale_bar(self.model, self.web.name))
		self.assertEqual(self._readiness(listing), "Not Ready")
		self._tick(self.web, "shows_goods_not_new")
		self.assertIn("18", sale_bar(self.model, self.web.name), "the other tick does not cover it")
		self._tick(self.web, "shows_goods_with_lowest_age")
		self.assertIsNone(sale_bar(self.model, self.web.name))
		self.assertEqual(self._readiness(listing), "Ready")
		self._say("age_limit", None)
		self.assertIsNone(sale_bar(self.model, self.app.name))

	def test_one_version_that_is_not_new_keeps_the_product_off(self):
		self._product(by_version=True)
		offer = self._offer(variant_values=[{"attribute": "condition", "value_option": "condition-new"}])
		listing = make_listing(offer.name, self.web.name, audiences=["retail"])
		self.assertEqual(self._readiness(listing), "Ready")
		used = make_sku(
			self.model,
			make_item("GS-ITEM-USED", item_name="Goods, used").name,
			variant_values=[{"attribute": "condition", "value_option": "condition-used"}],
		)
		self.assertIn("Used", sale_bar(self.model, self.web.name))
		self.assertEqual(self._readiness(listing), "Not Ready")
		used.reload()
		used.enabled = 0
		used.save()
		self.assertIsNone(sale_bar(self.model, self.web.name))
		self.assertEqual(self._readiness(listing), "Ready")

	def test_listings_from_before_this_rule_are_worked_out_again(self):
		self._product()
		listing = make_listing(self._offer().name, self.web.name, audiences=["retail"])
		self._say("condition", "used")
		frappe.db.set_value("PIM Listing", listing.name, "listing_readiness", "Ready")
		before = frappe.get_doc("PIM Product Model", self.model)
		execute()
		self.assertEqual(self._readiness(listing), "Not Ready")
		after = frappe.get_doc("PIM Product Model", self.model)
		self.assertEqual(
			(after.modified, after.editorial_revision), (before.modified, before.editorial_revision)
		)

	def test_a_shop_starts_as_one_that_cannot(self):
		meta = frappe.get_meta("PIM Sales Surface")
		for field in ("shows_goods_not_new", "shows_goods_with_lowest_age"):
			self.assertEqual(int(meta.get_field(field).default), 0)
			self.assertFalse(int(self.web.get(field) or 0))
