# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.services.ai.library import refuse_deleting_used_prompt, validate_prompt


class PIMAIPrompt(Document):
	def validate(self):
		validate_prompt(self)

	def on_trash(self):
		refuse_deleting_used_prompt(self)
