# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from cetech_pim.services.listings import persist_listing_findings, validate_listing


class PIMListing(Document):
	def validate(self):
		validate_listing(self)
		from cetech_pim.services.review import apply_listing_review

		apply_listing_review(self)

	def save(self, *args, **kwargs):
		try:
			return super().save(*args, **kwargs)
		except frappe.DuplicateEntryError as exc:
			text = str(exc)
			if "listing_key" in text or "pim_listing_identity" in text:
				frappe.throw(
					_(
						"This offer already has a listing on that sales surface in that language. Open that listing and use it."
					),
					frappe.ValidationError,
				)
			raise

	def on_update(self):
		persist_listing_findings(self)
		from cetech_pim.services import ready_for_shops

		ready_for_shops.approved(self)

	def on_trash(self):
		from cetech_pim.services.review import refuse_deleting_approved

		refuse_deleting_approved(self)
		# Findings point back at this listing. Remove them before Frappe's link check.
		for name in frappe.get_all(
			"PIM Quality Issue",
			filters={"entity_doctype": self.doctype, "entity_name": self.name},
			pluck="name",
		):
			frappe.delete_doc("PIM Quality Issue", name, ignore_permissions=True, force=True)
