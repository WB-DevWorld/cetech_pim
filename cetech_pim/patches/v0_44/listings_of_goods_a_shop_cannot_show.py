# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Work out again the listings of goods that are not new or have a lowest age to buy (D82).

They are kept off every online place that has not said it can show them, and no place has yet. Only
what the listings say of themselves is worked out again, as every save of the product does: no
approval and no product is changed. One that cannot be worked out is logged and the rest go on.
"""


def execute():
	import frappe

	from cetech_pim.services.listings import refresh_product_listings
	from cetech_pim.services.where_sold import CONDITION, DETAIL_VALUE, LOWEST_AGE, PRODUCT, SKU

	marked = {"attribute": ["in", [CONDITION, LOWEST_AGE]]}
	products = set(frappe.get_all(DETAIL_VALUE, filters={**marked, "parenttype": PRODUCT}, pluck="parent"))
	versions = frappe.get_all(DETAIL_VALUE, filters={**marked, "parenttype": SKU}, pluck="parent")
	if versions:
		products.update(frappe.get_all(SKU, filters={"name": ["in", versions]}, pluck="product_model"))
	for product in sorted(products):
		frappe.db.savepoint("goods_not_shown")
		try:
			refresh_product_listings(product)
		except Exception:
			frappe.db.rollback(save_point="goods_not_shown")
			frappe.log_error(title=f"PIM: listings of product {product}")
