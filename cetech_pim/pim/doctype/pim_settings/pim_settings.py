# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe
from frappe.model.document import Document

from cetech_pim.services.health import schedule_catalogue_health_refresh
from cetech_pim.services.locales import settings_locales_changed, validate_settings


class PIMSettings(Document):
	def validate(self):
		validate_settings(self)

	def on_update(self):
		if frappe.flags.pim_skip_health_schedule:
			return
		previous = self.get_doc_before_save()
		if previous is None or not settings_locales_changed(previous, self):
			return
		schedule_catalogue_health_refresh()
