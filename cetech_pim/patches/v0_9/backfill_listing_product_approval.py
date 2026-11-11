# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Fill the new listing flag that says whether the product's approval is current.

One set-based update. It copies the flag each product already stores. It does
not change a revision, an approval, or ``modified``.
"""


def execute():
	import frappe

	if not frappe.db.has_column("PIM Listing", "product_approval_current"):
		return
	frappe.db.sql(
		"""
		update `tabPIM Listing` listing
		left join `tabPIM Product Model` product on product.name = listing.product_model
		set listing.product_approval_current = ifnull(product.approval_current, 0)
		"""
	)
