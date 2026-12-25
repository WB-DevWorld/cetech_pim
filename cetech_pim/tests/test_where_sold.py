# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Where a product may not be sold (D33): Not Sold Online, Not Sold On, and businesses kept off a
sales surface. A bar makes the listing there Not Ready; taking it away gives the listing back its
readiness and its approval as they were."""

import frappe

from cetech_pim import api
from cetech_pim.patches.v0_35.listings_of_retired_products import execute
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
	make_sku,
	make_surface,
	make_system,
)


class TestWhereSold(PIMTestCase):
	def setUp(self):
		super().setUp()
		group = make_group("ws_group", "Where sold")
		voltage = make_attribute("ws_voltage", "Voltage", group.name, "Decimal")
		family = make_family("ws_family", "Where sold", [{"attribute": voltage.name, "required": 1}])
		self.model = make_model(
			"ws_model",
			"Where sold",
			family.name,
			[{"attribute": voltage.name, "value_decimal": 240}],
			manufacturer_model="WS-1",
		)
		item = make_item("WS-ITEM", item_name="Where sold")
		sku = make_sku(self.model.name, item.name)
		self.offer = make_offer("ws-each", sku.name, "Each", quantity=1)
		make_catalogue_complete(self.model)
		self.model.reload()
		system = make_system("woocommerce", "WooCommerce")
		instance = make_instance("ws_store", "WS Store", system.name, base_url="https://store.example")
		self.web = make_surface("ws_web", "Web store", instance.name)
		self.app = make_surface("ws_app", "Matlao app", instance.name, surface_kind="Marketplace")
		self.till = make_surface("ws_till", "Shop till", instance.name, surface_kind="POS")

	def _listing(self, surface):
		return make_listing(self.offer.name, surface.name, audiences=["retail"])

	def _readiness(self, listing):
		return frappe.db.get_value("PIM Listing", listing.name, "listing_readiness")

	def _product(self):
		return frappe.get_doc("PIM Product Model", self.model.name)

	def test_nothing_is_barred_until_someone_says_so(self):
		for surface in (self.web, self.app, self.till):
			self.assertIsNone(sale_bar(self.model.name, surface.name))
			self.assertTrue(api.may_be_sold_on(self.model.name, surface.name))
			self.assertEqual(self._listing(surface).listing_readiness, "Ready")

	def test_not_sold_on_keeps_the_product_off_that_surface_only(self):
		on_app = self._listing(self.app)
		on_web = self._listing(self.web)
		revision = self._product().editorial_revision
		product = self._product()
		product.append("not_sold_on", {"sales_surface": self.app.name, "reason": "Brand rule"})
		product.save()
		self.assertEqual(product.editorial_revision, revision, "a bar needs no new approval")
		self.assertEqual(self._readiness(on_app), "Not Ready")
		self.assertEqual(self._readiness(on_web), "Ready")
		self.assertIn("Brand rule", sale_bar(self.model.name, self.app.name))
		self.assertTrue(
			frappe.db.exists(
				"PIM Quality Issue",
				{
					"entity_doctype": "PIM Listing",
					"entity_name": on_app.name,
					"quality_rule": "listing_not_sold_here",
					"status": "Open",
				},
			)
		)
		product.reload()
		product.set("not_sold_on", [])
		product.save()
		self.assertEqual(self._readiness(on_app), "Ready")
		self.assertIsNone(sale_bar(self.model.name, self.app.name))

	def test_not_sold_online_leaves_only_the_till(self):
		on_web = self._listing(self.web)
		on_app = self._listing(self.app)
		on_till = self._listing(self.till)
		product = self._product()
		product.not_sold_online = 1
		product.save()
		self.assertEqual(self._readiness(on_web), "Not Ready")
		self.assertEqual(self._readiness(on_app), "Not Ready")
		self.assertEqual(self._readiness(on_till), "Ready")
		self.assertIn("Not Sold Online", sale_bar(self.model.name, self.web.name))

	def test_discontinued_and_archived_leave_only_the_till(self):
		on_web = self._listing(self.web)
		on_till = self._listing(self.till)
		for status in ("Discontinued", "Archived"):
			product = self._product()
			product.lifecycle_status = status
			product.save()
			self.assertIn(status, sale_bar(self.model.name, self.web.name))
			self.assertFalse(api.may_be_sold_on(self.model.name, self.app.name))
			self.assertIsNone(sale_bar(self.model.name, self.till.name))
			self.assertEqual(self._readiness(on_web), "Not Ready")
			self.assertEqual(self._readiness(on_till), "Ready")
		for status in ("Active", "Draft"):
			product = self._product()
			product.lifecycle_status = status
			product.save()
			self.assertIsNone(sale_bar(self.model.name, self.web.name))
			self.assertEqual(self._readiness(on_web), "Ready")

	def test_listings_of_products_retired_before_this_rule_are_worked_out_again(self):
		on_web = self._listing(self.web)
		frappe.db.set_value("PIM Product Model", self.model.name, "lifecycle_status", "Discontinued")
		self.assertEqual(self._readiness(on_web), "Ready")
		before = self._product()
		execute()
		self.assertEqual(self._readiness(on_web), "Not Ready")
		after = self._product()
		self.assertEqual(
			(after.modified, after.editorial_revision), (before.modified, before.editorial_revision)
		)

	def test_who_marked_it_and_when_is_kept_and_cannot_be_typed(self):
		product = self._product()
		product.update({"not_sold_online": 1, "not_sold_online_reason": "Recall"})
		product.not_sold_online_by = "Guest"
		product.save()
		self.assertEqual(product.not_sold_online_by, "Administrator")
		self.assertIn("Recall", sale_bar(self.model.name, self.web.name))
		since = self._product().not_sold_online_on
		product = self._product()
		product.not_sold_online_on = "2020-01-01 00:00:00"
		product.save()
		self.assertEqual(self._product().not_sold_online_on, since)
		product = self._product()
		product.not_sold_online = 0
		product.save()
		product = self._product()
		self.assertFalse(
			product.not_sold_online_by or product.not_sold_online_on or product.not_sold_online_reason
		)

	def test_a_business_kept_off_a_surface(self):
		companies = frappe.get_all("Company", pluck="name", order_by="name", limit=2)
		if not companies:
			self.skipTest("This site has no Company.")
		owner = companies[0]
		on_app = self._listing(self.app)
		surface = frappe.get_doc("PIM Sales Surface", self.app.name)
		surface.append("businesses_not_sold_here", {"owning_business": owner, "reason": "Own shop only"})
		surface.save()
		# The product names no owner yet: the surface's list does not reach it.
		self.assertIsNone(sale_bar(self.model.name, self.app.name))
		# The owner of an ERPNext Item, passed by a store app, does.
		self.assertIn("Own shop only", sale_bar(self.model.name, self.app.name, owners=(owner,)))
		frappe.db.set_value("PIM Product Model", self.model.name, "owning_business", owner)
		self.assertIn(owner, sale_bar(self.model.name, self.app.name))
		self.assertIsNone(sale_bar(self.model.name, self.web.name))
		on_app.reload()
		on_app.save()
		self.assertEqual(self._readiness(on_app), "Not Ready")

	def test_each_row_needs_a_reason_and_comes_once(self):
		product = self._product()
		product.append("not_sold_on", {"sales_surface": self.app.name, "reason": "  "})
		with self.assertRaises(frappe.ValidationError):
			product.save()
		product = self._product()
		product.append("not_sold_on", {"sales_surface": self.app.name, "reason": "One"})
		product.append("not_sold_on", {"sales_surface": self.app.name, "reason": "Two"})
		with self.assertRaises(frappe.ValidationError):
			product.save()
		companies = frappe.get_all("Company", pluck="name", limit=1)
		if not companies:
			return
		surface = frappe.get_doc("PIM Sales Surface", self.app.name)
		surface.append("businesses_not_sold_here", {"owning_business": companies[0], "reason": ""})
		with self.assertRaises(frappe.ValidationError):
			surface.save()

	def test_the_rule_is_built_in(self):
		self.assertTrue(frappe.db.exists("PIM Quality Rule", "listing_not_sold_here"))
		for name in ("sale_bar", "may_be_sold_on", "item_owner"):
			self.assertIn(name, api.__all__)
