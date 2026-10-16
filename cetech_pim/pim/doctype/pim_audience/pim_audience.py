# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.services.external import schedule_audience_listing_refresh, validate_audience


class PIMAudience(Document):
	def validate(self):
		validate_audience(self)

	def on_update(self):
		schedule_audience_listing_refresh(self.name)
