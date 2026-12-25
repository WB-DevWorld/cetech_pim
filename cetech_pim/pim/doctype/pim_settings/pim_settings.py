# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe
from frappe.model.document import Document

from cetech_pim.services.health import schedule_catalogue_health_refresh
from cetech_pim.services.locales import ensure_locale_defaults, settings_locales_changed, validate_settings
from cetech_pim.services.media import media_requirements_changed, validate_required_media_roles
from cetech_pim.services.review import different_person_required, tell_when_the_rule_changes


class PIMSettings(Document):
	def validate(self):
		# Read as it is stored, before this save: a rule that was never stored counts as on.
		self.flags.different_person_was_required = different_person_required()
		validate_settings(self)
		validate_required_media_roles(self)
		from cetech_pim.services.items import validate_leaf_item_group

		validate_leaf_item_group(self.get("new_item_group"), frappe._("Item Group When the Family Has None"))

	def on_update(self):
		# A new listing or text starts in the main language named here.
		ensure_locale_defaults()
		tell_when_the_rule_changes(self, self.flags.different_person_was_required)
		if frappe.flags.pim_skip_health_schedule:
			return
		previous = self.get_doc_before_save()
		if previous is None:
			return
		if not settings_locales_changed(previous, self) and not media_requirements_changed(previous, self):
			return
		schedule_catalogue_health_refresh()
