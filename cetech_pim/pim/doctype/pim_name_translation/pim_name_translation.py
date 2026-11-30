# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document


class PIMNameTranslation(Document):
	def onload(self):
		from cetech_pim.services.name_translations import carry_out_of_date_message

		carry_out_of_date_message(self)

	def validate(self):
		from cetech_pim.services.name_translations import validate_name_translation

		validate_name_translation(self)

	def on_update(self):
		from cetech_pim.services.name_translations import after_change

		after_change(self)

	def on_trash(self):
		from cetech_pim.services.name_translations import after_change

		after_change(self, deleting=True)
