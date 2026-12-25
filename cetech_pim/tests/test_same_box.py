# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Two people change the same box of one product (D63). Nothing is lost without a word."""

import json

import frappe

from cetech_pim.services import local_text, pack_sizes, simple
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	ensure_language,
	ensure_measured_uom,
	make_attribute,
	make_category,
	make_family,
	make_group,
	make_item,
	make_option,
)


class TestSameBox(PIMTestCase):
	def setUp(self):
		super().setUp()
		ensure_language("en-GH")
		self.litre = ensure_measured_uom("SB Litre", "Volume")
		ensure_measured_uom("Centimeter", "Length")
		ensure_measured_uom("Kg", "Mass")
		group = make_group("sb_group", "Same box").name
		make_attribute("sb_volts", "Volts", group, "Decimal")
		make_attribute("sb_volume", "Volume", group, "Measurement")
		make_attribute("sb_colour", "Colour", group, "Select")
		self.red, self.blue = (make_option("sb_colour", code, code.title()).name for code in ("red", "blue"))
		make_family(
			"sb_tool",
			"Same box tool",
			[{"attribute": code} for code in ("sb_volts", "sb_volume", "sb_colour")],
		)
		self.categories = [make_category(f"sb_cat_{n}", f"Same box {n}").name for n in range(3)]
		self.item = make_item("SB-ITEM").name
		self.ama = self.person("sb.ama@example.com", "PIM Editor", "Ama")
		self.kofi = self.person("sb.kofi@example.com", "PIM Editor", "Kofi")
		frappe.set_user(self.ama)
		self.product = simple.add_product("Same box drill", "sb_tool")["name"]

	def person(self, email, role, name):
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": name,
				"send_welcome_email": 0,
				"user_type": "System User",
				"roles": [{"role": role}],
			}
		).insert(ignore_permissions=True)
		return user.name

	def save(self, user, changes, seen):
		frappe.set_user(user)
		return simple.save(self.product, json.dumps(changes), json.dumps(seen))

	def detail(self, attribute):
		return next(row for row in simple.product(self.product)["details"] if row["attribute"] == attribute)

	def test_a_box_of_the_product(self):
		first, second, third = self.categories
		self.save(self.ama, {"product": {"primary_category": first}}, {"product": {"primary_category": ""}})
		answer = self.save(
			self.kofi,
			{"product": {"primary_category": second, "manufacturer_model": "K-1"}},
			{"product": {"primary_category": "", "manufacturer_model": ""}},
		)
		(clash,) = answer["clashes"]
		self.assertEqual((clash["by"], clash["label"]), ("Ama", "Category"))
		self.assertEqual((clash["mine"], clash["theirs"]), ("Same box 1", "Same box 0"))
		self.assertTrue(clash["when"])
		# Kofi's other box is saved, and Ama's category stands.
		self.assertEqual((answer["primary_category"], answer["manufacturer_model"]), (first, "K-1"))
		# He keeps his own, against what he has now seen.
		kept = self.save(
			self.kofi,
			{"product": {"primary_category": second}},
			{"product": {"primary_category": clash["now"]}},
		)
		self.assertNotIn("clashes", kept)
		self.assertEqual(kept["primary_category"], second)
		# And a third change in between is told again.
		self.save(
			self.ama, {"product": {"primary_category": third}}, {"product": {"primary_category": second}}
		)
		again = self.save(
			self.kofi, {"product": {"primary_category": first}}, {"product": {"primary_category": second}}
		)
		self.assertEqual(again["clashes"][0]["theirs"], "Same box 2")

	def test_a_number_and_a_measurement(self):
		self.save(self.ama, {"details": {"sb_volts": "12"}}, {"details": {"sb_volts": None}})
		answer = self.save(self.kofi, {"details": {"sb_volts": "18,5"}}, {"details": {"sb_volts": None}})
		self.assertEqual(
			[(row["by"], row["mine"], row["theirs"], row["now"]) for row in answer["clashes"]],
			[("Ama", "18.5", "12", 12)],
		)
		self.assertEqual(self.detail("sb_volts")["value"], 12)
		litres = lambda value: {"value": value, "uom": self.litre}  # noqa: E731
		self.save(self.ama, {"details": {"sb_volume": litres("4")}}, {"details": {"sb_volume": ""}})
		answer = self.save(
			self.kofi, {"details": {"sb_volume": litres("5")}}, {"details": {"sb_volume": litres(4)}}
		)
		self.assertNotIn("clashes", answer)
		answer = self.save(
			self.ama, {"details": {"sb_volume": litres("6")}}, {"details": {"sb_volume": litres(4)}}
		)
		self.assertEqual(answer["clashes"][0]["by"], "Kofi")
		self.assertIn("5", answer["clashes"][0]["theirs"])

	def test_a_choice_that_was_taken_away(self):
		self.save(self.ama, {"details": {"sb_colour": self.red}}, {"details": {"sb_colour": None}})
		self.save(self.kofi, {"details": {"sb_colour": ""}}, {"details": {"sb_colour": self.red}})
		answer = self.save(
			self.ama, {"details": {"sb_colour": self.blue}}, {"details": {"sb_colour": self.red}}
		)
		self.assertEqual(
			[(row["by"], row["mine"], row["theirs"]) for row in answer["clashes"]], [("Kofi", "Blue", "")]
		)

	def test_words(self):
		self.save(self.ama, {"text": {"title": "Ama's title"}}, {"text": {"title": ""}})
		answer = self.save(
			self.kofi,
			{"text": {"title": "Kofi's title", "seo_title": "Drill"}},
			{"text": {"title": "", "seo_title": ""}},
		)
		self.assertEqual(
			[(row["by"], row["mine"], row["theirs"]) for row in answer["clashes"]],
			[("Ama", "Kofi's title", "Ama's title")],
		)
		self.assertEqual((answer["text"]["title"], answer["text"]["seo_title"]), ("Ama's title", "Drill"))
		long = lambda words: {"text": {"long_html": f"<p>{words}</p>"}}  # noqa: E731
		self.save(self.ama, long("One"), {"text": {"long_html": ""}})
		answer = self.save(self.kofi, long("Two"), {"text": {"long_html": ""}})
		self.assertEqual((answer["clashes"][0]["mine"], answer["clashes"][0]["theirs"]), ("Two", "One"))
		features = {"text": {"features": "Light\nStrong"}}
		self.save(self.ama, features, {"text": {"features": []}})
		answer = self.save(self.kofi, {"text": {"features": "Heavy"}}, {"text": {"features": []}})
		self.assertEqual(answer["clashes"][0]["theirs"], "Light\nStrong")

	def test_your_own_saves_never_stop_you(self):
		"""One after the other, or from a second device that still shows the old value."""
		for value in ("1", "2", "3"):
			answer = self.save(self.ama, {"details": {"sb_volts": value}}, {"details": {"sb_volts": None}})
			self.assertNotIn("clashes", answer)
		# The first save of any words makes the text, with the product's name as its title.
		self.save(self.ama, {"text": {"seo_title": "Drill"}}, {"text": {"seo_title": ""}})
		answer = self.save(self.ama, {"text": {"title": "A drill"}}, {"text": {"title": ""}})
		self.assertNotIn("clashes", answer)
		self.save(self.ama, {"text": {"short_html": "<p>Short</p>"}}, {"text": {"short_html": ""}})
		answer = self.save(
			self.ama, {"text": {"short_description": "Again"}}, {"text": {"short_description": ""}}
		)
		self.assertNotIn("clashes", answer)

	def test_the_same_answer_twice_is_no_clash(self):
		self.save(self.ama, {"details": {"sb_volts": "12"}}, {"details": {"sb_volts": None}})
		answer = self.save(self.kofi, {"details": {"sb_volts": "12.0"}}, {"details": {"sb_volts": None}})
		self.assertNotIn("clashes", answer)

	def test_another_box_changed_by_someone_else_is_no_clash(self):
		self.save(self.ama, {"details": {"sb_volts": "12"}}, {"details": {"sb_volts": None}})
		answer = self.save(self.kofi, {"details": {"sb_colour": self.red}}, {"details": {"sb_colour": None}})
		self.assertNotIn("clashes", answer)
		self.assertEqual(self.detail("sb_volts")["value"], 12)

	def test_a_page_that_was_open_before_the_upgrade_saves_as_before(self):
		self.save(self.ama, {"details": {"sb_volts": "12"}}, {})
		frappe.set_user(self.kofi)
		simple.save(self.product, {"details": {"sb_volts": "18"}})
		self.assertEqual(self.detail("sb_volts")["value"], 18)

	def test_what_the_page_was_given_equals_what_the_record_holds(self):
		"""The page sends back what `product` gave it, through JSON. That must never look changed."""
		self.save(
			self.ama,
			{
				"product": {"primary_category": self.categories[0], "manufacturer_model": "A-1"},
				"text": {"title": "T", "long_html": "<h2>One</h2><p>Two &amp; three</p>", "features": "a\nb"},
				"details": {"sb_volts": "0,1", "sb_volume": {"value": "2,5", "uom": self.litre}},
			},
			{},
		)
		page = json.loads(frappe.as_json(simple.product(self.product)))
		details = {row["attribute"]: row for row in page["details"]}
		volume = details["sb_volume"]
		answer = self.save(
			self.kofi,
			{
				"product": {"primary_category": self.categories[1], "manufacturer_model": "B-1"},
				"text": {"title": "U", "long_html": "<p>New</p>", "features": "c"},
				"details": {"sb_volts": "0,2", "sb_volume": {"value": "3", "uom": self.litre}},
			},
			{
				"product": {key: page[key] for key in ("primary_category", "manufacturer_model")},
				"text": {key: page["text"][key] for key in ("title", "long_html", "features")},
				"details": {
					"sb_volts": details["sb_volts"]["value"],
					"sb_volume": {"value": volume["value"], "uom": volume["unit"]},
				},
			},
		)
		self.assertNotIn("clashes", answer)

	def test_words_in_another_language(self):
		ensure_language("fr")

		def save(user, words, seen):
			frappe.set_user(user)
			return local_text.save(
				self.product, "fr", json.dumps({"title": words}), seen=json.dumps({"title": seen})
			)

		save(self.ama, "Perceuse", "")
		answer = save(self.kofi, "Foreuse", "")
		self.assertEqual((answer["clashes"][0]["by"], answer["clashes"][0]["theirs"]), ("Ama", "Perceuse"))
		self.assertEqual(answer["boxes"]["title"], "Perceuse")
		self.assertEqual(save(self.kofi, "Foreuse", "Perceuse")["boxes"]["title"], "Foreuse")

	def test_the_size_of_a_pack(self):
		frappe.set_user(self.ama)
		simple.add_versions(self.product, json.dumps([{"values": {}, "erp_item": self.item}]))
		empty = pack_sizes.read(self.product)["rows"][0]
		offer = empty["offer"]

		def values(weight):
			return {"weight": weight, "weight_unit": "Kg", "source": "Measured", "sizes": ["", "", ""]}

		def save(user, weight, seen):
			frappe.set_user(user)
			return pack_sizes.save(
				self.product, offer, json.dumps(values(weight)), seen=json.dumps({offer: seen})
			)

		first = save(self.ama, "2,5", empty)["rows"][0]
		answer = save(self.kofi, "3", empty)
		self.assertEqual(answer["clash"]["by"], "Ama")
		self.assertIn("3 Kg", answer["clash"]["mine"])
		self.assertIn("2.5 Kg", answer["clash"]["theirs"])
		self.assertEqual(answer["rows"][0]["weight"], 2.5)
		self.assertEqual(save(self.kofi, "3", first)["rows"][0]["weight"], 3)
		self.assertNotIn("clash", save(self.kofi, "4", empty))
