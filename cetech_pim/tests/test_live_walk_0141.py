# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Fixes from the first walk of the live site, 13 November 2026.

Three logins, an Editor, a Reviewer and a Manager, were looked at on pim.cetechbpa.com
without saving anything. What they showed and the release notes: CHANGELOG, 0.14.1.
"""

import json
import os

import frappe

from cetech_pim.services.locales import LOCALE_FIELDS, ensure_locale_defaults, primary_locale
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import ensure_language, make_user


def _definition(doctype_folder):
	path = os.path.join(
		os.path.dirname(os.path.dirname(__file__)), "pim", "doctype", doctype_folder, f"{doctype_folder}.json"
	)
	with open(path, encoding="utf-8") as handle:
		return json.load(handle)


class TestANewListingStartsInTheMainLanguage(PIMTestCase):
	def test_the_locale_boxes_start_at_the_primary_locale(self):
		ensure_locale_defaults()
		self.assertEqual(primary_locale(), "en-GH")
		for doctype, fieldname in LOCALE_FIELDS:
			self.assertEqual(frappe.get_meta(doctype).get_field(fieldname).default, "en-GH", doctype)
		# Run again: nothing is added.
		before = frappe.db.count("Property Setter", {"property": "default", "field_name": "locale"})
		ensure_locale_defaults()
		self.assertEqual(
			frappe.db.count("Property Setter", {"property": "default", "field_name": "locale"}), before
		)

	def test_the_start_follows_the_setting_when_a_manager_changes_it(self):
		ensure_language("fr", "French")
		# The form's definition is cached outside the database, so it is read afresh once this
		# test has been undone.
		for doctype, _fieldname in LOCALE_FIELDS:
			self.addCleanup(frappe.clear_cache, doctype=doctype)
		settings = frappe.get_doc("PIM Settings")
		settings.primary_locale = "fr"
		if not any(row.locale == "fr" for row in settings.required_locales):
			settings.append("required_locales", {"locale": "fr"})
		frappe.flags.pim_skip_health_schedule = True
		try:
			settings.save()
		finally:
			frappe.flags.pim_skip_health_schedule = False
		for doctype, fieldname in LOCALE_FIELDS:
			self.assertEqual(frappe.get_meta(doctype).get_field(fieldname).default, "fr", doctype)
			self.assertEqual(
				frappe.db.count(
					"Property Setter", {"doc_type": doctype, "field_name": fieldname, "property": "default"}
				),
				1,
			)

	def test_a_language_that_is_sent_is_kept(self):
		"""The start is only a start: what the person chooses, or a link passes, is what is saved."""
		ensure_locale_defaults()
		ensure_language("fr", "French")
		doc = frappe.new_doc("PIM Localized Content")
		self.assertEqual(doc.locale, "en-GH")
		chosen = frappe.new_doc("PIM Localized Content")
		chosen.locale = "fr"
		self.assertEqual(chosen.locale, "fr")


class TestLandingWithARoleEveryoneGets(PIMTestCase):
	def setUp(self):
		super().setUp()
		if not frappe.db.exists("Role", "LMS Student"):
			frappe.get_doc({"doctype": "Role", "role_name": "LMS Student", "desk_access": 1}).insert(
				ignore_permissions=True
			)

	def test_the_learning_apps_own_role_does_not_keep_a_catalogue_login_off_the_pim(self):
		editor = make_user("walk.editor@example.com", "PIM Editor")
		frappe.db.set_value("User", editor.name, "default_app", None)
		editor.reload()
		editor.append("roles", {"role": "LMS Student"})
		editor.save(ignore_permissions=True)
		self.assertEqual(editor.default_app, "cetech_pim")

	def test_that_role_alone_is_not_a_pim_login(self):
		student = make_user("walk.student@example.com", "LMS Student")
		self.assertFalse(student.default_app)

	def test_a_role_that_was_given_still_counts(self):
		mixed = make_user("walk.mixed@example.com", "PIM Editor")
		frappe.db.set_value("User", mixed.name, "default_app", None)
		mixed.reload()
		mixed.append("roles", {"role": "LMS Student"})
		mixed.append("roles", {"role": "Stock User"})
		mixed.save(ignore_permissions=True)
		self.assertFalse(mixed.default_app)


class TestWhatTheFormsSay(PIMTestCase):
	def test_the_series_boxes_are_off_the_item_and_listing_forms(self):
		for folder in ("pim_sku", "pim_listing"):
			field = next(row for row in _definition(folder)["fields"] if row["fieldname"] == "naming_series")
			self.assertEqual(int(field.get("hidden") or 0), 1, folder)
			# Hidden and compulsory only works with a value already in it.
			self.assertEqual(field.get("default"), field["options"].split("\n")[0], folder)

	def test_the_help_under_store_sku_is_fixed_matches_the_rule(self):
		fields = {row["fieldname"]: row for row in _definition("pim_sellable_offer")["fields"]}
		text = fields["store_sku_locked"]["description"]
		self.assertIn("the item and the quantity of this offer cannot change", text)
		self.assertIn("The name and the pack unit can still be changed", text)

	def test_the_three_short_forms_say_which_comes_first(self):
		surface = _definition("pim_sales_surface")["description"]
		self.assertIn("first an External System, then an External Instance, then the Sales Surface", surface)
		self.assertIn("Create its External System first", _definition("pim_external_instance")["description"])
		self.assertIn("Create this first", _definition("pim_external_system")["description"])
		for folder in ("pim_sales_surface", "pim_external_instance", "pim_external_system"):
			self.assertNotIn("credential", _definition(folder)["description"].lower())
