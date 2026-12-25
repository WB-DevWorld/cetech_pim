# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""A short menu for people who only enter products (D65).

An Editor's menu showed the set-up and the full records beside the daily work. Frappe's menu has no
roles of its own: a row is shown to whoever may open it. So the groups an Editor does not need each
day are left out of the menu sent to the browser. No right is taken away: the pages open as before,
from the search box, from a link or from Open the full form.
"""

import frappe
from frappe import _

MENU = "PIM"
NOT_DAILY = ("Full Records", "Setup", "Channels")
MORE_THAN_EDITING = frozenset({"PIM Reviewer", "PIM Manager", "System Manager"})


def only_edits(user=None):
	roles = set(frappe.get_roles(user))
	return "PIM Editor" in roles and not roles & MORE_THAN_EDITING


def short_menu(bootinfo):
	"""Hook `extend_bootinfo`: each time the desk opens, for the person who opens it."""
	menu = (bootinfo.get("module_sidebars") or {}).get(MENU)
	if not menu or not only_edits():
		return
	left_out = {_(label) for label in NOT_DAILY}
	kept, skipping = [], False
	for item in menu["items"]:
		if item.get("type") == "Section Break":
			skipping = item.get("label") in left_out
		if not skipping:
			kept.append(item)
	menu["items"] = kept
