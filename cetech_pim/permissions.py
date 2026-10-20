# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Apps-screen permission for the existing PIM workspace.

`frappe.boot.get_app_data` calls this with no arguments. A false result keeps
the app name available and clears the route, which is the installed desk
behavior. This does not grant DocPerms.
"""

import frappe

WORKSPACE_NAME = "Product Information Management"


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
