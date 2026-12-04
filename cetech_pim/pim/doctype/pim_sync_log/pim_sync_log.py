# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from cetech_pim.publication.sync_log import (
	LOCAL_EVENTS,
	LOCAL_STATUSES,
	STORE_APP_EVENT,
	STORE_APP_STATUS,
)


class PIMSyncLog(Document):
	def validate(self):
		if not self.is_new():
			frappe.throw(_("A sync log row cannot be changed."), frappe.ValidationError)
		if self.event_type == STORE_APP_EVENT:
			allowed = self.status == STORE_APP_STATUS
		else:
			allowed = self.event_type in LOCAL_EVENTS and self.status in LOCAL_STATUSES
		if not allowed:
			frappe.throw(
				_("That integration event is not written by this version."),
				frappe.ValidationError,
			)
