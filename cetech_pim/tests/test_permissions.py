# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe

from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	ensure_language,
	make_application,
	make_attribute,
	make_category,
	make_family,
	make_group,
	make_item,
	make_localized_content,
	make_model,
	make_offer,
	make_sku,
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
		self.assertTrue(frappe.has_permission("PIM Category", "read", user=viewer.name))
		self.assertFalse(frappe.has_permission("PIM Category", "create", user=viewer.name))
		self.assertFalse(frappe.has_permission("PIM Category", "create", user=editor.name))
		self.assertTrue(frappe.has_permission("PIM Category", "create", user=manager.name))
		self.assertTrue(frappe.has_permission("PIM Localized Content", "create", user=editor.name))
		self.assertFalse(frappe.has_permission("PIM Localized Content", "create", user=viewer.name))
		self.assertFalse(frappe.has_permission("Item Group", "write", user=manager.name))
		file_perm = frappe.db.get_value(
			"Custom DocPerm",
			{"parent": "File", "role": "PIM Editor", "permlevel": 0, "if_owner": 0},
			["read", "write", "create", "delete"],
			as_dict=True,
		)
		self.assertEqual(file_perm.read, 1)
		self.assertEqual(file_perm.write, 0)
		self.assertEqual(file_perm.create, 0)
		self.assertEqual(file_perm.delete, 0)
		self.assertTrue(frappe.has_permission("PIM Media Asset", "read", user=viewer.name))
		self.assertFalse(frappe.has_permission("PIM Media Asset", "create", user=viewer.name))
		self.assertTrue(frappe.has_permission("PIM Media Asset", "create", user=editor.name))
		self.assertFalse(frappe.has_permission("PIM Media Role", "create", user=editor.name))
		self.assertTrue(frappe.has_permission("PIM Media Role", "create", user=manager.name))
		self.assertTrue(frappe.has_permission("PIM SKU Logistics", "create", user=editor.name))
		self.assertTrue(frappe.has_permission("PIM Offer Logistics", "read", user=viewer.name))
		self.assertFalse(frappe.has_permission("PIM Offer Logistics", "create", user=viewer.name))
		self.assertFalse(frappe.has_permission("PIM Quality Issue", "create", user=manager.name))
		self.assertTrue(frappe.has_permission("PIM External System", "read", user=viewer.name))
		self.assertFalse(frappe.has_permission("PIM External Instance", "write", user=editor.name))
		self.assertFalse(frappe.has_permission("PIM Sales Surface", "create", user=editor.name))
		self.assertTrue(frappe.has_permission("PIM External Instance", "write", user=manager.name))
		self.assertTrue(frappe.has_permission("PIM Listing", "create", user=editor.name))
		self.assertFalse(frappe.has_permission("PIM Listing", "create", user=viewer.name))
		self.assertFalse(frappe.has_permission("PIM External Entity Mapping", "write", user=editor.name))
		self.assertTrue(frappe.has_permission("PIM External Entity Mapping", "write", user=manager.name))
		self.assertTrue(frappe.has_permission("PIM Audience", "write", user=manager.name))

		item_perm = frappe.db.get_value(
			"Custom DocPerm",
			{"parent": "Item", "role": "PIM Manager", "permlevel": 0, "if_owner": 0},
			["select", "read", "report", "print", "export", "write", "create", "delete", "submit"],
			as_dict=True,
		)
		self.assertEqual(item_perm.select, 1)
		self.assertEqual(item_perm.read, 0)
		self.assertEqual(item_perm.report, 0)
		self.assertEqual(item_perm.print, 0)
		self.assertEqual(item_perm.export, 0)
		self.assertEqual(item_perm.write, 0)
		self.assertEqual(item_perm.create, 0)
		self.assertEqual(item_perm.delete, 0)
		self.assertEqual(item_perm.submit, 0)

		group = make_group("perm_group", "Permissions")
		attribute = make_attribute("perm_text", "Perm Text", group.name, "Text")
		family = make_family("perm_family", "Permission Family", [{"attribute": attribute.name}])
		item = make_item("PIM-PERM-001", item_name="Permission Item")
		offer_item = make_item("PIM-PERM-OFFER", item_name="Permission Offer Item")
		admin_model = make_model(
			"perm_admin_model",
			"Permission Admin Model",
			family.name,
			[{"attribute": attribute.name, "value_text": "Admin"}],
		)
		admin_sku = make_sku(admin_model.name, offer_item.name)
		offer = make_offer("PERM-EACH", admin_sku.name, "Each", quantity=1)
		category = make_category("perm_category", "Permission Category")
		application = make_application("perm_use", "Permission Use")
		ensure_language("fr", "French")
		content = make_localized_content(
			admin_model.name,
			title="Permission Title",
			short_description="Short",
			long_description="Long",
		)
		frappe.clear_cache()

		frappe.set_user(viewer.name)
		from cetech_pim.services.health import rebuild_catalogue_health

		with self.assertRaises(frappe.PermissionError):
			rebuild_catalogue_health()
		self.assertEqual(frappe.get_doc("PIM Attribute Group", group.name).group_name, "Permissions")
		self.assertEqual(frappe.get_doc("PIM Sellable Offer", offer.name).display_label, "Each")
		self.assertEqual(frappe.get_doc("PIM Category", category.name).category_name, "Permission Category")
		self.assertEqual(
			frappe.get_doc("PIM Application", application.name).application_name, "Permission Use"
		)
		self.assertEqual(frappe.get_doc("PIM Localized Content", content.name).title, "Permission Title")
		with self.assertRaises(frappe.PermissionError):
			make_category("viewer_category", "Viewer Category")
		with self.assertRaises(frappe.PermissionError):
			make_localized_content(admin_model.name, locale="fr", title="French")
		with self.assertRaises(frappe.PermissionError):
			make_offer("VIEWER-OFFER", admin_sku.name, "Viewer", quantity=1)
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
		editor_offer = make_offer("EDITOR-EACH", sku.name, "Editor Each", quantity=1)
		self.assertEqual(editor_offer.base_uom, item.stock_uom)
		self.assertFalse(frappe.has_permission("Item", "write", user=editor.name))
		self.assertFalse(frappe.has_permission("Item Group", "write", user=editor.name))
		with self.assertRaises(frappe.PermissionError):
			make_category("editor_category", "Editor Category")
		editor_content = make_localized_content(
			model.name,
			title="Editor Title",
			short_description="Editor short",
			long_description="Editor long",
			slug="editor-model",
		)
		self.assertEqual(editor_content.locale, "en-GH")

		frappe.set_user(manager.name)
		managed = make_attribute("manager_attr", "Manager Attr", group.name, "Integer")
		self.assertEqual(managed.data_type, "Integer")
