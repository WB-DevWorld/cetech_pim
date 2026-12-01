# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from cetech_pim.pim.doctype.pim_ai_run.pim_ai_run import WRITER_FLAG


class PIMAIProposal(Document):
	@property
	def instructions(self):
		from cetech_pim.services.ai.prompts import instructions_label

		return instructions_label(self.prompt_name, self.prompt_version)

	def validate(self):
		# Decisions go through Accept, Change and Refuse on the proposal, which check who may
		# take them and what the product allows. A save from the form changes nothing.
		if not self.flags.get(WRITER_FLAG):
			frappe.throw(
				_("A proposal is changed only with Accept, Change or Refuse on each value."),
				frappe.ValidationError,
			)
