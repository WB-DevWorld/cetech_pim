# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe
from frappe.model.document import Document

from cetech_pim.services.quality import (
	prevent_builtin_rule_delete,
	rule_evaluation_changed,
	validate_quality_rule,
)


class PIMQualityRule(Document):
	def validate(self):
		validate_quality_rule(self)

	def on_update(self):
		if frappe.flags.pim_skip_health_schedule:
			return
		if not rule_evaluation_changed(self):
			return
		from cetech_pim.services.health import schedule_catalogue_health_refresh

		schedule_catalogue_health_refresh()

	def on_trash(self):
		prevent_builtin_rule_delete(self)
