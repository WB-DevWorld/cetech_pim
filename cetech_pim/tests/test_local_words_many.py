# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Words for a place, asked for many products at once (D58)."""

import json

import frappe

from cetech_pim.services import local_text, local_words_many, simple
from cetech_pim.tests.factories import ensure_language, make_model
from cetech_pim.tests.test_ai_writeups import StandIn, WriteUpCase, anthropic_ok, caller, patch

MAIN = "A steel drill with two speeds, for wood and metal."


def answer(title):
	return anthropic_ok({"title": title, "short_description": "", "long_description": "", "note": "Enough."})


class TestLocalWordsForMany(WriteUpCase):
	def setUp(self):
		super().setUp()
		ensure_language("fr", "Français", enabled=1)
		if not frappe.db.exists("Country", "Togo"):
			frappe.get_doc({"doctype": "Country", "country_name": "Togo", "code": "tg"}).insert()
		self.place = (
			frappe.get_doc(
				{
					"doctype": "PIM Place",
					"place_name": "LM Togo",
					"place_kind": "Country",
					"country": "Togo",
					"languages": [{"locale": "fr"}],
				}
			)
			.insert()
			.name
		)
		self.names = [make_model(f"lm_{n}", f"Many Drill {n}", self.family.name).name for n in range(4)]
		self.as_user(self.editor)
		for name in self.names[:3]:
			simple.save(name, {"text": {"short_description": MAIN}})

	def start(self, products, *answers):
		stand_in = StandIn(*answers)
		with patch.object(caller, "_post", stand_in):
			result = local_words_many.start(json.dumps(products), "fr", self.place)
		return result, stand_in

	def mine(self):
		groups = {group["key"]: group for group in simple.home()["groups"]}
		return groups.get("local", {"count": 0, "rows": []})

	def test_one_run_suggests_for_each_and_they_wait_on_my_work(self):
		local_text.save(self.names[2], "fr", {"title": "Déjà écrit"}, self.place)
		result, stand_in = self.start(self.names, answer("Perceuse un"), answer("Perceuse deux"))
		self.assertEqual((result["products"], len(stand_in.calls)), (2, 2))
		reasons = {row["product"]: row["reason"] for row in result["left_out"]}
		self.assertEqual(set(reasons), {"Many Drill 2", "Many Drill 3"})
		self.assertIn("already has words", reasons["Many Drill 2"])
		self.assertIn("no main text", reasons["Many Drill 3"])
		run = frappe.get_doc("PIM AI Run", result["run"])
		self.assertEqual((run.status, len(run.products)), ("Finished", 2))

		group = self.mine()
		self.assertEqual({row["name"] for row in group["rows"]}, set(self.names[:2]))
		self.assertEqual(group["rows"][0]["stage"]["key"], "suggested")
		self.assertEqual(group["rows"][0]["words_for"], {"place": self.place, "shop": "", "locale": "fr"})
		page = local_text.text(self.names[0], "fr", self.place)
		self.assertEqual((page["boxes"]["title"], page["suggested"]["title"]), ("", "Perceuse un"))

		# Asked again, an unanswered suggestion is not paid for twice.
		again, stand_in = self.start(self.names[:2])
		self.assertEqual((again["run"], again["products"], len(stand_in.calls)), (None, 0, 0))
		local_text.answer(self.names[0], "fr", "title", 1, self.place)
		local_text.answer(self.names[1], "fr", "title", 0, self.place)
		self.assertEqual(self.mine()["count"], 0)

	def test_a_suggestion_waits_for_the_person_who_asked(self):
		self.start(self.names[:1], answer("Perceuse"))
		self.as_user(self.manager)
		self.assertEqual(self.mine()["count"], 0)

	def test_with_the_ai_off_nothing_starts_and_nothing_is_made(self):
		frappe.set_user("Administrator")
		self.switch_on(enabled=0)
		self.as_user(self.editor)
		self.assertFalse(local_words_many.offer()["on"])
		self.assertRaises(frappe.ValidationError, self.start, self.names)
		self.assertEqual(frappe.db.count("PIM Local Text"), 0)

	def test_who_may_ask_and_for_what(self):
		offer = local_words_many.offer()
		self.assertIn((self.place, "fr"), [(row["place"], row["locale"]) for row in offer["places"]])
		for products, place in ((["x"] * 1, None), ([], self.place), (list(range(1, 52)), self.place)):
			self.assertRaises(
				frappe.ValidationError, local_words_many.start, json.dumps(products), "fr", place
			)
		self.as_user(self.viewer)
		self.assertRaises(frappe.PermissionError, local_words_many.offer)
		self.assertRaises(frappe.PermissionError, self.start, self.names)
