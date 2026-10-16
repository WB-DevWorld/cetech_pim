# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.services.families import family_health_inputs_changed, validate_family


class PIMProductFamily(Document):
	def validate(self):
		validate_family(self)

	def on_update(self):
		if not family_health_inputs_changed(self):
			return
		from cetech_pim.services.health import schedule_family_health_refresh

		schedule_family_health_refresh(self.name)
