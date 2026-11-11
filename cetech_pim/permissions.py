# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Apps-screen permission for the PIM workspace, and Item access for catalogue staff.

`frappe.boot.get_app_data` calls `has_app_permission` with no arguments. A false
result keeps the app name available and clears the route, which is the installed
desk behavior. This does not grant DocPerms.

The two Item functions only take access away. They apply to a user who holds a
PIM role and has no role that reads Items, and to nobody else. ERPNext gives
every desk user `select`, `report`, `export`, and `print` on Item without `read`.
That is enough to print an Item, and to work out a cost by filtering or sorting
the Item list on a cost field. Catalogue staff must not see cost or price, so
for them the Item list is empty and nothing but picking is allowed. They pick
an Item through the PIM SKU form's own lookup, which returns code and name.
"""

import frappe

WORKSPACE_NAME = "Product Information Management"
ITEM = "Item"


def has_app_permission() -> bool:
	user = frappe.session.user
	if not user or user == "Guest":
		return False
	if frappe.get_cached_value("User", user, "user_type") != "System User":
		return False
	if not frappe.db.exists("Workspace", WORKSPACE_NAME):
		return False

	from frappe.desk.desktop import get_workspaces

	pages = get_workspaces().get("pages") or []
	return any(page.get("name") == WORKSPACE_NAME for page in pages)


def is_pick_only_pim_user(user=None) -> bool:
	"""True for a user who holds a PIM role and whose roles do not read Items."""
	user = user or frappe.session.user
	if not user or user in ("Administrator", "Guest"):
		return False
	from frappe.permissions import get_role_permissions

	from cetech_pim.install import PIM_ROLES

	if not set(frappe.get_roles(user)).intersection(PIM_ROLES):
		return False
	return not get_role_permissions(ITEM, user=user).get("read")


def item_has_permission(doc, ptype=None, user=None, debug=False):
	"""Frappe `has_permission` hook for Item. It can only deny.

	Catalogue staff keep `select` and lose everything else on an Item document,
	including `print`, which Frappe otherwise accepts in place of `read`.
	Every other user gets True, which leaves ERPNext's own rules in charge.
	"""
	del doc, debug
	if ptype == "select":
		return True
	return not is_pick_only_pim_user(user)


def item_query_conditions(user=None, doctype=None):
	"""Frappe `permission_query_conditions` hook for Item.

	For catalogue staff every permission-checked Item list, count, and search is
	empty, so no filter or sort on a cost field can be answered. Server code that
	reads an Item with `frappe.db` is not affected.
	"""
	del doctype
	if is_pick_only_pim_user(user):
		return "1=0"
	return ""
