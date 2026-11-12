# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Copy each offer's Store SKU onto its listings.

A display field: this patch does not change a revision, an approval, or ``modified``.
"""


def execute():
	import frappe

	if not frappe.db.has_column("PIM Listing", "store_sku"):
		return
	frappe.db.sql(
		"""
		update `tabPIM Listing` listing
		join `tabPIM Sellable Offer` offer on offer.name = listing.sellable_offer
		set listing.store_sku = offer.store_sku
		where ifnull(listing.store_sku, '') != ifnull(offer.store_sku, '')
		"""
	)
