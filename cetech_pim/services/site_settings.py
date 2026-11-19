# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Site-wide settings the owner has decided on, put in place by the PIM's install and migrate.

MCP (decision D30, 19 Nov 2026). From Frappe 16.53.0 every site has a route at which an AI tool,
signed in as a user, can read and change records as that user; Frappe's own upgrade switches it
on (System Settings, Enable MCP). The owner decided it is off. It is switched off once, at the
first install or migrate on a Frappe that has the setting, and that is remembered: a System
Manager who switches it on later on purpose is not overruled at the next upgrade.
"""

import frappe

MCP_FIELD = "enable_mcp"
MCP_DONE_KEY = "cetech_pim_mcp_switched_off"


def has_mcp_setting():
	"""Whether this Frappe has the MCP setting (16.53.0 and later)."""
	return frappe.get_meta("System Settings").has_field(MCP_FIELD)


def switch_mcp_off_once():
	"""Switch Frappe's MCP route off the first time the setting exists. Returns True if it did."""
	if not has_mcp_setting():
		return False
	if frappe.db.get_default(MCP_DONE_KEY):
		return False
	frappe.db.set_single_value("System Settings", MCP_FIELD, 0)
	frappe.db.set_default(MCP_DONE_KEY, "1")
	return True
