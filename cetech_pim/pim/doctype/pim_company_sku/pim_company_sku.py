# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

from cetech_pim.services.company_packs import of_a_company
from cetech_pim.services.company_skus import refuse_deleting, validate_company_sku


class PIMCompanySKU(Document):
	def validate(self):
		validate_company_sku(self)

	def db_insert(self, *args, **kwargs):
		"""Turn the database's refusal of a second code for one pair into the words staff know."""
		try:
			return super().db_insert(*args, **kwargs)
		except (frappe.DuplicateEntryError, frappe.UniqueValidationError) as exc:
			if "pim_company_sku_pair" in str(exc):
				frappe.clear_last_message()
				frappe.throw(
					_("{0} already has a company SKU for this item. Reload the page to see it.").format(
						self.company
					),
					frappe.ValidationError,
				)
			raise

	def on_update(self):
		# It sells the packs of the item too, those that were added while it did not sell the item as well.
		if cint(self.enabled):
			of_a_company(self.sku, self.company)

	def on_trash(self):
		refuse_deleting(self)
