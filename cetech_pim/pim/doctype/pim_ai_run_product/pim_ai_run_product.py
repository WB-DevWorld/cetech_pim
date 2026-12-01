# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class PIMAIRunProduct(Document):
	@property
	def evidence_sent(self):
		"""What was sent, by kind and what it is, in place of the evidence rows' record codes."""
		from cetech_pim.services import evidence as evidence_service

		names = [name for name in (self.evidence or "").split(",") if name]
		if not names:
			return ""
		rows = {
			row.name: row
			for row in frappe.get_all(
				evidence_service.DOCTYPE,
				filters={"name": ["in", names]},
				fields=["name", "kind", "summary", "text"],
			)
		}
		return "\n".join(
			"{0}: {1}".format(_(rows[name].kind), evidence_service.shown_summary(rows[name]))
			for name in names
			if name in rows
		)
