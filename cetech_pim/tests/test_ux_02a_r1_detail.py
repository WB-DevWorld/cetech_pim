# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Permission behavior for the quality-issue detail report.

Runs inside Frappe. A source-string check does not replace this test.
"""

import frappe

from cetech_pim.pim.report.pim_quality_issue_detail.pim_quality_issue_detail import execute
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import make_attribute, make_family, make_group, make_model, make_user


class TestQualityIssueDetailPermissions(PIMTestCase):
	def test_editor_cannot_read_a_restricted_products_finding(self):
		group = make_group("ux02ar1perm", "UX 02A R1 Permission")
		attribute = make_attribute("ux02ar1perm_note", "UX 02A Permission Note", group.name, "Text")
		family = make_family(
			"ux02ar1perm_family",
			"UX 02A R1 Permission Family",
			[{"attribute": attribute.name, "required": 0, "sort_order": 1}],
		)
		allowed = make_model("ux02ar1_allowed", "Allowed pump", family.name)
		restricted = make_model("ux02ar1_restricted", "Restricted pump", family.name)
		rule = frappe.db.get_value("PIM Quality Rule", {"enabled": 1}, "name")
		self.assertTrue(rule)
		now = frappe.utils.now()
		for product, message in (
			(allowed, "ALLOWED-FINDING-UX02A-R1"),
			(restricted, "RESTRICTED-FINDING-UX02A-R1"),
		):
			frappe.get_doc(
				{
					"doctype": "PIM Quality Issue",
					"entity_doctype": "PIM Product Model",
					"entity_name": product.name,
					"quality_rule": rule,
					"finding_key": "ux02a-r1-" + product.name,
					"severity": "Error",
					"message": message,
					"status": "Open",
					"blocks_readiness": 0,
					"first_seen": now,
					"last_seen": now,
				}
			).insert()

		editor = make_user("ux02a.r1.editor@example.com", "PIM Editor")
		frappe.get_doc(
			{
				"doctype": "User Permission",
				"user": editor.name,
				"allow": "PIM Product Model",
				"for_value": allowed.name,
				"apply_to_all_doctypes": 1,
			}
		).insert(ignore_permissions=True)
		frappe.clear_cache(user=editor.name)
		frappe.set_user(editor.name)
		self.assertTrue(frappe.has_permission("PIM Product Model", "read", doc=allowed.name))
		self.assertFalse(frappe.has_permission("PIM Product Model", "read", doc=restricted.name))

		_columns, rows, _message = execute({"status": "Open", "entity_doctype": "PIM Product Model"})
		rendered = "\n".join(str(row) for row in rows)
		self.assertIn("ALLOWED-FINDING-UX02A-R1", rendered)
		self.assertNotIn("RESTRICTED-FINDING-UX02A-R1", rendered)
		self.assertNotIn(restricted.name, rendered)

		_columns, filtered, _message = execute(
			{
				"status": "Open",
				"entity_doctype": "PIM Product Model",
				"entity_name": restricted.name,
			}
		)
		filtered_text = "\n".join(str(row) for row in filtered)
		self.assertNotIn("RESTRICTED-FINDING-UX02A-R1", filtered_text)
		self.assertNotIn(restricted.name, filtered_text)

		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			execute({})
