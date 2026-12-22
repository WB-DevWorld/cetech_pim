# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.services.local_text import refuse_deleting_live_text, validate_local_text


class PIMLocalText(Document):
	def validate(self):
		validate_local_text(self)

	def on_trash(self):
		refuse_deleting_live_text(self)
