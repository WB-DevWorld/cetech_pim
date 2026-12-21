# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.itemproduct_pricing import engine


class PricingPolicy(Document):
	def validate(self):
		engine.validate_policy(self)

	def on_update(self):
		engine.policy_changed(self)
