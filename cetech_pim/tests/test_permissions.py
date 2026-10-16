# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe

from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	make_attribute,
	make_family,
	make_group,
	make_item,
	make_model,
	make_user,
)


class TestPIMPermissions(PIMTestCase):
	def test_permission_behavior(self):
		viewer = make_user("pim.viewer@example.com", "PIM Viewer")
		editor = make_user("pim.editor@example.com", "PIM Editor")
		manager = make_user("pim.manager@example.com", "PIM Manager")
		for user in (viewer, editor, manager):
			roles = set(frappe.get_roles(user.name))
			self.assertNotIn("Stock Manager", roles)
			self.assertNotIn("Stock User", roles)
			self.assertNotIn("Accounts Manager", roles)
			self.assertNotIn("Accounts User", roles)
			self.assertNotIn("HR Manager", roles)
			self.assertNotIn("HR User", roles)

		self.assertTrue(frappe.has_permission("PIM Quality Issue", "read", user=viewer.name))
		self.assertFalse(frappe.has_permission("PIM Quality Rule", "write", user=viewer.name))
		self.assertFalse(frappe.has_permission("PIM Quality Rule", "write", user=editor.name))
		self.assertFalse(frappe.has_permission("PIM Quality Issue", "write", user=editor.name))
		self.assertTrue(frappe.has_permission("PIM Quality Rule", "write", user=manager.name))
		self.assertFalse(frappe.has_permission("PIM Quality Issue", "create", user=manager.name))

		item_perm = frappe.db.get_value(
			"Custom DocPerm",
			{"parent": "Item", "role": "PIM Manager", "permlevel": 0, "if_owner": 0},
			["read", "write", "create", "delete", "submit"],
			as_dict=True,
		)
		self.assertEqual(item_perm.read, 1)
		self.assertEqual(item_perm.write, 0)
		self.assertEqual(item_perm.create, 0)
		self.assertEqual(item_perm.delete, 0)
		self.assertEqual(item_perm.submit, 0)

		group = make_group("perm_group", "Permissions")
		attribute = make_attribute("perm_text", "Perm Text", group.name, "Text")
		family = make_family("perm_family", "Permission Family", [{"attribute": attribute.name}])
		item = make_item("PIM-PERM-001", item_name="Permission Item")
		frappe.clear_cache()

		frappe.set_user(viewer.name)
		from cetech_pim.services.health import rebuild_catalogue_health

		with self.assertRaises(frappe.PermissionError):
			rebuild_catalogue_health()
		self.assertEqual(frappe.get_doc("PIM Attribute Group", group.name).group_name, "Permissions")
		with self.assertRaises(frappe.PermissionError):
			make_group("viewer_group", "Viewer Group")
		with self.assertRaises(frappe.PermissionError):
			make_model(
				"viewer_model",
				"Viewer Model",
				family.name,
				[{"attribute": attribute.name, "value_text": "No"}],
			)

		frappe.set_user(editor.name)
		with self.assertRaises(frappe.PermissionError):
			make_attribute("editor_attr", "Editor Attr", group.name, "Text")
		model = make_model(
			"editor_model",
			"Editor Model",
			family.name,
			[{"attribute": attribute.name, "value_text": "Allowed"}],
		)
		sku = frappe.get_doc(
			{
				"doctype": "PIM SKU",
				"product_model": model.name,
				"erp_item": item.name,
				"enabled": 1,
			}
		).insert()
		self.assertEqual(sku.item_code, item.item_code)

		frappe.set_user(manager.name)
		managed = make_attribute("manager_attr", "Manager Attr", group.name, "Integer")
		self.assertEqual(managed.data_type, "Integer")
