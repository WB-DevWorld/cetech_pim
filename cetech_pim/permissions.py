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


# Roles every desk user holds without being given them.
AUTOMATIC_ROLES = frozenset({"All", "Guest", "Desk User"})
# Roles another app hands to every new login by itself, whoever the person is. They say nothing
# about what the person was given, so they do not count against "only PIM roles". The Learning
# app does this with LMS Student; seen on pim.cetechbpa.com on 13 Nov 2026, where it kept every
# catalogue login from landing on the PIM.
ROLES_GIVEN_TO_EVERYONE = frozenset({"LMS Student"})
APP_NAME = "cetech_pim"


def pim_home_for_catalogue_staff(doc, method=None):
	"""A user whose only roles are PIM roles lands on the PIM after signing in.

	Frappe sends a user to their Default App when they sign in. This fills that
	box with the PIM when it is empty and every role the user was given is a PIM
	role. Someone with a role from another app, and anyone whose Default App is
	already chosen, is left exactly as they are. A role another app gives to every
	login by itself (`ROLES_GIVEN_TO_EVERYONE`) does not count as given. Every
	other app's tile stays on the apps screen: this app hides none of them. What a
	catalogue login can do behind those tiles is for each of those apps to say.
	"""
	if doc.get("default_app") or doc.get("user_type") == "Website User":
		return
	if doc.name in ("Administrator", "Guest"):
		return
	from cetech_pim.install import PIM_ROLES

	given = (
		{row.role for row in doc.get("roles") or [] if row.role} - AUTOMATIC_ROLES - ROLES_GIVEN_TO_EVERYONE
	)
	if given and given.issubset(PIM_ROLES):
		doc.default_app = APP_NAME


def land_on_pim_after_sign_in(login_manager=None):
	"""A login whose starting app is the PIM lands on the PIM from the sign-in page too.

	Frappe's sign-in does not look at a desk user's Default App. It sends them to the site's
	home page (`frappe/auth.py`, `set_user_info`; `frappe/website/utils.py`, `get_home_page`),
	and another app may have set that for the whole site: Helpdesk sets Portal Settings'
	Default Portal Home to `/helpdesk`. Seen on pim.cetechbpa.com on 14 Nov 2026: the catalogue
	logins had the PIM as their Default App and still landed on Helpdesk's ticket page.

	`get_home_page` returns `frappe.local.flags.home_page` first when it is set, so this sets
	it, for this one request, to the PIM's own address. Only for a login whose Default App is
	the PIM, which is what `pim_home_for_catalogue_staff` gives catalogue-only staff. Everyone
	else, and the site's setting, are left as they are. An address named in the sign-in link
	(`redirect-to`) still comes first: the sign-in page reads that before the home page.
	"""
	user = getattr(login_manager, "user", None)
	if not user or user in ("Administrator", "Guest"):
		return
	if frappe.get_cached_value("User", user, "default_app") != APP_NAME:
		return
	from frappe.apps import get_route

	route = get_route(APP_NAME)
	if route and route != "/apps":
		frappe.local.flags.home_page = route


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


# ERPNext routes that answer anyone who may pick an Item. Catalogue staff may pick an Item, so
# without this they could ask for an item's cost or its stock by calling these routes directly.
# Found on 18 Nov 2026 by calling ERPNext's routes as a PIM Editor (ERPNext 16.51.1; the same in
# 16.60.0): get_incoming_rate and the stock entry's get_warehouse_details return the item's cost,
# get_bin_details its stock. Each is replaced, through `override_whitelisted_methods` in hooks.py,
# by a guard below. The guard refuses catalogue staff and hands everyone else to ERPNext's own
# route unchanged. Only calls from outside reach a guard; ERPNext's own code calls its functions
# directly, and the forms that would call these (sales, buying, stock) are closed to catalogue staff.
CLOSED_STOCK_ROUTES = (
	"erpnext.stock.utils.get_incoming_rate",
	"erpnext.stock.doctype.stock_entry.stock_entry.get_warehouse_details",
	"erpnext.stock.get_item_details.get_bin_details",
)


def _route_closed_to_catalogue_staff(route, kwargs):
	if is_pick_only_pim_user():
		frappe.throw(
			frappe._(
				"An item's cost and stock are not shown to catalogue staff. "
				"If you need them, ask someone who works with stock or accounts."
			),
			frappe.PermissionError,
		)
	return frappe.call(frappe.get_attr(route), **kwargs)


@frappe.whitelist()
def get_incoming_rate(**kwargs):
	return _route_closed_to_catalogue_staff(CLOSED_STOCK_ROUTES[0], kwargs)


@frappe.whitelist()
def get_warehouse_details(**kwargs):
	return _route_closed_to_catalogue_staff(CLOSED_STOCK_ROUTES[1], kwargs)


@frappe.whitelist()
def get_bin_details(**kwargs):
	return _route_closed_to_catalogue_staff(CLOSED_STOCK_ROUTES[2], kwargs)
