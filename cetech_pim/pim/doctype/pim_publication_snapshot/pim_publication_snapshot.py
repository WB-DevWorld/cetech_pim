# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class PIMPublicationSnapshot(Document):
	def validate(self):
		if not self.is_new():
			frappe.throw(_("A publication snapshot cannot be changed."), frappe.ValidationError)
		from cetech_pim.publication.snapshots import seal_snapshot

		seal_snapshot(self)
