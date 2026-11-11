# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Catalogue staff may pick an ERPNext Item and may not read it (decision D5).

Each check runs as a user who holds exactly one PIM role. Cost and price must
be refused through every door a desk user has: the permission check, lists,
counts, filters and sorting on a cost field, the document, the print view,
and the link search. The PIM's own lookup must still find the Item.
"""

import frappe
from frappe.desk.search import search_link

from cetech_pim.install import PIM_ROLES, ensure_catalogue_read_permissions
from cetech_pim.permissions import is_pick_only_pim_user, item_has_permission, item_query_conditions
from cetech_pim.services.sku import item_link_query, read_item_snapshot
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	make_attribute,
	make_family,
	make_group,
	make_item,
	make_model,
	make_user,
)

COST_FIELDS = ("valuation_rate", "standard_rate", "last_purchase_rate")


class TestItemAccess(PIMTestCase):
	def setUp(self):
		super().setUp()
		self.item = make_item(
			"PIM-PICK-001", item_name="Pick Only Drill", valuation_rate=123.45, standard_rate=200
		)
		self.users = {
			role: make_user(f"pick.{role.split()[-1].lower()}@example.com", role) for role in PIM_ROLES
		}
		frappe.clear_cache()

	def _as(self, user):
		frappe.set_user(user.name)
		self.addCleanup(frappe.set_user, "Administrator")

	def test_every_pim_role_can_pick_an_item_and_cannot_read_it(self):
		for role, user in self.users.items():
			with self.subTest(role=role):
				self.assertTrue(frappe.has_permission("Item", "select", user=user.name))
				for ptype in ("read", "write", "create", "delete"):
					self.assertFalse(frappe.has_permission("Item", ptype, user=user.name), ptype)
				self.assertTrue(frappe.only_has_select_perm("Item", user=user.name))
				self.assertTrue(is_pick_only_pim_user(user.name))
				# The PIM rule itself grants select and nothing else.
				row = frappe.db.get_value(
					"Custom DocPerm",
					{"parent": "Item", "role": role, "permlevel": 0, "if_owner": 0},
					[
						"select",
						"read",
						"report",
						"print",
						"export",
						"write",
						"create",
						"delete",
						"share",
						"email",
					],
					as_dict=True,
				)
				self.assertEqual(row.pop("select"), 1)
				self.assertEqual({key for key, value in row.items() if value}, set())

	def test_item_lists_are_empty_so_cost_cannot_be_read_or_worked_out(self):
		for role, user in self.users.items():
			frappe.set_user(user.name)
			try:
				with self.subTest(role=role, door="plain list"):
					self.assertEqual(frappe.get_list("Item", fields=["name"], limit=500), [])
				for field in COST_FIELDS:
					with self.subTest(role=role, door="list with field", field=field):
						self.assertFalse(self._listed(field))
				with self.subTest(role=role, door="filter on cost"):
					self.assertEqual(
						self._names(filters=[["valuation_rate", ">", 123], ["valuation_rate", "<", 124]]), []
					)
				with self.subTest(role=role, door="sort on cost"):
					self.assertEqual(self._names(order_by="valuation_rate desc"), [])
				with self.subTest(role=role, door="count on cost"):
					self.assertEqual(self._count([["valuation_rate", ">", 123]]), 0)
			finally:
				frappe.set_user("Administrator")

	def test_the_item_document_and_its_print_view_are_refused(self):
		from frappe.client import get as client_get
		from frappe.desk.form.load import getdoc
		from frappe.www.printview import validate_print_permission

		document = frappe.get_doc("Item", self.item.name)
		for role, user in self.users.items():
			frappe.set_user(user.name)
			try:
				with self.subTest(role=role, door="frappe.client.get"):
					with self.assertRaises(frappe.PermissionError):
						client_get("Item", self.item.name)
				with self.subTest(role=role, door="form load"):
					with self.assertRaises(frappe.PermissionError):
						getdoc("Item", self.item.name)
				with self.subTest(role=role, door="read check"):
					with self.assertRaises(frappe.PermissionError):
						document.check_permission("read")
				for ptype in ("print", "email", "report", "export", "share"):
					with self.subTest(role=role, door=ptype):
						self.assertFalse(frappe.has_permission("Item", ptype, doc=document))
				with self.subTest(role=role, door="print view"):
					with self.assertRaises(frappe.PermissionError):
						validate_print_permission(document)
				with self.subTest(role=role, door="select stays"):
					self.assertTrue(frappe.has_permission("Item", "select", doc=document))
			finally:
				frappe.set_user("Administrator")

	def test_the_standard_link_search_finds_nothing_and_the_pim_lookup_finds_code_and_name(self):
		for role, user in self.users.items():
			frappe.set_user(user.name)
			try:
				with self.subTest(role=role, door="standard search"):
					self.assertEqual([row["value"] for row in search_link("Item", "Pick Only")], [])
				with self.subTest(role=role, door="PIM lookup"):
					rows = item_link_query("Item", "Pick Only", "name", 0, 20, {})
					self.assertEqual([tuple(row) for row in rows], [("PIM-PICK-001", "Pick Only Drill")])
					by_code = item_link_query("Item", "PIM-PICK-001", "name", 0, 20, {})
					self.assertEqual(by_code[0][0], "PIM-PICK-001")
				with self.subTest(role=role, door="snapshot"):
					snapshot = read_item_snapshot(self.item.name)
					self.assertEqual(set(snapshot), {"item_code", "item_name", "stock_uom"})
					self.assertEqual(snapshot["item_name"], "Pick Only Drill")
			finally:
				frappe.set_user("Administrator")

	def test_the_pim_lookup_is_not_open_to_a_user_without_catalogue_access(self):
		outsider = make_user("pick.outsider@example.com", self._plain_desk_role())
		frappe.clear_cache()
		self._as(outsider)
		self.assertEqual(list(item_link_query("Item", "Pick Only", "name", 0, 20, {})), [])
		with self.assertRaises(frappe.PermissionError):
			read_item_snapshot(self.item.name)

	def test_an_editor_can_still_link_a_sku_and_see_its_item_snapshot(self):
		group = make_group("pick_group", "Pick")
		note = make_attribute("pick_note", "Note", group.name, "Text")
		family = make_family("pick_family", "Pick Family", [{"attribute": note.name}])
		self._as(self.users["PIM Editor"])
		model = make_model(
			"pick_model", "Pick Model", family.name, [{"attribute": note.name, "value_text": "x"}]
		)
		sku = frappe.get_doc(
			{"doctype": "PIM SKU", "product_model": model.name, "erp_item": self.item.name, "enabled": 1}
		).insert()
		self.assertEqual(sku.item_code, self.item.item_code)
		self.assertEqual(sku.item_name, "Pick Only Drill")
		self.assertEqual(sku.stock_uom, self.item.stock_uom)

	def test_a_site_that_granted_read_before_loses_it_on_the_next_setup(self):
		from frappe.permissions import update_permission_property

		for ptype in ("read", "report", "print"):
			update_permission_property("Item", "PIM Editor", 0, ptype, 1, validate=False)
		frappe.clear_cache()
		editor = self.users["PIM Editor"]
		self.assertTrue(frappe.has_permission("Item", "read", user=editor.name))
		self.assertFalse(is_pick_only_pim_user(editor.name))
		ensure_catalogue_read_permissions()
		self.assertFalse(frappe.has_permission("Item", "read", user=editor.name))
		self.assertTrue(frappe.has_permission("Item", "select", user=editor.name))
		self.assertTrue(is_pick_only_pim_user(editor.name))
		# Brand and UOM stay readable: they hold no cost.
		self.assertTrue(frappe.has_permission("Brand", "read", user=editor.name))
		self.assertTrue(frappe.has_permission("UOM", "read", user=editor.name))

	def test_nobody_else_loses_anything(self):
		"""The two Item hooks act on catalogue staff only."""
		stock = make_user("pick.stock@example.com", "Stock Manager")
		keeper = make_user("pick.itemmanager@example.com", "Item Manager")
		both = make_user("pick.both@example.com", "PIM Editor")
		both.append("roles", {"role": "Stock User"})
		both.save(ignore_permissions=True)
		plain = make_user("pick.plain@example.com", self._plain_desk_role())
		frappe.clear_cache()
		document = frappe.get_doc("Item", self.item.name)

		self.assertTrue(frappe.has_permission("Item", "read", user=stock.name))
		self.assertTrue(frappe.has_permission("Item", "write", user=keeper.name))
		self.assertTrue(frappe.has_permission("Item", "create", user=keeper.name))
		for user in (stock, keeper, both, plain):
			with self.subTest(user=user.name):
				self.assertFalse(is_pick_only_pim_user(user.name))
				self.assertEqual(item_query_conditions(user.name), "")
				self.assertTrue(item_has_permission(document, "print", user.name))
		self.assertFalse(is_pick_only_pim_user("Administrator"))
		self.assertEqual(item_query_conditions("Administrator"), "")

		# A catalogue editor who also holds a stock role reads Items as that stock role allows.
		frappe.set_user(both.name)
		try:
			self.assertIn(
				self.item.name, [row.name for row in frappe.get_list("Item", fields=["name"], limit=500)]
			)
			self.assertTrue(frappe.has_permission("Item", "read", doc=document))
			self.assertTrue(frappe.has_permission("Item", "print", doc=document))
		finally:
			frappe.set_user("Administrator")
		# ERPNext's own rule for every desk user is left as it is: such a user still lists Item names.
		frappe.set_user(plain.name)
		try:
			self.assertIn(
				self.item.name, [row.name for row in frappe.get_list("Item", fields=["name"], limit=500)]
			)
		finally:
			frappe.set_user("Administrator")

	def _plain_desk_role(self):
		"""A desk role that carries no permission of its own, standing for any other desk user."""
		name = "PIM Test Plain Desk"
		if not frappe.db.exists("Role", name):
			frappe.get_doc({"doctype": "Role", "role_name": name, "desk_access": 1}).insert(
				ignore_permissions=True
			)
		return name

	def _names(self, **kwargs):
		try:
			return [row.name for row in frappe.get_list("Item", fields=["name"], limit=500, **kwargs)]
		except (frappe.PermissionError, frappe.DataError, frappe.ValidationError):
			return []

	def _count(self, filters):
		from frappe.client import get_count

		try:
			return get_count("Item", filters=filters)
		except (frappe.PermissionError, frappe.DataError, frappe.ValidationError):
			return 0

	def _listed(self, field):
		"""True when a list call hands back a value for the field."""
		try:
			rows = frappe.get_list("Item", filters={"name": self.item.name}, fields=["name", field])
		except (frappe.PermissionError, frappe.DataError, frappe.ValidationError):
			return False
		return any(row.get(field) is not None for row in rows)
