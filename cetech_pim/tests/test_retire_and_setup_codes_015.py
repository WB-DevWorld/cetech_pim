# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Two of Frank's decisions of 18 November 2026.

D27: once a product or a listing has been approved, it is retired, not deleted.
D28: the store and the sales surface get a plain code from the PIM; the store system is a choice
from the kinds of store the installed apps work with.
"""

import json
import os
from unittest.mock import patch

import frappe

from cetech_pim.services import external
from cetech_pim.services.examples import REMOVAL_FLAG
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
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


def _definition(doctype_folder):
	path = os.path.join(
		os.path.dirname(os.path.dirname(__file__)), "pim", "doctype", doctype_folder, f"{doctype_folder}.json"
	)
	with open(path, encoding="utf-8") as handle:
		return json.load(handle)


def _field(doctype_folder, fieldname):
	return next(row for row in _definition(doctype_folder)["fields"] if row["fieldname"] == fieldname)


class TestApprovedRecordsAreRetiredNotDeleted(PIMTestCase):
	def setUp(self):
		super().setUp()
		self.manager = make_user("retire.manager@example.com", "PIM Manager").name

	def _family(self, code):
		group = make_group(f"{code}_group", "Retire")
		note = make_attribute(f"{code}_note", "Note", group.name, "Text")
		return make_family(f"{code}_family", "Retire", [{"attribute": note.name}]), note

	def _product(self, code):
		family, note = self._family(code)
		return make_model(code, code, family.name, [{"attribute": note.name, "value_text": "Standard"}])

	def _listing(self, code):
		model = self._product(code)
		item = make_item(code.upper(), item_name=code)
		sku = make_sku(model.name, item.name)
		offer = make_offer(f"{code}-each", sku.name, "Each", quantity=1)
		system = make_system(f"{code}_sys", "Retire system")
		instance = make_instance(f"{code}_inst", "Retire store", system.name)
		surface = make_surface(f"{code}_surf", "Retire surface", instance.name)
		return make_listing(offer.name, surface.name, audiences=["retail"])

	def _mark_approved(self, doctype, name, state="Approved"):
		# The approval path itself is tested in test_review.py. Here only its marks matter.
		frappe.db.set_value(
			doctype,
			name,
			{"editorial_state": state, "approved_by": "Administrator", "approved_on": frappe.utils.now()},
			update_modified=False,
		)

	def _delete_as(self, user, doctype, name, **kwargs):
		frappe.set_user(user)
		try:
			frappe.delete_doc(doctype, name, **kwargs)
		finally:
			frappe.set_user("Administrator")

	def test_a_manager_cannot_delete_an_approved_product(self):
		model = self._product("retire_product")
		self._mark_approved("PIM Product Model", model.name)
		with self.assertRaises(frappe.ValidationError) as caught:
			self._delete_as(self.manager, "PIM Product Model", model.name)
		self.assertIn("cannot be deleted", str(caught.exception))
		self.assertIn("Discontinued or Archived", str(caught.exception))
		self.assertTrue(frappe.db.exists("PIM Product Model", model.name))

	def test_a_manager_cannot_delete_an_approved_listing(self):
		listing = self._listing("retire_listing")
		self._mark_approved("PIM Listing", listing.name)
		with self.assertRaises(frappe.ValidationError) as caught:
			self._delete_as(self.manager, "PIM Listing", listing.name)
		self.assertIn("untick Enabled", str(caught.exception))
		self.assertTrue(frappe.db.exists("PIM Listing", listing.name))

	def test_reopening_after_approval_does_not_make_it_deletable(self):
		listing = self._listing("retire_reopened")
		self._mark_approved("PIM Listing", listing.name, state="Enrichment")
		with self.assertRaises(frappe.ValidationError):
			self._delete_as(self.manager, "PIM Listing", listing.name)

	def test_what_was_never_approved_can_still_be_deleted(self):
		model = self._product("retire_draft")
		self._delete_as(self.manager, "PIM Product Model", model.name)
		self.assertFalse(frappe.db.exists("PIM Product Model", model.name))
		listing = self._listing("retire_draft_listing")
		self._delete_as(self.manager, "PIM Listing", listing.name)
		self.assertFalse(frappe.db.exists("PIM Listing", listing.name))

	def test_a_system_manager_is_not_held_back(self):
		model = self._product("retire_admin")
		self._mark_approved("PIM Product Model", model.name)
		frappe.delete_doc("PIM Product Model", model.name)
		self.assertFalse(frappe.db.exists("PIM Product Model", model.name))

	def test_remove_example_products_still_takes_approved_records_away(self):
		listing = self._listing("retire_example")
		self._mark_approved("PIM Listing", listing.name)
		self._delete_as(
			self.manager, "PIM Listing", listing.name, ignore_permissions=True, flags={REMOVAL_FLAG: True}
		)
		self.assertFalse(frappe.db.exists("PIM Listing", listing.name))


class TestSetupRecordsGetPlainCodes(PIMTestCase):
	def _system(self):
		return make_system("woocommerce", "WooCommerce")

	def test_a_new_store_is_given_its_code(self):
		system = self._system()
		first = make_instance(None, "CETECH online shop", system.name, environment="Production")
		second = make_instance(None, "CETECH staging shop", system.name)
		self.assertRegex(first.name, r"^PIM-STORE-\d{5}$")
		self.assertRegex(second.name, r"^PIM-STORE-\d{5}$")
		self.assertNotEqual(first.name, second.name)
		self.assertEqual(first.instance_code, first.name)

	def test_a_new_sales_surface_is_given_its_code(self):
		instance = make_instance(None, "CETECH online shop", self._system().name)
		surface = make_surface(None, "Retail", instance.name)
		self.assertRegex(surface.name, r"^PIM-SURFACE-\d{5}$")
		self.assertEqual(surface.surface_code, surface.name)

	def test_a_code_that_is_sent_is_kept(self):
		instance = make_instance("example_store", "Example store", self._system().name)
		surface = make_surface("example_web_store", "Example web store", instance.name)
		self.assertEqual(instance.name, "example_store")
		self.assertEqual(surface.name, "example_web_store")

	def test_a_store_system_needs_its_kind_chosen(self):
		with self.assertRaises(frappe.ValidationError) as caught:
			make_system(None, "No kind")
		self.assertIn("System Code", str(caught.exception))

	def test_the_kinds_of_store_come_from_the_installed_apps(self):
		original = frappe.get_hooks

		def hooks(name=None, *args, **kwargs):
			if name == external.STORE_SYSTEMS_HOOK:
				return {"woocommerce": ["Woo", "WooCommerce"], "empty": []}
			return original(name, *args, **kwargs)

		with patch("frappe.get_hooks", side_effect=hooks):
			self.assertEqual(external.store_system_choices(), {"woocommerce": "WooCommerce"})
			self.assertEqual(
				external.read_store_system_choices(),
				[{"value": "woocommerce", "label": "WooCommerce"}],
			)
			# A saved record whose kind no installed app declares still shows its own code.
			self.assertEqual(
				external.read_store_system_choices("example_store_system")[-1],
				{"value": "example_store_system", "label": "example_store_system"},
			)

	def test_the_forms_ask_for_no_typed_code(self):
		for folder, fieldname in (
			("pim_external_instance", "instance_code"),
			("pim_sales_surface", "surface_code"),
		):
			field = _field(folder, fieldname)
			self.assertEqual(field.get("hidden"), 1, folder)
			self.assertFalse(field.get("reqd"), folder)
		system_code = _field("pim_external_system", "system_code")
		self.assertEqual(system_code["fieldtype"], "Select")
		self.assertEqual(system_code.get("set_only_once"), 1)
		self.assertFalse(system_code.get("options"))
