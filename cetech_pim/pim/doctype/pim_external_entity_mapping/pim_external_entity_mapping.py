# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from cetech_pim.services.external import validate_mapping


class PIMExternalEntityMapping(Document):
	def validate(self):
		validate_mapping(self)

	def save(self, *args, **kwargs):
		try:
			return super().save(*args, **kwargs)
		except frappe.DuplicateEntryError as exc:
			text = str(exc)
			if "remote_mapping_key" in text:
				frappe.throw(
					_("External ID {0} is already mapped on that instance.").format(self.external_id),
					frappe.ValidationError,
				)
			if "internal_mapping_key" in text:
				frappe.throw(
					_(
						"This record already has a store id in this store for that kind of record and language. Change the store id it already has instead of adding a second one."
					),
					frappe.ValidationError,
				)
			raise
