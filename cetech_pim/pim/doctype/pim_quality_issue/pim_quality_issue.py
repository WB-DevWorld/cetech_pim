# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.services.quality import validate_quality_issue


class PIMQualityIssue(Document):
	def validate(self):
		validate_quality_issue(self)
