# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.itemproduct_pricing import costs


class ItemLandedCost(Document):
	def validate(self):
		costs.validate_cost(self)

	def on_update(self):
		costs.cost_changed(self)

	def after_delete(self):
		costs.cost_changed(self)
