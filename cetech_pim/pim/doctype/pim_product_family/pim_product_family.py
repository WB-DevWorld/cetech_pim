# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.services.families import validate_family


class PIMProductFamily(Document):
	def validate(self):
		validate_family(self)
