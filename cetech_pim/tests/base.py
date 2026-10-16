# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe
from frappe.tests import IntegrationTestCase


class PIMTestCase(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		frappe.db.begin()

	def tearDown(self):
		frappe.db.rollback()
		frappe.set_user("Administrator")
		super().tearDown()


def validation_errors():
	errors = []
	for name in ("ValidationError", "DuplicateEntryError", "UniqueValidationError", "LinkValidationError"):
		exception = getattr(frappe, name, None)
		if exception is not None:
			errors.append(exception)
	return tuple(errors)
