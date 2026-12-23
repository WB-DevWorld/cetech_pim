# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from cetech_pim.services.health import refresh_product
from cetech_pim.services.media import validate_product_media


class PIMProductMedia(Document):
	def validate(self):
		validate_product_media(self)

	def save(self, *args, **kwargs):
		try:
			return super().save(*args, **kwargs)
		except frappe.DuplicateEntryError as exc:
			if "single_slot_key" in str(exc):
				frappe.throw(
					_("This product already has an enabled {0}.").format(self.media_role),
					frappe.ValidationError,
				)
			raise

	def on_update(self):
		products = self._affected_products()
		self._refresh(products)
		from cetech_pim.services.review import bump_products, placement_is_material

		if placement_is_material(self):
			bump_products(products)

	def on_trash(self):
		from cetech_pim.services.shop_media import forget_placement

		forget_placement(self.name)
		products = self._affected_products()
		self._refresh(products)
		from cetech_pim.services.review import bump_products

		bump_products(products)

	def _affected_products(self):
		products = {self.product_model} if self.product_model else set()
		previous = self.get_doc_before_save()
		if previous and previous.product_model:
			products.add(previous.product_model)
		return products

	def _refresh(self, products):
		for product in products:
			if product:
				refresh_product(product, update_modified=False)
