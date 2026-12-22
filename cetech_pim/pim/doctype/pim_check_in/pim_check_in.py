# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.services.check_in import only_the_page_writes


class PIMCheckIn(Document):
	def validate(self):
		only_the_page_writes(self)
