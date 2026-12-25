# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe
from frappe.model.document import Document
from frappe.utils import add_days, today


class PIMUseCount(Document):
	"""One line for each thing used on one day (services/use_counts.py writes it)."""

	@staticmethod
	def clear_old_logs(days=400):
		frappe.db.delete("PIM Use Count", {"day": ["<", add_days(today(), -days)]})
