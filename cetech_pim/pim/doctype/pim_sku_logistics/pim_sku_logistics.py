# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.services.logistics import validate_sku_logistics


class PIMSKULogistics(Document):
	def validate(self):
		validate_sku_logistics(self)
