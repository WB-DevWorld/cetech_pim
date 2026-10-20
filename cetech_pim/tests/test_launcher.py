# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from pathlib import Path

import frappe

from cetech_pim import permissions
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import make_user

LOGO_URL = "/assets/cetech_pim/images/cetech-pim-logo.svg"
WORKSPACE_ROUTE = "/desk/product-information-management"
PIM_ROLES = ("PIM Viewer", "PIM Editor", "PIM Reviewer", "PIM Manager", "System Manager")


def _as_user(user):
	frappe.set_user(user)
	cache = getattr(frappe.local, "request_cache", None)
	if cache is not None:
		cache.clear()


def _pim_rows():
	return [row for row in frappe.boot.get_app_data() if row.get("app_name") == "cetech_pim"]


class TestPIMLauncher(PIMTestCase):
	def test_one_entry_targets_the_existing_workspace(self):
		self.assertEqual(frappe.get_hooks("app_home", app_name="cetech_pim"), [WORKSPACE_ROUTE])
		logo = Path(frappe.get_app_path("cetech_pim", "public", "images", "cetech-pim-logo.svg"))
		self.assertTrue(logo.is_file())
		self.assertNotIn(b"<script", logo.read_bytes().lower())
		workspace = frappe.get_doc("Workspace", permissions.WORKSPACE_NAME)
		self.assertEqual(workspace.module, "PIM")
		self.assertEqual(workspace.title, "Product Information Management")
		self.assertTrue(set(PIM_ROLES) <= {row.role for row in workspace.roles})

		_as_user("Administrator")
		visible = [row for row in _pim_rows() if row.get("on_apps_screen")]
		self.assertEqual(len(visible), 1)
		self.assertEqual(visible[0]["app_title"], "CETECH PIM")
		self.assertEqual(visible[0]["app_route"], WORKSPACE_ROUTE)
		self.assertEqual(visible[0]["app_logo_url"], LOGO_URL)
		self.assertEqual(visible[0]["desk_route"], "")

	def test_permitted_pim_roles_and_system_manager(self):
		users = [
			make_user(f"launcher.{role.lower().replace(' ', '.')}@example.com", role) for role in PIM_ROLES
		]
		for user in users:
			_as_user(user.name)
			visible = [row for row in _pim_rows() if row.get("on_apps_screen")]
			self.assertEqual(len(visible), 1, user.name)
			self.assertEqual(visible[0]["app_route"], WORKSPACE_ROUTE)
			self.assertEqual(visible[0]["app_logo_url"], LOGO_URL)
			self.assertTrue(permissions.has_app_permission())

	def test_denied_users_keep_no_route(self):
		website = frappe.get_doc(
			{
				"doctype": "User",
				"email": "launcher.website@example.com",
				"first_name": "Website",
				"send_welcome_email": 0,
				"user_type": "Website User",
			}
		).insert(ignore_permissions=True)
		hr_user = make_user("launcher.hr@example.com", "HR User")
		for user in ("Guest", website.name, hr_user.name):
			_as_user(user)
			self.assertFalse(permissions.has_app_permission(), user)
			rows = _pim_rows()
			self.assertEqual([row for row in rows if row.get("on_apps_screen")], [], user)
			for row in rows:
				self.assertEqual(row.get("app_route"), "")
				self.assertEqual(row.get("desk_route"), "")

	def test_blocked_pim_module_hides_the_entry(self):
		viewer = make_user("launcher.blocked@example.com", "PIM Viewer")
		viewer.append("block_modules", {"module": "PIM"})
		viewer.save(ignore_permissions=True)
		_as_user(viewer.name)
		self.assertFalse(permissions.has_app_permission())
		self.assertEqual([row for row in _pim_rows() if row.get("on_apps_screen")], [])

	def test_missing_workspace_denies_the_entry(self):
		frappe.delete_doc("Workspace", permissions.WORKSPACE_NAME, force=1, ignore_permissions=True)
		_as_user("Administrator")
		self.assertFalse(frappe.db.exists("Workspace", permissions.WORKSPACE_NAME))
		self.assertFalse(permissions.has_app_permission())

	def test_viewer_gains_no_operational_or_employee_access(self):
		viewer = make_user("launcher.viewer.boundary@example.com", "PIM Viewer")
		for doctype, ptype in (
			("Item", "write"),
			("Item Price", "write"),
			("Stock Entry", "create"),
			("Journal Entry", "create"),
			("Employee", "read"),
		):
			self.assertFalse(frappe.has_permission(doctype, ptype, user=viewer.name), f"{doctype} {ptype}")
