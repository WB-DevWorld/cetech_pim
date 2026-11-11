# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Fill the unique key that allows one enabled PIM SKU per ERPNext Item.

Enabled SKUs receive their Item as the key. Disabled SKUs stay NULL. The app
has always refused a second enabled SKU for one Item, so a clean site has no
conflict. If two enabled SKUs do share an Item, the patch stops and names
them; nothing is deleted or disabled for you.
"""


def execute():
	import frappe
	from frappe import _

	if not frappe.db.table_exists("PIM SKU"):
		return
	if not frappe.db.has_column("PIM SKU", "active_item_key"):
		return
	conflicts = frappe.db.sql(
		"""
		select erp_item, group_concat(name order by name separator ', ') as names
		from `tabPIM SKU`
		where ifnull(enabled, 0) = 1 and ifnull(erp_item, '') != ''
		group by erp_item
		having count(*) > 1
		""",
		as_dict=True,
	)
	if conflicts:
		detail = "; ".join(f"{row.erp_item}: {row.names}" for row in conflicts)
		frappe.throw(
			_(
				"More than one enabled PIM SKU links the same ERPNext Item. Disable all but one, then run migrate again. {0}"
			).format(detail),
			frappe.ValidationError,
		)
	frappe.db.sql(
		"""
		update `tabPIM SKU`
		set active_item_key = case
			when ifnull(enabled, 0) = 1 and ifnull(erp_item, '') != '' then erp_item
			else null
		end
		"""
	)
