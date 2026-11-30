# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class PIMGoogleCategory(Document):
	"""One of Google's product categories. Loaded by `services.google_categories`, never by hand."""

	def validate(self):
		_refuse_hand_change()

	def on_trash(self):
		_refuse_hand_change()


def _refuse_hand_change():
	if frappe.flags.pim_loading_google_categories:
		return
	frappe.throw(
		_(
			"Google's product categories come from Google's own list and are not changed by hand. "
			"Choose one of them on a product or on a category instead."
		),
		frappe.ValidationError,
	)
