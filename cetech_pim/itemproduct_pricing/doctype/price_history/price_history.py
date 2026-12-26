# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class PriceHistory(Document):
	def validate(self):
		if not self.is_new():
			frappe.throw(_("The price history is kept as it was written. It cannot be changed."))
