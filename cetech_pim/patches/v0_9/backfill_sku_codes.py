# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Give every existing PIM SKU its permanent code.

Codes are handed out in the order the SKUs were created, so the oldest SKU on
a site receives the lowest number. A SKU that already has a code keeps it.
Nothing else on the SKU changes, and ``modified`` is not touched.
"""


def execute():
	import frappe

	from cetech_pim.services.sku_codes import allocate_sku_code, ensure_code_counter

	if not frappe.db.table_exists("PIM SKU") or not frappe.db.has_column("PIM SKU", "sku_code"):
		return
	ensure_code_counter()
	names = frappe.db.sql_list(
		"""
		select name from `tabPIM SKU`
		where ifnull(sku_code, '') = ''
		order by creation asc, name asc
		"""
	)
	for name in names:
		frappe.db.set_value("PIM SKU", name, "sku_code", allocate_sku_code(), update_modified=False)
