# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe
from frappe.model.document import Document

from cetech_pim.services import company_packs
from cetech_pim.services.health import refresh_product
from cetech_pim.services.lasting_ids import keep_lasting_id
from cetech_pim.services.offers import assign_offer_code, validate_offer


class PIMSellableOffer(Document):
	def before_naming(self):
		assign_offer_code(self)

	def validate(self):
		keep_lasting_id(self)
		validate_offer(self)

	def on_update(self):
		self._refresh_linked_products()
		from cetech_pim.services.review import bump_listings_for_offer, offer_presentation_is_material

		if offer_presentation_is_material(self):
			bump_listings_for_offer(self.name)
		# Does nothing unless PIM Settings has the PIM write the units of its Items (D77).
		from cetech_pim.services.items import write_unit

		write_unit(self)
		# Each company that sells the item has a code of its own for this pack (D73).
		company_packs.of_a_pack(self)

	def on_trash(self):
		company_packs.gone_with(self.name)
		from cetech_pim.services.name_translations import delete_translations_of

		# Its names in other languages go with it.
		delete_translations_of(self.doctype, self.name)

	def after_delete(self):
		from cetech_pim.services.review import bump_listings_for_offer

		bump_listings_for_offer(self.name)
		self._refresh_linked_products()

	def _refresh_linked_products(self):
		# Health only. Do not bump the product timestamp, and do not save the Item.
		products = set()
		current = _product_for_sku(self.sku)
		if current:
			products.add(current)
		previous = self.get_doc_before_save()
		if previous and previous.sku and previous.sku != self.sku:
			prior = _product_for_sku(previous.sku)
			if prior:
				products.add(prior)
		for product in products:
			refresh_product(product, update_modified=False)


def _product_for_sku(sku):
	if not sku:
		return None
	return frappe.db.get_value("PIM SKU", sku, "product_model")
