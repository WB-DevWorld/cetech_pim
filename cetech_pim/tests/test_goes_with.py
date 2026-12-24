# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The products a customer may also need with this one (D51)."""

import frappe

from cetech_pim import api
from cetech_pim.publication.contract import build_publication_contract
from cetech_pim.services import goes_with, simple
from cetech_pim.tests.base import PIMTestCase, validation_errors
from cetech_pim.tests.factories import make_listing, make_model, make_user
from cetech_pim.tests.test_french import FrenchCatalogue


class TestGoesWith(FrenchCatalogue, PIMTestCase):
	def setUp(self):
		super().setUp()
		self.built = self.french_catalogue("gwmain")
		self.main = self.built.model.name
		family = self.built.model.product_family
		self.hose, self.clip, self.spray = (
			make_model(f"gw_{code}", name, family, []).name
			for code, name in (("hose", "Gas hose"), ("clip", "Hose clip"), ("spray", "Leak spray"))
		)
		self.editor, self.reviewer, self.manager = self.people("goeswith")

	def _choose(self, user, *products):
		frappe.set_user(user.name)
		try:
			return goes_with.choose(self.main, frappe.as_json(products))
		finally:
			frappe.set_user("Administrator")

	def test_an_editor_picks_them_in_order_and_other_apps_read_them(self):
		self.assertEqual(api.goes_with([self.main]), {self.main: []})
		page = self._choose(self.editor, self.hose, self.clip)
		self.assertEqual(
			[row["product_name"] for row in page["goes_with"]["rows"]], ["Gas hose", "Hose clip"]
		)
		self.assertTrue(page["goes_with"]["can_choose"])
		self._choose(self.editor, self.clip, self.hose, self.spray)
		self.assertEqual(
			api.goes_with([self.main, self.hose]),
			{self.main: [self.clip, self.hose, self.spray], self.hose: []},
		)

	def test_what_cannot_be_picked(self):
		for products in ((self.main,), (self.hose, self.hose), ("not-a-product",)):
			with self.assertRaises((*validation_errors(), frappe.LinkValidationError)):
				self._choose(self.editor, *products)
		family = self.built.model.product_family
		many = [make_model(f"gw_{at}", f"More {at}", family, []).name for at in range(goes_with.MOST + 1)]
		with self.assertRaises(validation_errors()):
			self._choose(self.editor, *many)
		self.assertTrue(self._choose(self.editor, *many[:-1])["goes_with"]["full"])

	def test_one_no_longer_sold_is_kept_for_a_person_and_not_told_to_shops(self):
		self._choose(self.editor, self.hose, self.clip, self.spray)
		frappe.db.set_value("PIM Product Model", self.hose, "enabled", 0)
		frappe.db.set_value("PIM Product Model", self.clip, "lifecycle_status", "Discontinued")
		self.assertEqual(api.goes_with([self.main]), {self.main: [self.spray]})
		rows = goes_with.for_page(frappe.get_doc("PIM Product Model", self.main))["rows"]
		self.assertEqual([row["in_use"] for row in rows], [False, False, True])
		self.assertNotIn(self.hose, [row["value"] for row in simple.choices("product", "Gas hose")])
		self.assertEqual([row["value"] for row in simple.choices("product", "Leak spr")], [self.spray])

	def test_a_change_after_approval_is_a_managers_and_keeps_the_approval_and_the_sealed_copy(self):
		self.approve(self.built.model, self.editor, self.reviewer, self.manager)
		listing = make_listing(
			self.built.offer.name, self.built.surface.name, locale="en-GH", audiences=["retail"]
		)
		before = build_publication_contract(listing.name)
		for user in (self.editor, self.reviewer, make_user("pim.viewer.gw@example.com", "PIM Viewer")):
			with self.assertRaises(frappe.PermissionError):
				self._choose(user, self.hose)
		page = self._choose(self.manager, self.hose)
		self.assertEqual(page["stage"]["key"], "approved")
		self.assertEqual(api.goes_with([self.main]), {self.main: [self.hose]})
		self.assertEqual(build_publication_contract(listing.name), before)

	def test_a_product_deleted_leaves_the_lists_it_was_on(self):
		self._choose(self.editor, self.hose, self.clip)
		frappe.delete_doc("PIM Product Model", self.hose)
		self.assertEqual(api.goes_with([self.main]), {self.main: [self.clip]})
