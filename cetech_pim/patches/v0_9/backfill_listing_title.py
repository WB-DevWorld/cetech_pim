# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Write the new listing title and variant on listings that exist already.

The title is product name, the item's variant label and the offer label. Both
are display fields: this patch does not change a revision, an approval, or
``modified``.
"""


def execute():
	import frappe

	if not frappe.db.has_column("PIM Listing", "listing_title"):
		return
	rows = frappe.db.sql(
		"""
		select
			listing.name,
			product.product_name,
			listing.product_model,
			sku.variant_label,
			offer.display_label
		from `tabPIM Listing` listing
		left join `tabPIM Sellable Offer` offer on offer.name = listing.sellable_offer
		left join `tabPIM SKU` sku on sku.name = listing.sku
		left join `tabPIM Product Model` product on product.name = listing.product_model
		""",
		as_dict=True,
	)
	for row in rows:
		parts = [row.product_name or row.product_model, row.variant_label, row.display_label]
		title = " - ".join(str(part).strip() for part in parts if part and str(part).strip())[:300]
		values = {"listing_title": title or None}
		if frappe.db.has_column("PIM Listing", "variant_label"):
			values["variant_label"] = (row.variant_label or "").strip() or None
		frappe.db.set_value("PIM Listing", row.name, values, update_modified=False)
