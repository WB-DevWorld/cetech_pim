# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.services.search_phrases import validate_phrase


class PIMSearchPhrase(Document):
	def validate(self):
		validate_phrase(self)
