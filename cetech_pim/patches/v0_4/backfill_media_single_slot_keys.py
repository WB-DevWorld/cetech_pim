# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Backfill the single-slot media key.

Enabled placements whose role allows only one per product receive
``product|role``. Every other placement stays NULL. A product that already
has two enabled placements for that role fails the patch. Nothing is deleted,
and catalogue health is not rebuilt.
"""


def execute():
	import frappe
	from frappe import _

	if not frappe.db.table_exists("PIM Product Media"):
		return
	if not frappe.db.has_column("PIM Product Media", "single_slot_key"):
		return
	rows = frappe.db.sql(
		"""
		select
			pm.name,
			pm.product_model,
			pm.media_role,
			pm.enabled,
			role.maximum_per_product
		from `tabPIM Product Media` pm
		left join `tabPIM Media Role` role on role.name = pm.media_role
		""",
		as_dict=True,
	)
	claimed = {}
	for row in rows:
		if not int(row.enabled or 0) or int(row.maximum_per_product or 0) != 1:
			continue
		key = f"{row.product_model}|{row.media_role}"
		if key in claimed:
			frappe.throw(
				_("Media single-slot conflict on product {0}, role {1}: placements {2} and {3}.").format(
					row.product_model, row.media_role, claimed[key], row.name
				),
				frappe.ValidationError,
			)
		claimed[key] = row.name
	for row in rows:
		key = None
		if int(row.enabled or 0) and int(row.maximum_per_product or 0) == 1:
			key = f"{row.product_model}|{row.media_role}"
		frappe.db.set_value(
			"PIM Product Media",
			row.name,
			"single_slot_key",
			key,
			update_modified=False,
		)
