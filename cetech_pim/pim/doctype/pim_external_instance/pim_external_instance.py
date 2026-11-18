# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.services.external import (
	assign_instance_code,
	schedule_instance_listing_refresh,
	validate_external_instance,
)


class PIMExternalInstance(Document):
	def before_naming(self):
		assign_instance_code(self)

	def validate(self):
		validate_external_instance(self)

	def on_update(self):
		schedule_instance_listing_refresh(self.name)
