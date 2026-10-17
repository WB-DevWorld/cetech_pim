# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Default blank outbound mode to Disabled.

Production is not switched to Live. Catalogue health and listing readiness
are not rebuilt.
"""

import frappe


def execute():
	if not frappe.db.table_exists("PIM External Instance"):
		return
	if not frappe.db.has_column("PIM External Instance", "outbound_mode"):
		return
	frappe.db.sql(
		"""
		update `tabPIM External Instance`
		set outbound_mode = 'Disabled'
		where ifnull(outbound_mode, '') = ''
		"""
	)
