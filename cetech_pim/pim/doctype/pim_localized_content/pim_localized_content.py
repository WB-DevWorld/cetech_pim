# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.services.content import validate_localized_content
from cetech_pim.services.health import refresh_product


class PIMLocalizedContent(Document):
	def validate(self):
		validate_localized_content(self)

	def on_update(self):
		self._refresh_products()

	def on_trash(self):
		self._refresh_products()

	def _refresh_products(self):
		products = {self.product_model} if self.product_model else set()
		previous = self.get_doc_before_save()
		if previous and previous.product_model:
			products.add(previous.product_model)
		for product in products:
			if product:
				refresh_product(product, update_modified=False)
