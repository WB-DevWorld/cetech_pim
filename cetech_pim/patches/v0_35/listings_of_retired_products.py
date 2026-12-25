# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Work out again the listings of products marked Discontinued or Archived (D64).

Such a product is no longer sold online, so its listings there are Not Ready. Only what the listings
say of themselves is worked out again, as every save of the product does: no approval and no product
is changed. One that cannot be worked out is logged and the rest go on.
"""


def execute():
	import frappe

	from cetech_pim.services.listings import refresh_product_listings
	from cetech_pim.services.where_sold import PRODUCT, RETIRED

	for product in frappe.get_all(PRODUCT, filters={"lifecycle_status": ["in", RETIRED]}, pluck="name"):
		frappe.db.savepoint("retired_product")
		try:
			refresh_product_listings(product)
		except Exception:
			frappe.db.rollback(save_point="retired_product")
			frappe.log_error(title=f"PIM: listings of retired product {product}")
