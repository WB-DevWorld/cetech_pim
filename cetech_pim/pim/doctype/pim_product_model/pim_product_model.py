# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe
from frappe.model.document import Document

from cetech_pim.services.health import (
	_refresh_related_listings,
	apply_product_health,
	persist_product_findings,
)
from cetech_pim.services.lasting_ids import keep_lasting_id
from cetech_pim.services.products import assign_product_code, validate_product_model


class PIMProductModel(Document):
	def before_naming(self):
		assign_product_code(self)

	def validate(self):
		from cetech_pim.services.google_categories import apply_google_category

		keep_lasting_id(self)
		# First, so that the review below sees a confirmed Google category as the change it is.
		apply_google_category(self)
		validate_product_model(self)
		from cetech_pim.services.where_sold import mark_not_sold_online, validate_not_sold_on

		mark_not_sold_online(self)
		validate_not_sold_on(self)
		from cetech_pim.services.goes_with import validate_goes_with

		validate_goes_with(self)
		from cetech_pim.services.item_cost_centre import validate_choice

		validate_choice(self)
		from cetech_pim.services.details_done import keep_details_done

		keep_details_done(self)
		apply_product_health(self)
		from cetech_pim.services.review import apply_product_review

		apply_product_review(self)
		from cetech_pim.services.imported import apply_imported_mark

		# After the review step, which has already refused a send that is not allowed.
		apply_imported_mark(self)

	def on_update(self):
		persist_product_findings(self)
		_refresh_related_listings(self.name)
		from cetech_pim.services import ready_for_shops, review_notices

		review_notices.product_moved(self)
		ready_for_shops.approved(self)

	def on_trash(self):
		from cetech_pim.services.review import refuse_deleting_approved

		refuse_deleting_approved(self)
		from cetech_pim.services import goes_with, shop_media

		shop_media.forget_product(self.name)
		goes_with.forget_product(self.name)
		# Findings point back at this product. Remove them before Frappe's link check, as a
		# listing does. Without this a product with an open finding could not be deleted at all.
		for name in frappe.get_all(
			"PIM Quality Issue",
			filters={"entity_doctype": self.doctype, "entity_name": self.name},
			pluck="name",
		):
			frappe.delete_doc("PIM Quality Issue", name, ignore_permissions=True, force=True)
