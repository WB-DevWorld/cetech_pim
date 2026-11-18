# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.services.external import (
	schedule_system_listing_refresh,
	validate_external_system,
)


class PIMExternalSystem(Document):
	def validate(self):
		validate_external_system(self)

	def on_update(self):
		schedule_system_listing_refresh(self.name)
