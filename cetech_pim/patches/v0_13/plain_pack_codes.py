# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Give every pack a plain code of its own, in place of a code that spelt the pack in letters.

Up to 0.12 the Store SKU of a pack was the item's code with a pack unit and a quantity
after it: ``CT-000007-BX200``. From 0.13 a pack carries a code of its own from the same
counter as the items, ``CT-000031``, and one stock unit carries the item's code whatever
it is called. This patch rewrites the offers made before, oldest first, and copies the new
code onto their listings.

It also rewrites a Store SKU that was fixed by an approval. That is deliberate and safe at
this point: no site had a real approved listing when 0.13 was released, and nothing has
ever been sent to a store. Snapshots and plans made before are out of date under
publication contract 1.3 in any case and are prepared again.

Nothing else on an offer changes and ``modified`` is not touched. Running it again
changes nothing.
"""


def execute():
	import frappe

	from cetech_pim.services.sku_codes import (
		allocate_pack_code,
		ensure_code_counter,
		is_plain_code,
		is_single_unit,
	)

	if not frappe.db.table_exists("PIM Sellable Offer") or not frappe.db.has_column(
		"PIM Sellable Offer", "store_sku"
	):
		return
	ensure_code_counter()
	codes = dict(frappe.db.sql("select name, sku_code from `tabPIM SKU`"))
	offers = frappe.db.sql(
		"""
		select name, sku, quantity, store_sku
		from `tabPIM Sellable Offer`
		order by creation asc, name asc
		""",
		as_dict=True,
	)
	has_listing_column = frappe.db.table_exists("PIM Listing") and frappe.db.has_column(
		"PIM Listing", "store_sku"
	)
	for offer in offers:
		sku_code = codes.get(offer.sku)
		if not sku_code:
			continue
		if is_single_unit(offer):
			wanted = sku_code
		elif is_plain_code(offer.store_sku) and offer.store_sku != sku_code:
			continue
		else:
			wanted = allocate_pack_code(sku_code)
		if wanted == offer.store_sku:
			continue
		frappe.db.set_value("PIM Sellable Offer", offer.name, "store_sku", wanted, update_modified=False)
		if has_listing_column:
			frappe.db.sql(
				"update `tabPIM Listing` set store_sku = %s where sellable_offer = %s",
				(wanted, offer.name),
			)
