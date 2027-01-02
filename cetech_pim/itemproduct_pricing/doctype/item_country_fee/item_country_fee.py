# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.itemproduct_pricing import fees


class ItemCountryFee(Document):
	def validate(self):
		fees.validate_fee(self)
