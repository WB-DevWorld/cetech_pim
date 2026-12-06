# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import get_fullname

# Set by the PIM's own code while it writes the log. Without it, nothing is saved.
WRITER_FLAG = "pim_ai_writer"


class PIMAIRun(Document):
	@property
	def instructions(self):
		from cetech_pim.services.ai.prompts import instructions_label

		return instructions_label(self.prompt_name, self.prompt_version)

	def validate(self):
		if not self.flags.get(WRITER_FLAG):
			frappe.throw(
				_("The log of a run is written by the PIM and cannot be changed."), frappe.ValidationError
			)
		# The list and the page show the person's name; the login stays behind it (0.20.4).
		if self.started_by and not self.started_by_name:
			self.started_by_name = get_fullname(self.started_by)
