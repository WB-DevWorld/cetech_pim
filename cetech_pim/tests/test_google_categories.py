# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Google's product categories: the list, loaded once, in English and in French."""

import frappe

from cetech_pim.services import google_categories as google
from cetech_pim.tests.base import PIMTestCase, validation_errors
from cetech_pim.tests.factories import make_user

DOCTYPE = google.DOCTYPE


class TestGoogleCategoryList(PIMTestCase):
	def test_the_two_files_are_google_list_of_2021_09_21_with_the_same_numbers(self):
		version_en, english = google.read_taxonomy_file(google.data_file("en"))
		version_fr, french = google.read_taxonomy_file(google.data_file("fr"))
		self.assertEqual(version_en, "2021-09-21")
		self.assertEqual(version_fr, "2021-09-21")
		self.assertEqual(len(english), 5595)
		self.assertEqual(len(french), 5595)
		self.assertEqual(set(english), set(french))
		self.assertEqual(english[632], "Hardware")
		self.assertEqual(french[632], "Quincaillerie")

	def test_the_site_holds_the_whole_list_in_both_languages(self):
		google.ensure_google_categories()
		self.assertEqual(frappe.db.count(DOCTYPE, {"in_current_list": 1}), 5595)
		self.assertEqual(frappe.db.count(DOCTYPE, {"taxonomy_version": "2021-09-21"}), 5595)
		self.assertTrue(google.google_categories_loaded())
		self.assertEqual(frappe.db.count(DOCTYPE, {"level": 1}), 21)
		self.assertFalse(frappe.db.exists(DOCTYPE, {"path_fr": ["in", ("", None)]}))
		hardware = frappe.get_doc(DOCTYPE, "632")
		self.assertEqual((hardware.google_id, hardware.path, hardware.name_en), (632, "Hardware", "Hardware"))
		self.assertEqual((hardware.path_fr, hardware.name_fr), ("Quincaillerie", "Quincaillerie"))
		self.assertEqual((hardware.level, hardware.parent_google_category), (1, None))
		# A category three levels down knows the one above it, in both languages.
		deep = frappe.db.get_value(
			DOCTYPE,
			{"level": 3, "path": ["like", "Hardware > Tools > %"]},
			["name", "path", "path_fr", "parent_google_category", "name_en"],
			as_dict=True,
		)
		parent = frappe.db.get_value(
			DOCTYPE, deep.parent_google_category, ["path", "path_fr", "level"], as_dict=True
		)
		self.assertEqual(parent.path, "Hardware > Tools")
		self.assertEqual(parent.level, 2)
		self.assertEqual(deep.path, f"{parent.path} > {deep.name_en}")
		self.assertTrue(deep.path_fr.startswith(parent.path_fr + " > "))

	def test_loading_again_does_nothing_when_the_list_is_there(self):
		google.ensure_google_categories()
		modified = frappe.db.get_value(DOCTYPE, "632", "modified")
		self.assertEqual(google.ensure_google_categories(), {"changed": False})
		# Asked to load anyway, it finds nothing to add or correct.
		result = google.load_google_categories()
		self.assertEqual(
			(result["changed"], result["added"], result["corrected"], result["withdrawn"]), (False, 0, 0, 0)
		)
		self.assertEqual(result["count"], 5595)
		self.assertEqual(frappe.db.get_value(DOCTYPE, "632", "modified"), modified)

	def test_a_missing_or_altered_category_is_put_back_and_a_withdrawn_one_kept(self):
		google.ensure_google_categories()
		frappe.db.delete(DOCTYPE, {"name": ["in", ["1167", "632"]]})
		frappe.db.set_value(DOCTYPE, "1", "path_fr", "Animaux (changed)", update_modified=False)
		# A category that is not in the files, as one Google would take out in a later version.
		frappe.db.sql(
			"""
			insert into `tabPIM Google Category`
				(name, creation, modified, modified_by, owner, docstatus, idx, google_id, path, name_en,
				level, taxonomy_version, in_current_list)
			values ('99999991', now(), now(), 'Administrator', 'Administrator', 0, 0, 99999991,
				'Old > Gone', 'Gone', 2, '2019-07-10', 1)
			"""
		)
		self.assertFalse(google.google_categories_loaded())
		result = google.ensure_google_categories()
		self.assertEqual((result["added"], result["corrected"], result["withdrawn"]), (2, 1, 1))
		self.assertTrue(result["changed"])
		self.assertTrue(google.google_categories_loaded())
		self.assertEqual(
			frappe.db.get_value(DOCTYPE, "1", "path_fr"), "Animaux et articles pour animaux de compagnie"
		)
		self.assertEqual(frappe.db.get_value(DOCTYPE, "632", "name_fr"), "Quincaillerie")
		self.assertEqual(
			frappe.db.get_value(DOCTYPE, "1167", ["path", "parent_google_category", "level"]),
			("Hardware > Tools", "632", 2),
		)
		# The withdrawn one stays, so a product that has it keeps it, and is marked out of the list.
		self.assertEqual(frappe.db.get_value(DOCTYPE, "99999991", "in_current_list"), 0)
		self.assertEqual(google.ensure_google_categories(), {"changed": False})

	def test_nobody_changes_the_list_by_hand(self):
		google.ensure_google_categories()
		doc = frappe.get_doc(DOCTYPE, "632")
		doc.path_fr = "Autre chose"
		with self.assertRaises(validation_errors()):
			doc.save(ignore_permissions=True)
		with self.assertRaises(validation_errors()):
			frappe.delete_doc(DOCTYPE, "632", ignore_permissions=True)
		manager = make_user("pim.manager.googlelist@example.com", "PIM Manager")
		viewer = make_user("pim.viewer.googlelist@example.com", "PIM Viewer")
		for user in (manager.name, viewer.name):
			self.assertTrue(frappe.has_permission(DOCTYPE, "read", user=user))
			for ptype in ("write", "create", "delete"):
				self.assertFalse(frappe.has_permission(DOCTYPE, ptype, user=user), (user, ptype))
