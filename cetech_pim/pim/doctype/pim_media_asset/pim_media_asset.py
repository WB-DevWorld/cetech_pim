# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.services.media import refresh_products_using_asset, validate_media_asset


class PIMMediaAsset(Document):
	def validate(self):
		validate_media_asset(self)

	def on_update(self):
		refresh_products_using_asset(self.name)

	def on_trash(self):
		refresh_products_using_asset(self.name)
