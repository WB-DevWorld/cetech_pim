# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.services.attributes import validate_attribute_option


class PIMAttributeOption(Document):
	def validate(self):
		validate_attribute_option(self)

	def on_trash(self):
		from cetech_pim.services.name_translations import delete_translations_of

		# Its names in other languages go with it.
		delete_translations_of(self.doctype, self.name)
