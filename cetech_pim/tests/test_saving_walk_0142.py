# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Fixes from the first walk of the live site that saved records, 13 and 14 November 2026.

An Editor, a Reviewer and a Manager took the two example products to approved listings and
store plans on pim.cetechbpa.com. Every step worked. What was rough is in the CHANGELOG
under 0.14.2 and in the evidence folder named there.
"""

import json
import os
from types import SimpleNamespace

import frappe

from cetech_pim.permissions import APP_NAME, land_on_pim_after_sign_in
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import make_user


def _definition(doctype_folder):
	path = os.path.join(
		os.path.dirname(os.path.dirname(__file__)), "pim", "doctype", doctype_folder, f"{doctype_folder}.json"
	)
	with open(path, encoding="utf-8") as handle:
		return json.load(handle)


class TestSigningInLandsOnThePim(PIMTestCase):
	"""Frappe's sign-in sends a desk user to the site's home page, not to their Default App.

	Helpdesk sets that home page for the whole site. `get_home_page` returns
	`frappe.local.flags.home_page` first when it is set, and outside tests only, so these
	tests look at the flag and not at what `get_home_page` returns.
	"""

	def setUp(self):
		super().setUp()
		frappe.local.flags.home_page = None

	def tearDown(self):
		frappe.local.flags.home_page = None
		super().tearDown()

	def _sign_in(self, user):
		land_on_pim_after_sign_in(login_manager=SimpleNamespace(user=user))
		return frappe.local.flags.home_page

	def test_a_catalogue_login_is_sent_to_the_pim(self):
		editor = make_user("landing.editor@example.com", "PIM Editor")
		self.assertEqual(editor.default_app, APP_NAME)
		self.assertEqual(self._sign_in(editor.name), "/desk/product-information-management")

	def test_the_address_is_the_one_on_the_pims_own_tile(self):
		editor = make_user("landing.tile@example.com", "PIM Editor")
		tile = next(row for row in frappe.get_hooks("add_to_apps_screen") if row.get("name") == APP_NAME)
		self.assertEqual(self._sign_in(editor.name), tile["route"])

	def test_a_login_that_starts_elsewhere_is_left_alone(self):
		mixed = make_user("landing.mixed@example.com", "PIM Editor")
		frappe.db.set_value("User", mixed.name, "default_app", "erpnext")
		frappe.clear_document_cache("User", mixed.name)
		self.assertFalse(self._sign_in(mixed.name))

	def test_a_login_with_no_starting_app_is_left_alone(self):
		stock = make_user("landing.stock@example.com", "Stock User")
		self.assertFalse(stock.default_app)
		self.assertFalse(self._sign_in(stock.name))

	def test_administrator_guest_and_nobody_are_left_alone(self):
		for user in ("Administrator", "Guest", None, ""):
			self.assertFalse(self._sign_in(user), user)
		land_on_pim_after_sign_in()
		self.assertFalse(frappe.local.flags.home_page)

	def test_the_rule_is_on_the_sign_in_hook(self):
		self.assertIn("cetech_pim.permissions.land_on_pim_after_sign_in", frappe.get_hooks("on_login"))


class TestWhatTheSetUpFormsSay(PIMTestCase):
	def test_each_code_box_says_what_it_is(self):
		"""0.14.2 explained each typed code. Since 0.15 (decision D28) none is typed: the store and
		the sales surface are given theirs, and the store system's is chosen from a list."""
		for folder, fieldname, words in (
			("pim_external_system", "system_code", "It cannot be changed after the first save."),
			("pim_external_instance", "instance_code", "given by the PIM"),
			("pim_sales_surface", "surface_code", "given by the PIM"),
		):
			field = next(row for row in _definition(folder)["fields"] if row["fieldname"] == fieldname)
			text = field.get("description") or ""
			self.assertIn(words, text, folder)
			self.assertNotIn("small letters", text, folder)
			self.assertNotIn("Stable identity", text, folder)

	def test_the_environment_box_says_what_it_is_for(self):
		fields = {row["fieldname"]: row for row in _definition("pim_external_instance")["fields"]}
		text = fields["environment"]["description"]
		self.assertNotIn("Metadata", text)
		self.assertIn("choosing Production connects to nothing", text)


class TestAProductsRecordCodeStays(PIMTestCase):
	"""Since 0.13 the PIM gives a product its record code and staff type none (decision D21).

	Frappe's Rename on the form's menu would let anyone who may change a product retype
	that code. It is off. The product's name is an ordinary box on the form and is not
	affected.
	"""

	def test_rename_is_off_for_a_product(self):
		self.assertEqual(int(_definition("pim_product_model").get("allow_rename") or 0), 0)
		self.assertEqual(int(frappe.get_meta("PIM Product Model").allow_rename or 0), 0)

	def test_the_name_of_a_product_can_still_be_changed(self):
		field = frappe.get_meta("PIM Product Model").get_field("product_name")
		self.assertFalse(int(field.read_only or 0))
