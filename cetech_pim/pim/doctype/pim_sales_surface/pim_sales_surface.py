# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.services.external import (
	assign_surface_code,
	schedule_surface_listing_refresh,
	validate_sales_surface,
)


class PIMSalesSurface(Document):
	def before_naming(self):
		assign_surface_code(self)

	def validate(self):
		validate_sales_surface(self)

	def on_update(self):
		schedule_surface_listing_refresh(self.name)
