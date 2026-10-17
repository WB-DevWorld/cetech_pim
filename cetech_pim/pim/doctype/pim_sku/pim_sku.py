# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.services.health import refresh_product
from cetech_pim.services.sku import validate_sku


class PIMSKU(Document):
	def validate(self):
		validate_sku(self)

	def on_update(self):
		# Do not bump the product timestamp. The caller may still be saving it.
		products = self._affected_products()
		for product in products:
			refresh_product(product, update_modified=False)
		from cetech_pim.services.review import bump_products, sku_relationship_is_material

		if sku_relationship_is_material(self):
			bump_products(products)

	def after_delete(self):
		refresh_product(self.product_model, update_modified=False)
		from cetech_pim.services.review import bump_product_revision

		bump_product_revision(self.product_model)

	def _affected_products(self):
		products = {self.product_model} if self.product_model else set()
		previous = self.get_doc_before_save()
		if previous and previous.product_model:
			products.add(previous.product_model)
		return products
