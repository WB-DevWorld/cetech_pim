# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.services.media import (
	prevent_builtin_role_delete,
	refresh_products_using_role,
	sync_single_slot_keys,
	validate_media_role,
)


class PIMMediaRole(Document):
	def validate(self):
		validate_media_role(self)

	def on_update(self):
		sync_single_slot_keys(self.name)
		refresh_products_using_role(self.name)

	def on_trash(self):
		prevent_builtin_role_delete(self)
		refresh_products_using_role(self.name)
