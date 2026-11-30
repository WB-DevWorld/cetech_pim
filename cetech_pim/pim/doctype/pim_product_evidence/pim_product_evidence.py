# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.services.evidence import refuse_deleting_used_evidence, validate_evidence


class PIMProductEvidence(Document):
	def validate(self):
		validate_evidence(self)

	def on_trash(self):
		refuse_deleting_used_evidence(self)
