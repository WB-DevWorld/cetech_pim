# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.services.attributes import validate_attribute_group


class PIMAttributeGroup(Document):
	def validate(self):
		validate_attribute_group(self)
