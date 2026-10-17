# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.services.taxonomy import refresh_products_using_application, validate_application


class PIMApplication(Document):
	def validate(self):
		validate_application(self)

	def on_update(self):
		from cetech_pim.services.review import bump_products, products_using_application, values_changed

		previous = self.get_doc_before_save()
		was_enabled = int(previous.enabled) if previous else 1
		label_changed = bool(previous) and values_changed(self, previous, ("application_name",))
		if was_enabled and not int(self.enabled or 0):
			refresh_products_using_application(self.name)
		if label_changed:
			bump_products(products_using_application(self.name))
