# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe
from frappe import _
from frappe.model.document import Document

# Set by the PIM's own code while it writes the log. Without it, nothing is saved.
WRITER_FLAG = "pim_ai_writer"


class PIMAIRun(Document):
	def validate(self):
		if not self.flags.get(WRITER_FLAG):
			frappe.throw(
				_("The log of a run is written by the PIM and cannot be changed."), frappe.ValidationError
			)
