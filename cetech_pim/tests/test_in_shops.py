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


def reaches(product):
	"""A store app that also says how far the product has come at the shop (D81)."""
	return [
		{
			"shop": "web",
			"key": "waiting",
			"title": "Online shop",
			"label": "Needs attention",
			"tone": "orange",
			"note": "The shop did not take it.",
			"surfaces": ["web_gh"],
			"sellers": {"web_gh": ["First Company", ""], "web_tg": [], "web_ng": "Second Company"},
			"stage": "failed",
			"stages": [
				{"key": "prepared", "label": "Prepared", "number": 1, "state": "done", "note": None},
				{"key": "queued", "label": "Sent", "number": "2", "state": "blocked", "note": "Refused"},
				{"key": "accepted", "label": "Taken", "number": 3, "state": "glowing"},
				{"key": "seen", "label": ""},
				"visible",
			],
			"last": {"result": "The shop refused it", "when": "26 Dec, 10:15", "on": "2026-12-26 10:15:00"},
			"who": "A PIM Manager",
			"retry": {
				"label": "Try again",
				"method": "store_app.try_again",
				"args": {"product": product, "shop": "web"},
				"confirm": "Try again at Online shop?",
				"helps": True,
				"secret": "x",
			},
			"go": {"label": "Look at the update", "address": "/desk/update/1", "secret": "x"},
			"secret": product,
		},
		{
			"shop": "till",
			"label": "Not sent",
			"stage": "prepared",
			"last": "yesterday",
			"retry": {"label": "x"},
			"go": {"label": "Elsewhere", "address": "https://example.com/"},
		},
	]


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

	def test_how_far_it_came_at_a_shop_is_passed_on_in_the_shapes_the_page_draws(self):
		first, second = self.ask("reaches")
		self.assertEqual(
			first,
			{
				"key": "waiting",
				"title": "Online shop",
				"label": "Needs attention",
				"tone": "orange",
				"note": "The shop did not take it.",
				"shop": "web",
				"surfaces": ["web_gh"],
				"sellers": {"web_gh": ["First Company"]},
				"stage": "failed",
				"stages": [
					{"key": "prepared", "label": "Prepared", "number": 1, "state": "done", "note": ""},
					{"key": "queued", "label": "Sent", "number": 2, "state": "blocked", "note": "Refused"},
					# A state the strip does not know is drawn as still to do, never as done.
					{"key": "accepted", "label": "Taken", "number": 3, "state": "todo", "note": ""},
				],
				"last": {"result": "The shop refused it", "when": "26 Dec, 10:15"},
				"who": "A PIM Manager",
				"retry": {
					"label": "Try again",
					"method": "store_app.try_again",
					"args": {"product": "PIM-PM-1", "shop": "web"},
					"confirm": "Try again at Online shop?",
					"helps": True,
				},
				"go": {"label": "Look at the update", "address": "/desk/update/1"},
			},
		)
		# Nothing is made up where the store app says little: no last result, and no way to try again.
		self.assertEqual(second["stage"], "prepared")
		self.assertEqual(second["stages"], [])
		self.assertIsNone(second["last"])
		self.assertIsNone(second["retry"])
		# A way that leads off this site is no way.
		self.assertIsNone(second["go"])
		self.assertEqual(second["surfaces"], [])
		self.assertEqual(second["sellers"], {})
