# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.services.places import refuse_deleting_used_place, set_place_code, validate_place


class PIMPlace(Document):
	def autoname(self):
		set_place_code(self)

	def validate(self):
		validate_place(self)

	def on_trash(self):
		refuse_deleting_used_place(self)
