# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.services.health import (
	_refresh_related_listings,
	apply_product_health,
	persist_product_findings,
)
from cetech_pim.services.products import validate_product_model


class PIMProductModel(Document):
	def validate(self):
		validate_product_model(self)
		apply_product_health(self)
		from cetech_pim.services.review import apply_product_review

		apply_product_review(self)

	def on_update(self):
		persist_product_findings(self)
		_refresh_related_listings(self.name)
