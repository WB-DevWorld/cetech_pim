# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.services.products import validate_product_model


class PIMProductModel(Document):
	def validate(self):
		validate_product_model(self)
