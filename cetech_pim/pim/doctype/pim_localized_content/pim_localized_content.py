# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from cetech_pim.services.content import validate_localized_content
from cetech_pim.services.health import refresh_product


class PIMLocalizedContent(Document):
	def validate(self):
		validate_localized_content(self)

	def save(self, *args, **kwargs):
		try:
			return super().save(*args, **kwargs)
		except frappe.DuplicateEntryError as exc:
			if "slug_key" in str(exc):
				frappe.throw(
					_("Slug {0} is already used for locale {1}.").format(self.slug, self.locale),
					frappe.ValidationError,
				)
			raise

	def on_update(self):
		products = self._affected_products()
		self._refresh_products(products)
		from cetech_pim.services.review import bump_products, content_is_material

		if content_is_material(self):
			bump_products(products)

	def on_trash(self):
		products = self._affected_products()
		self._refresh_products(products)
		from cetech_pim.services.review import bump_products

		bump_products(products)

	def _affected_products(self):
		products = {self.product_model} if self.product_model else set()
		previous = self.get_doc_before_save()
		if previous and previous.product_model:
			products.add(previous.product_model)
		return products

	def _refresh_products(self, products):
		for product in products:
			if product:
				refresh_product(product, update_modified=False)
