# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe
from frappe.model.document import Document

from cetech_pim.services.health import schedule_catalogue_health_refresh
from cetech_pim.services.locales import ensure_locale_defaults, settings_locales_changed, validate_settings
from cetech_pim.services.media import media_requirements_changed, validate_required_media_roles


class PIMSettings(Document):
	def validate(self):
		validate_settings(self)
		validate_required_media_roles(self)
		from cetech_pim.services.items import validate_leaf_item_group

		validate_leaf_item_group(self.get("new_item_group"), frappe._("Item Group When the Family Has None"))

	def on_update(self):
		# A new listing or text starts in the main language named here.
		ensure_locale_defaults()
		if frappe.flags.pim_skip_health_schedule:
			return
		previous = self.get_doc_before_save()
		if previous is None:
			return
		if not settings_locales_changed(previous, self) and not media_requirements_changed(previous, self):
			return
		schedule_catalogue_health_refresh()
