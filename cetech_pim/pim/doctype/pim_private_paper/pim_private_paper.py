# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.services.private_papers import validate_paper


class PIMPrivatePaper(Document):
	def validate(self):
		validate_paper(self)
