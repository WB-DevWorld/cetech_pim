# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe
from frappe.model.document import Document


class ItemProductPricingSettings(Document):
	def on_update(self):
		from cetech_pim.itemproduct_pricing import engine

		engine.settings_changed(self)
