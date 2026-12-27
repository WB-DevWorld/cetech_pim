# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Approved products that a shop did not take, on My Work (D81 point 18). The store app is played by the
functions below; the page's side is in `tests/js/test_pim_home_publish.js`."""

from unittest.mock import patch

import frappe

from cetech_pim.services import asked_for, not_taken, simple
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import make_family, make_user

HERE = "cetech_pim.tests.test_not_taken."
SAID = []


def says():
	return SAID


def says_badly():
	return [
		None,
		"PIM-1",
		{"shops": ["Nowhere"]},
		{"product": "PIM-2"},
		{"product": "PIM-3", "shops": [" "], "unsure": "x"},
	]


def fails():
	frappe.throw("The store app's own trouble", frappe.PermissionError)


class TestNotTaken(PIMTestCase):
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		self.family = make_family("not_taken", "Not Taken", [])
		self.manager = make_user("nt.manager@example.test", "PIM Manager").name
		self.editor = make_user("nt.editor@example.test", "PIM Editor").name
		self.product = (
			frappe.get_doc(
				{
					"doctype": "PIM Product Model",
					"product_name": "Not Taken Kettle",
					"product_family": self.family.name,
				}
			)
			.insert()
			.name
		)
		SAID[:] = [{"product": self.product, "shops": ["Online  shop", "Second shop"], "unsure": ["Third"]}]

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def group(self, user, *methods):
		frappe.set_user(user)
		hooks = frappe.get_hooks
		with patch.object(
			frappe,
			"get_hooks",
			side_effect=lambda hook=None, *args, **kwargs: [HERE + name for name in methods]
			if hook == not_taken.HOOK
			else []
			if hook == asked_for.WAITING
			else hooks(hook, *args, **kwargs),
		):
			groups = {group["key"]: group for group in simple.home()["groups"]}
		return groups.get("not_taken")

	def test_a_manager_has_them_on_my_work_with_the_shops_by_name(self):
		group = self.group(self.manager, "says")
		self.assertEqual((group["title"], group["count"]), ("These did not reach a shop, or may not have", 1))
		row = group["rows"][0]
		self.assertEqual(row["name"], self.product)
		self.assertEqual(row["not_taken"], {"shops": ["Online shop", "Second shop"], "unsure": ["Third"]})

	def test_nobody_else_is_asked_for_and_no_store_app_means_no_group(self):
		self.assertIsNone(self.group(self.editor, "says"))
		self.assertIsNone(self.group(self.manager))

	def test_a_store_app_that_fails_or_makes_no_sense_is_left_out(self):
		said = list(frappe.local.message_log or [])
		with patch.object(frappe, "log_error") as logged:
			self.assertEqual(self.group(self.manager, "fails", "says_badly", "says")["count"], 1)
		logged.assert_called_once()
		self.assertEqual(logged.call_args.kwargs["title"], not_taken.LOG)
		self.assertEqual(frappe.local.message_log, said)
