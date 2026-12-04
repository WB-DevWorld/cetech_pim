# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""0.20.2: a PIM Manager can pick a family's ERPNext Item Group (checker, 4 Dec 2026, fault 2).

On the live site, a copy of production, the family's box answered "Insufficient Permission for
Item Group". Production has Custom DocPerm rows on Item Group for two of its own roles, and once a
record type has any such row Frappe reads only those rows, so ERPNext's standard rule that gives
every desk user `select` no longer counted. The PIM's set-up now gives its roles `select` on Item
Group, as it does on Item: the box searches, offers only groups with no groups under them, and a
family saves with one. Nothing more: no PIM role may open, list, change or add an item group, and
an Item's cost stays unreadable (D5).
"""

import frappe
from frappe.desk.search import search_link

from cetech_pim import hooks
from cetech_pim.install import PIM_ROLES, ensure_catalogue_read_permissions
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import leaf_item_group, make_family, make_item, make_user

GROUP = "Item Group"
OTHER_ROLE = "IG0202 Buying Clerk"
PERMISSION_TYPES = ("select", "read", "report", "print", "export", "write", "create", "delete", "share")


def _group(name, parent, is_group=0):
	if frappe.db.exists(GROUP, name):
		return name
	return (
		frappe.get_doc(
			{"doctype": GROUP, "item_group_name": name, "parent_item_group": parent, "is_group": is_group}
		)
		.insert(ignore_permissions=True)
		.name
	)


def _pim_rows():
	return frappe.get_all(
		"Custom DocPerm",
		filters={"parent": GROUP, "role": ["in", PIM_ROLES], "permlevel": 0, "if_owner": 0},
		fields=["role", *PERMISSION_TYPES],
	)


class TestItemGroupPick(PIMTestCase):
	def setUp(self):
		super().setUp()
		leaf_item_group()
		root = frappe.db.get_value(GROUP, {"is_group": 1}, "name")
		self.heading = _group("IG0202 Safety", root, is_group=1)
		self.gloves = _group("IG0202 Safety Gloves", self.heading)
		self.users = {
			role: make_user(f"ig0202.{role.split()[-1].lower()}@example.com", role) for role in PIM_ROLES
		}
		self.manager = self.users["PIM Manager"].name
		if not frappe.db.exists("Role", OTHER_ROLE):
			frappe.get_doc({"doctype": "Role", "role_name": OTHER_ROLE, "desk_access": 1}).insert(
				ignore_permissions=True
			)

	def tearDown(self):
		super().tearDown()
		# The rows changed here are rolled back; what Frappe kept of them in its cache goes too.
		frappe.clear_cache(doctype=GROUP)
		frappe.clear_cache(doctype="Item")

	def _production_rows_only(self):
		"""Item Group as on production: Custom DocPerm rows for another role, none for the PIM's."""
		frappe.db.delete("Custom DocPerm", {"parent": GROUP})
		frappe.get_doc(
			{
				"doctype": "Custom DocPerm",
				"parent": GROUP,
				"parenttype": "DocType",
				"parentfield": "permissions",
				"role": OTHER_ROLE,
				"permlevel": 0,
				"read": 1,
				"report": 1,
			}
		).insert(ignore_permissions=True)
		frappe.clear_cache(doctype=GROUP)

	def _search_as(self, user, text="IG0202"):
		frappe.set_user(user)
		try:
			return [row.get("value") for row in search_link(GROUP, text, filters={"is_group": 0})]
		finally:
			frappe.set_user("Administrator")

	def test_with_another_role_s_custom_row_the_manager_was_refused_and_now_picks(self):
		self._production_rows_only()
		with self.assertRaises(frappe.PermissionError):
			self._search_as(self.manager)
		frappe.clear_messages()

		ensure_catalogue_read_permissions()

		self.assertEqual(self._search_as(self.manager), [self.gloves])
		# The production row is kept as it was.
		other = frappe.db.get_value(
			"Custom DocPerm",
			{"parent": GROUP, "role": OTHER_ROLE},
			["read", "report", "select"],
			as_dict=True,
		)
		self.assertEqual((other.read, other.report, other.select), (1, 1, 0))
		# The family saves with the group, as the Manager.
		frappe.set_user(self.manager)
		family = make_family("ig0202_gloves", "IG0202 Gloves", [], erp_item_group=self.gloves)
		frappe.set_user("Administrator")
		self.assertEqual(
			frappe.db.get_value("PIM Product Family", family.name, "erp_item_group"), self.gloves
		)

	def test_a_site_without_custom_rows_keeps_erpnext_s_rules_and_the_pim_roles_pick(self):
		frappe.db.delete("Custom DocPerm", {"parent": GROUP})
		frappe.clear_cache(doctype=GROUP)
		self.assertEqual(self._search_as(self.manager), [self.gloves])

		ensure_catalogue_read_permissions()

		self.assertEqual(self._search_as(self.manager), [self.gloves])
		# ERPNext's own rules were copied first, so no other role loses anything.
		for docperm in frappe.get_all(
			"DocPerm", filters={"parent": GROUP}, fields=["role", "read", "select"]
		):
			copied = frappe.db.get_value(
				"Custom DocPerm", {"parent": GROUP, "role": docperm.role}, ["read", "select"], as_dict=True
			)
			self.assertIsNotNone(copied, docperm.role)
			self.assertEqual((copied.read, copied.select), (docperm.read, docperm.select), docperm.role)

	def test_every_pim_role_picks_an_item_group_and_nothing_more(self):
		self._production_rows_only()
		ensure_catalogue_read_permissions()
		rows = {row.role: row for row in _pim_rows()}
		self.assertEqual(set(rows), set(PIM_ROLES))
		for role, user in self.users.items():
			with self.subTest(role=role):
				row = dict(rows[role])
				row.pop("role")
				self.assertEqual(row.pop("select"), 1)
				self.assertEqual({key for key, value in row.items() if value}, set())
				self.assertTrue(frappe.has_permission(GROUP, "select", user=user.name))
				for ptype in ("read", "write", "create", "delete"):
					self.assertFalse(frappe.has_permission(GROUP, ptype, user=user.name), ptype)
				self.assertIn(self.gloves, self._search_as(user.name))
				# A group with groups under it is not offered.
				self.assertNotIn(self.heading, self._search_as(user.name))
		# Running it again changes nothing.
		ensure_catalogue_read_permissions()
		self.assertEqual(len(_pim_rows()), len(PIM_ROLES))

	def test_the_item_s_cost_stays_unreadable(self):
		self._production_rows_only()
		ensure_catalogue_read_permissions()
		item = make_item("IG0202-ITEM", item_name="IG0202 Glove", valuation_rate=12.5, standard_rate=20)
		for role, user in self.users.items():
			with self.subTest(role=role):
				self.assertFalse(frappe.has_permission("Item", "read", user=user.name))
				self.assertTrue(frappe.has_permission("Item", "select", user=user.name))
				frappe.set_user(user.name)
				try:
					self.assertEqual(frappe.get_list("Item", filters={"name": item.name}, pluck="name"), [])
				finally:
					frappe.set_user("Administrator")
		item_rows = frappe.get_all(
			"Custom DocPerm",
			filters={"parent": "Item", "role": ["in", PIM_ROLES]},
			fields=["read", "report", "print", "export"],
		)
		self.assertEqual(len(item_rows), len(PIM_ROLES))
		self.assertFalse(any(any(row.values()) for row in item_rows))

	def test_it_runs_on_every_migrate(self):
		self.assertIn("cetech_pim.install.after_migrate", hooks.after_migrate)
		from cetech_pim import install

		self.assertIn(GROUP, install.PICK_ONLY_ERP_DOCTYPES)
