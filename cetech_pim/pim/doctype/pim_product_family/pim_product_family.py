# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe import _
from frappe.model.document import Document

from cetech_pim.services.families import family_health_inputs_changed, validate_family


class PIMProductFamily(Document):
	def validate(self):
		validate_family(self)
		from cetech_pim.services.items import validate_leaf_item_group

		validate_leaf_item_group(self.get("erp_item_group"), _("ERPNext Item Group"))
		from cetech_pim.services.item_cost_centre import validate_choice

		validate_choice(self)
		from cetech_pim.services.logistics import validate_family_handling

		validate_family_handling(self)

	def on_update(self):
		if not family_health_inputs_changed(self):
			return
		from cetech_pim.services.health import schedule_family_health_refresh

		schedule_family_health_refresh(self.name)
