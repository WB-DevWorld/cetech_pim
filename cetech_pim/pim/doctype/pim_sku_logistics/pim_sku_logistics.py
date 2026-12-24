# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.services.logistics import validate_sku_logistics
from cetech_pim.services.size_drawings import sizes_changed


class PIMSKULogistics(Document):
	def validate(self):
		validate_sku_logistics(self)

	def on_update(self):
		sizes_changed(self)

	def on_trash(self):
		sizes_changed(self, deleted=True)
