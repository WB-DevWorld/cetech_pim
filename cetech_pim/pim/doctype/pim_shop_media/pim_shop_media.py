# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.services.listings import refresh_shop_listings
from cetech_pim.services.shop_media import check_may_choose, choice_name, validate_choice


class PIMShopMedia(Document):
	def autoname(self):
		self.name = choice_name(self.product_model, self.sales_surface)

	def validate(self):
		check_may_choose(self.product_model)
		validate_choice(self)

	def on_update(self):
		refresh_shop_listings(self.product_model, self.sales_surface)

	def on_trash(self):
		if not self.flags.with_its_product:
			check_may_choose(self.product_model)

	def after_delete(self):
		refresh_shop_listings(self.product_model, self.sales_surface)
