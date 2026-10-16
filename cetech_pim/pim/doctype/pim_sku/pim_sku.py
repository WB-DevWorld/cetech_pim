# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.services.sku import validate_sku


class PIMSKU(Document):
	def validate(self):
		validate_sku(self)
