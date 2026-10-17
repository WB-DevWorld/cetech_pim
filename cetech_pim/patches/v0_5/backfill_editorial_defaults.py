# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Set editorial defaults on rows created before review fields existed.

This writes only blank state, a missing revision, and a null approval flag.
It does not recalculate catalogue health or listing readiness.
"""

import frappe


def execute():
	for doctype in ("PIM Product Model", "PIM Listing"):
		table = f"`tab{doctype}`"
		frappe.db.sql(
			f"""
			update {table}
			set editorial_state = 'Draft'
			where ifnull(editorial_state, '') = ''
			"""
		)
		frappe.db.sql(
			f"""
			update {table}
			set editorial_revision = 1
			where ifnull(editorial_revision, 0) = 0
			"""
		)
		frappe.db.sql(
			f"""
			update {table}
			set approval_current = 0
			where approval_current is null
			"""
		)
