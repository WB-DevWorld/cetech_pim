# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""0.20.2: the Google Category list opens for the PIM roles, from the Setup menu (checker, 4 Dec 2026).

On the live site a PIM Manager got "Not permitted ... for document Page" at /desk/pim-google-category
and the Setup menu had no Google Category entry. The record type was marked "User Cannot Search"
(`read_only`). Frappe then gives a person who may read it `all_read`, not `can_read`
(`frappe/utils/user.py`, `build_permissions`). The desk makes its list addresses from `can_read`
(`router.js`) and keeps a menu entry only for what is in `can_read` (`frappe/desk/utils.py`,
`is_item_allowed`), so the list was refused and the entry dropped. The list stays closed to changes:
no PIM role may create, change or delete a row, and the record refuses a change by hand.
"""

import frappe
from frappe.desk.search import search_link
from frappe.utils.user import UserPermissions

from cetech_pim.services import google_categories as google
from cetech_pim.tests.base import PIMTestCase, validation_errors
from cetech_pim.tests.factories import make_user

DOCTYPE = google.DOCTYPE
ROLES = ("PIM Viewer", "PIM Editor", "PIM Reviewer", "PIM Manager")
GLOVES = "5591"


class TestGoogleCategoryListOpens(PIMTestCase):
	def setUp(self):
		super().setUp()
		google.ensure_google_categories()
		self.users = {
			role: make_user(f"google.list.{role.split()[-1].lower()}@example.com", role).name
			for role in ROLES
		}

	def test_the_record_type_is_searchable_and_still_has_no_new_button(self):
		meta = frappe.get_meta(DOCTYPE)
		self.assertFalse(meta.read_only)
		self.assertTrue(meta.in_create)
		self.assertTrue(meta.get_field("path_fr").in_standard_filter)

	def test_every_pim_role_may_open_the_list_and_nothing_more(self):
		for role, user in self.users.items():
			perms = UserPermissions(user)
			perms.build_permissions()
			self.assertIn(DOCTYPE, perms.can_read, role)
			for kind in ("can_create", "in_create", "can_write", "can_delete", "can_import"):
				self.assertNotIn(DOCTYPE, getattr(perms, kind), (role, kind))

	def test_the_setup_menu_entry_is_kept_for_a_pim_role(self):
		sidebar = frappe.get_file_json(frappe.get_app_path("cetech_pim", "pim", "sidebar", "pim", "pim.json"))
		self.assertIn(DOCTYPE, [row.get("link_to") for row in sidebar.get("items", [])])
		from frappe.desk.utils import is_item_allowed

		manager = self.users["PIM Manager"]
		perms = UserPermissions(manager)
		perms.build_permissions()
		ctx = frappe._dict(can_read=perms.can_read, restricted_doctypes=[DOCTYPE])
		frappe.set_user(manager)
		self.assertTrue(is_item_allowed(DOCTYPE, "DocType", ctx))

	def test_a_pim_role_lists_reads_and_searches_in_english_and_french(self):
		for role, user in self.users.items():
			frappe.set_user(user)
			rows = frappe.get_list(
				DOCTYPE, filters={"path": ["like", "%Safety Gloves%"]}, fields=["name", "path", "path_fr"]
			)
			self.assertIn(GLOVES, [row.name for row in rows], role)
			french = frappe.get_list(
				DOCTYPE, filters={"path_fr": ["like", "%Gants de sécurité%"]}, pluck="name"
			)
			self.assertIn(GLOVES, french, role)
			doc = frappe.get_doc(DOCTYPE, GLOVES)
			doc.check_permission("read")
			self.assertTrue(doc.path_fr.endswith("Gants de sécurité"), role)
			self.assertIn(GLOVES, [row.get("value") for row in search_link(DOCTYPE, "Safety Gloves")], role)
			self.assertIn(GLOVES, [row.get("value") for row in search_link(DOCTYPE, "gants")], role)
			frappe.set_user("Administrator")

	def test_no_pim_role_creates_changes_or_deletes_a_row(self):
		for role, user in self.users.items():
			frappe.set_user(user)
			doc = frappe.get_doc(DOCTYPE, GLOVES)
			doc.path_fr = "Autre chose"
			with self.assertRaises((frappe.PermissionError, *validation_errors()), msg=role):
				doc.save()
			with self.assertRaises((frappe.PermissionError, *validation_errors()), msg=role):
				frappe.delete_doc(DOCTYPE, GLOVES)
			with self.assertRaises((frappe.PermissionError, *validation_errors()), msg=role):
				frappe.get_doc(
					{
						"doctype": DOCTYPE,
						"google_id": 99999992,
						"path": "Made > By hand",
						"name_en": "By hand",
					}
				).insert(set_name="99999992")
			frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value(DOCTYPE, GLOVES, "path_fr")[-17:], "Gants de sécurité")
		self.assertFalse(frappe.db.exists(DOCTYPE, "99999992"))
