"""What the store apps say about a product, on the simple page (services/in_shops.py)."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from cetech_pim.services import in_shops

HERE = "cetech_pim.tests.test_in_shops."


def answers(product):
	return [
		{
			"shop": "web",
			"key": "in_shop",
			"title": "Online shop",
			"label": "In the shop",
			"tone": "green",
			"secret": product,
		},
		{"shop": "till", "label": "Not sent", "tone": "purple", "note": "Press Send."},
		{"shop": "empty", "label": ""},
	]


def fails(product):
	raise ValueError("no connection")


class TestInShops(FrappeTestCase):
	def ask(self, *methods):
		with patch.object(frappe, "get_hooks", return_value=[HERE + name for name in methods]):
			return in_shops.in_shops("PIM-PM-1")

	def test_only_known_words_and_colours_reach_the_page(self):
		self.assertEqual(
			self.ask("answers"),
			[
				{
					"key": "in_shop",
					"title": "Online shop",
					"label": "In the shop",
					"tone": "green",
					"note": "",
				},
				{"key": "", "title": "till", "label": "Not sent", "tone": "gray", "note": "Press Send."},
			],
		)

	def test_a_store_app_that_fails_does_not_stop_the_others(self):
		with patch.object(frappe, "log_error") as logged:
			self.assertEqual(len(self.ask("fails", "answers")), 2)
		logged.assert_called_once()

	def test_no_store_app_says_nothing(self):
		self.assertEqual(self.ask(), [])
