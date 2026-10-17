# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.publication.woocommerce.profile import validate_woocommerce_profile


class PIMWooCommercePublicationProfile(Document):
	def validate(self):
		validate_woocommerce_profile(self)
