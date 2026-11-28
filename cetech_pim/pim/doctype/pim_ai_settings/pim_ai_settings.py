# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.services.ai.settings import spent_this_month, validate_settings


class PIMAISettings(Document):
	@property
	def spent_this_month(self):
		return round(spent_this_month(), 4)

	def validate(self):
		validate_settings(self)
