# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from cetech_pim.services.content import refuse_text_change_during_review, validate_localized_content
from cetech_pim.services.health import refresh_product


class PIMLocalizedContent(Document):
	def validate(self):
		validate_localized_content(self)
		refuse_text_change_during_review(self)

	def save(self, *args, **kwargs):
		try:
			return super().save(*args, **kwargs)
		except frappe.DuplicateEntryError as exc:
			if "slug_key" in str(exc):
				frappe.throw(
					_(
						"The web path {0} is already used in the language {1}. Give this text another web path."
					).format(self.slug, self.locale),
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
		refuse_text_change_during_review(self, deleting=True)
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
