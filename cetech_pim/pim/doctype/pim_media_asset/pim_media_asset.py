# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.services.media import refresh_products_using_asset, validate_media_asset


class PIMMediaAsset(Document):
	def validate(self):
		validate_media_asset(self)

	def on_update(self):
		from cetech_pim.services.review import asset_source_is_material, bump_products, products_using_asset

		refresh_products_using_asset(self.name)
		if asset_source_is_material(self):
			bump_products(products_using_asset(self.name))

	def on_trash(self):
		from cetech_pim.services.review import bump_products, products_using_asset

		products = products_using_asset(self.name)
		refresh_products_using_asset(self.name)
		bump_products(products)
