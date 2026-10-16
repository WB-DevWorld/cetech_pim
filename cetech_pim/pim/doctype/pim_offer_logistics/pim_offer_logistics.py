# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.services.logistics import validate_offer_logistics


class PIMOfferLogistics(Document):
	def validate(self):
		validate_offer_logistics(self)
