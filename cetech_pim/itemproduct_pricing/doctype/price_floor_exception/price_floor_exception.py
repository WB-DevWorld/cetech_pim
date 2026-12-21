# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.itemproduct_pricing import engine


class PriceFloorException(Document):
	def validate(self):
		engine.validate_exception(self)

	def before_submit(self):
		engine.approve_exception(self)
