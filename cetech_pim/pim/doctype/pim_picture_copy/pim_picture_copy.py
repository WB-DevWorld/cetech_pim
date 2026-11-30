# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from cetech_pim.pim.doctype.pim_ai_run.pim_ai_run import WRITER_FLAG


class PIMPictureCopy(Document):
	def validate(self):
		if not self.flags.get(WRITER_FLAG):
			frappe.throw(
				_("A cleaned copy is accepted or refused from the product's Write-up menu."),
				frappe.ValidationError,
			)
