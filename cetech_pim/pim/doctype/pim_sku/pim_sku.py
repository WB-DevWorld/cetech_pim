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
		refresh_product(self.product_model, update_modified=False)
		previous = self.get_doc_before_save()
		if previous and previous.product_model and previous.product_model != self.product_model:
			refresh_product(previous.product_model, update_modified=False)

	def after_delete(self):
		refresh_product(self.product_model, update_modified=False)
