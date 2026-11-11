# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Give every existing offer its Store SKU, and fix it where a listing was approved.

The Store SKU is the SKU's PIM code, plus the pack unit and quantity for a
pack. Run after ``backfill_sku_codes``. Nothing else on the offer changes and
``modified`` is not touched. Two enabled offers that are the same pack of the
same item end with the same Store SKU; the plan refuses them together and
names both, so nothing is stopped here.
"""


def execute():
	import frappe

	from cetech_pim.services.sku_codes import store_sku_for

	if not frappe.db.table_exists("PIM Sellable Offer") or not frappe.db.has_column(
		"PIM Sellable Offer", "store_sku"
	):
		return
	codes = dict(frappe.db.sql("select name, sku_code from `tabPIM SKU`"))
	approved = set()
	if frappe.db.table_exists("PIM Listing"):
		approved = set(
			frappe.db.sql_list(
				"select distinct sellable_offer from `tabPIM Listing` where approved_on is not null"
			)
		)
	offers = frappe.db.sql(
		"""
		select name, sku, quantity, pack_unit, erp_uom, base_uom, store_sku, store_sku_locked
		from `tabPIM Sellable Offer`
		""",
		as_dict=True,
	)
	for offer in offers:
		values = {}
		store_sku = offer.store_sku or store_sku_for(codes.get(offer.sku), offer)
		if store_sku and store_sku != offer.store_sku:
			values["store_sku"] = store_sku
		if store_sku and offer.name in approved and not int(offer.store_sku_locked or 0):
			values["store_sku_locked"] = 1
		if values:
			frappe.db.set_value("PIM Sellable Offer", offer.name, values, update_modified=False)
