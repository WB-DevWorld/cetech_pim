# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.services.company_packs import refuse_deleting, validate_company_pack_sku


class PIMCompanyPackSKU(Document):
	def validate(self):
		validate_company_pack_sku(self)

	def on_trash(self):
		refuse_deleting(self)
