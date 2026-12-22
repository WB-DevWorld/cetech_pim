# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Text for one place and one language on one product (D37), each step as the role that takes it."""

import frappe

from cetech_pim.services import local_text, places, simple
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	ensure_language,
	make_attribute,
	make_family,
	make_group,
	make_instance,
	make_surface,
	make_system,
	make_user,
)

EN = "en-GH"
FR = "fr"
MAIN = "A steel claw hammer with a wooden handle. Drives nails and pulls them out again."


def make_place(name, kind="City", parent=None, country=None, languages=(EN,), **values):
	return frappe.get_doc(
		{
			"doctype": "PIM Place",
			"place_name": name,
			"place_kind": kind,
			"parent_place": parent,
			"country": country,
			"languages": [{"locale": locale} for locale in languages],
			**values,
		}
	).insert()


class TestLocalText(PIMTestCase):
	def setUp(self):
		super().setUp()
		ensure_language(EN)
		ensure_language(FR, "Français", enabled=1)
		for country, code in (("Ghana", "gh"), ("Togo", "tg"), ("Nigeria", "ng")):
			if not frappe.db.exists("Country", country):
				frappe.get_doc({"doctype": "Country", "country_name": country, "code": code}).insert()
		group = make_group("lt_group", "Local")
		make_attribute("lt_material", "Material", group.name, "Text")
		make_family("lt_tool", "Local Tool", [{"attribute": "lt_material"}])
		self.ghana = make_place("LT Ghana", "Country", country="Ghana").name
		self.accra = make_place(
			"LT Accra", parent=self.ghana, popular_areas="Osu\nMadina\nLapaz\nTema\nAdenta"
		).name
		self.kumasi = make_place("LT Kumasi", parent=self.ghana).name
		self.togo = make_place("LT Togo", "Country", country="Togo", languages=(EN, FR)).name
		self.lome = make_place("LT Lomé", parent=self.togo, languages=(EN, FR)).name
		self.editor = make_user("lt.editor@example.com", "PIM Editor").name
		self.reviewer = make_user("lt.reviewer@example.com", "PIM Reviewer").name
		self.manager = make_user("lt.manager@example.com", "PIM Manager").name
		frappe.set_user(self.editor)
		self.product = simple.add_product("LT Claw Hammer", "lt_tool")["name"]
		simple.save(self.product, {"text": {"short_description": MAIN}})

	def write(self, place, locale=EN, shop=None, **boxes):
		frappe.set_user(self.editor)
		return local_text.save(self.product, locale, boxes, place, shop)

	def approved(self, place, locale=EN, **boxes):
		self.write(place, locale, **boxes)
		local_text.send(self.product, locale, place)
		frappe.set_user(self.manager)
		return local_text.approve(self.product, locale, place)

	# ---- places

	def test_a_place_gets_its_code_and_country_from_where_it_is(self):
		self.assertEqual(self.lome, "lt-togo-lt-lome")
		self.assertEqual(frappe.db.get_value("PIM Place", self.lome, "country"), "Togo")
		frappe.set_user("Administrator")
		with self.assertRaises(frappe.ValidationError):
			make_place("LT Osu", parent=self.accra)
		with self.assertRaises(frappe.ValidationError):
			frappe.delete_doc("PIM Place", self.togo)

	def test_an_editor_does_not_add_places(self):
		with self.assertRaises(frappe.PermissionError):
			make_place("LT Tamale", parent=self.ghana)

	def test_the_first_places_are_there_and_switched_off(self):
		self.assertEqual(frappe.db.get_value("PIM Place", "togo-lome", "enabled"), 0)
		self.assertNotIn("togo-lome", {row.name for row in places.enabled_places()})

	def test_switching_a_country_off_takes_its_cities_with_it(self):
		frappe.db.set_value("PIM Place", self.togo, "enabled", 0)
		names = {row.name for row in places.enabled_places()}
		self.assertNotIn(self.lome, names)
		self.assertIn(self.accra, names)

	# ---- what an empty box shows

	def test_an_empty_box_shows_the_country_then_the_main_text(self):
		page = local_text.text(self.product, EN, self.accra)
		self.assertEqual(page["boxes"]["short_description"], "")
		self.assertEqual(page["instead"]["short_description"]["value"], MAIN)
		self.write(self.ghana, short_description="For roofing sheets and wawa boards alike.")
		page = local_text.text(self.product, EN, self.accra)
		self.assertEqual(page["instead"]["short_description"]["source"], "LT Ghana")
		self.assertEqual(page["instead"]["title"]["value"], "LT Claw Hammer")

	def test_a_missing_language_is_never_filled_with_another(self):
		page = local_text.text(self.product, FR, self.lome)
		self.assertEqual(page["instead"]["short_description"], {"value": "", "source": ""})
		local_text.save(self.product, FR, {"title": "Marteau", "short_description": "Un marteau en acier."})
		page = local_text.text(self.product, FR, self.lome)
		self.assertEqual(page["instead"]["title"]["value"], "Marteau")

	def test_english_of_another_country_falls_back_to_the_catalogues_english(self):
		self.assertEqual(local_text.base_locale("en-NG"), EN)
		self.assertEqual(local_text.base_locale("fr-TG"), FR)
		self.assertIsNone(local_text.base_locale("pt"))

	# ---- the check

	def test_the_product_is_not_touched_by_a_text_for_a_place(self):
		before = frappe.db.get_value(
			"PIM Product Model", self.product, ["editorial_revision", "editorial_state"]
		)
		self.approved(self.accra, short_description="Sold with a spare handle at our Osu branch in Accra.")
		after = frappe.db.get_value(
			"PIM Product Model", self.product, ["editorial_revision", "editorial_state"]
		)
		self.assertEqual(before, after)

	def test_a_manager_approves_and_nobody_approves_their_own(self):
		self.write(self.accra, short_description="Sold with a spare handle at our Osu branch.")
		local_text.send(self.product, EN, self.accra)
		with self.assertRaises(frappe.PermissionError):
			local_text.approve(self.product, EN, self.accra)
		frappe.set_user(self.reviewer)
		with self.assertRaises(frappe.PermissionError):
			local_text.approve(self.product, EN, self.accra)
		frappe.set_user(self.manager)
		self.assertTrue(local_text.text(self.product, EN, self.accra)["can_approve"])
		self.assertEqual(local_text.approve(self.product, EN, self.accra)["stage"]["key"], "approved")
		local_text.save(self.product, EN, {"title": "Hammer with spare handle"}, self.kumasi)
		local_text.send(self.product, EN, self.kumasi)
		with self.assertRaises(frappe.PermissionError):
			local_text.approve(self.product, EN, self.kumasi)

	def test_a_text_being_checked_is_locked_and_comes_back_with_a_reason(self):
		self.write(self.accra, short_description="Sold with a spare handle at our Osu branch.")
		local_text.send(self.product, EN, self.accra)
		with self.assertRaises(frappe.ValidationError):
			self.write(self.accra, short_description="Something else entirely.")
		frappe.set_user(self.manager)
		self.assertEqual(simple.home()["groups"][-1]["key"], "local")
		with self.assertRaises(frappe.ValidationError):
			local_text.send_back(self.product, EN, self.accra)
		local_text.send_back(self.product, EN, self.accra, "Which branch?")
		frappe.set_user(self.editor)
		page = local_text.text(self.product, EN, self.accra)
		self.assertEqual((page["stage"]["key"], page["sent_back_reason"]), ("sent_back", "Which branch?"))
		self.assertIn("local", [group["key"] for group in simple.home()["groups"]])

	def test_the_check_cannot_be_moved_on_from_the_form(self):
		self.write(self.accra, short_description="Sold with a spare handle at our Osu branch.")
		doc = local_text._find(self.product, local_text._spot(self.accra, EN), EN)
		doc.check_state = "Approved"
		doc.approved_copy = '{"title": "x"}'
		doc.save()
		self.assertEqual(doc.check_state, "Draft")
		self.assertEqual(local_text.approved_local_texts(self.product), [])

	def test_shops_keep_the_approved_words_until_new_ones_are_approved(self):
		self.approved(
			self.accra, title="Hammer, Accra", short_description="With a spare handle at our Osu branch."
		)
		self.write(self.accra, title="Changed")
		row = local_text.approved_local_texts(self.product)[0]
		self.assertEqual(
			row["text"],
			{"title": "Hammer, Accra", "short_description": "With a spare handle at our Osu branch."},
		)
		self.assertEqual(
			(row["country"], row["inside"], row["kind"], row["locale"]), ("GH", self.ghana, "city", EN)
		)
		self.assertTrue(local_text.text(self.product, EN, self.accra)["live"])
		frappe.db.set_value("PIM Place", self.accra, "enabled", 0)
		self.assertEqual(local_text.approved_local_texts(self.product), [])

	def test_an_approved_text_asks_to_be_read_again_when_the_main_text_changes(self):
		page = self.approved(self.accra, short_description="With a spare handle at our Osu branch.")
		self.assertFalse(page["look_again"])
		frappe.set_user(self.editor)
		simple.save(self.product, {"text": {"short_description": "A fibreglass hammer now."}})
		self.assertTrue(local_text.text(self.product, EN, self.accra)["look_again"])

	# ---- one shop among several

	def shops(self):
		frappe.set_user("Administrator")
		instance = make_instance("lt_store", "Local store", make_system("lt_system", "Local system").name)
		return [make_surface(f"lt_{code}", f"LT Shop {code}", instance.name).name for code in ("a", "b")]

	def test_words_for_one_shop_are_not_given_to_another(self):
		one, other = self.shops()
		self.approved(self.accra, short_description="Brought to your door in a day.")
		self.write(self.accra, shop=one, short_description="Collect it at our Osu branch.")
		local_text.send(self.product, EN, self.accra, one)
		frappe.set_user(self.manager)
		local_text.approve(self.product, EN, self.accra, one)
		words = [
			row["text"]["short_description"] for row in local_text.approved_local_texts(self.product, one)
		]
		self.assertEqual(words, ["Collect it at our Osu branch.", "Brought to your door in a day."])
		rows = local_text.approved_local_texts(self.product, other)
		self.assertEqual([row["only_here"] for row in rows], [False])

	def test_the_nearest_place_wins_and_then_the_shop(self):
		one, _other = self.shops()
		self.write(None, shop=one, title="Everywhere in one", short_description="Sold by the box.")
		self.write(self.ghana, title="Ghana")
		self.write(self.ghana, shop=one, title="Ghana in one")
		below = local_text.text(self.product, EN, self.accra, one)["instead"]
		self.assertEqual(below["title"]["value"], "Ghana in one")
		self.assertEqual(below["short_description"]["value"], "Sold by the box.")
		self.write(self.accra, title="Accra")
		self.assertEqual(
			local_text.text(self.product, EN, self.accra, one)["instead"]["title"]["value"], "Accra"
		)
		self.assertEqual(local_text.text(self.product, EN, self.kumasi)["instead"]["title"]["value"], "Ghana")

	def test_a_text_for_nowhere_in_particular_is_the_main_text(self):
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{"doctype": "PIM Local Text", "product_model": self.product, "locale": EN}
			).insert()

	# ---- words that say nothing new

	def refused(self, place, **boxes):
		self.write(place, **boxes)
		with self.assertRaises(frappe.ValidationError) as caught:
			local_text.send(self.product, EN, place)
		return str(caught.exception)

	def test_the_main_text_with_the_town_put_in_is_refused(self):
		words = "A steel claw hammer with a wooden handle in LT Accra. Drives nails and pulls them out again."
		self.assertIn("apart from the place", self.refused(self.accra, short_description=words))

	def test_one_text_used_for_two_towns_is_refused(self):
		self.write(self.kumasi, short_description="Carpenters in LT Kumasi choose it for its spare handle.")
		message = self.refused(
			self.accra, short_description="Carpenters in LT Accra choose it for its spare handle."
		)
		self.assertIn("LT Kumasi", message)

	def test_a_list_of_areas_is_refused_and_one_or_two_are_fine(self):
		message = self.refused(
			self.accra, short_description="Buy it in Osu, Madina, Lapaz, Tema and Adenta today."
		)
		self.assertIn("at most 3", message)
		self.write(
			self.accra, short_description="Collect it at our Osu branch, or have it brought to Madina."
		)
		self.assertEqual(local_text.send(self.product, EN, self.accra)["stage"]["key"], "check")

	def test_an_empty_text_is_not_sent(self):
		self.assertIn("at least one box", self.refused(self.accra, search_words="hammer accra"))

	# ---- the picker

	def test_the_picker_lists_every_language_and_place_in_use(self):
		labels = [row["label"] for row in local_text.choices(self.product)["rows"]]
		self.assertIn("Everywhere, French", labels)
		self.assertIn("LT Togo, LT Lomé, French", labels)
		self.assertIn("LT Togo, LT Lomé, English", labels)
		self.assertIn("LT Ghana, LT Accra, English", labels)
		self.assertNotIn("LT Ghana, LT Accra, French", labels)

	def test_a_place_that_does_not_write_the_language_is_refused(self):
		for place, locale in ((self.accra, FR), ("nowhere", EN)):
			with self.assertRaises(frappe.ValidationError):
				local_text.save(self.product, locale, {"title": "x"}, place)
		with self.assertRaises(frappe.ValidationError):
			local_text.save(self.product, EN, {"approved_copy": "x"}, self.accra)
