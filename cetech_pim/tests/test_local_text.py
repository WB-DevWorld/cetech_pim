# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Text for one place and one language on one product (D37), each step as the role that takes it."""

import json
from unittest.mock import patch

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
from cetech_pim.tests.many import copies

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

	# ---- words that came back (D81 point 18)

	def came_back(self, about="short_description", **boxes):
		"""Words for Accra that a PIM Manager sent back; the editor is signed in again."""
		self.write(self.accra, **(boxes or {"title": "Hammer, Accra", "short_description": "From Osu."}))
		local_text.send(self.product, EN, self.accra)
		frappe.set_user(self.manager)
		answer = local_text.send_back(
			self.product, EN, self.accra, "The branch is in Madina, not Osu.", about=about
		)
		frappe.set_user(self.editor)
		return answer

	def back(self):
		return local_text.text(self.product, EN, self.accra)["back"]

	def test_words_that_came_back_say_which_box_and_whether_it_was_changed(self):
		self.came_back()
		back = self.back()
		self.assertEqual(
			(back["reason"], back["box"], back["by"], back["changed"], back["right"]),
			(
				"The branch is in Madina, not Osu.",
				"short_description",
				frappe.utils.get_fullname(self.manager),
				[],
				False,
			),
		)
		self.assertEqual((back["mine"], back["with"]), (False, frappe.utils.get_fullname(self.editor)))
		frappe.set_user(self.manager)
		self.assertTrue(self.back()["mine"])
		self.write(self.accra, title="Hammer in Accra")
		self.assertEqual((self.back()["changed"], self.back()["right"]), (["title"], False))
		self.write(self.accra, short_description="Collect it at our Madina branch.")
		self.assertTrue(self.back()["right"])
		self.assertEqual(local_text.text(self.product, EN, self.accra)["stage"]["key"], "sent_back")
		self.assertIn("local", [group["key"] for group in simple.home()["groups"]])
		self.write(self.accra, short_description="From Osu.")
		self.assertFalse(self.back()["right"])

	def test_a_reason_about_no_box_is_answered_by_any_change(self):
		self.came_back(about=None)
		self.assertEqual((self.back()["box"], self.back()["right"]), ("", False))
		self.write(self.accra, title="Hammer in Accra")
		self.assertTrue(self.back()["right"])

	def test_whoever_checks_again_reads_what_was_asked_and_what_changed(self):
		self.came_back()
		self.write(self.accra, short_description="Collect it at our Madina branch.")
		local_text.send(self.product, EN, self.accra)
		frappe.set_user(self.manager)
		page = local_text.text(self.product, EN, self.accra)
		self.assertTrue(page["can_approve"])
		self.assertEqual((page["back"]["changed"], page["back"]["right"]), (["short_description"], True))
		self.assertEqual(page["sent_back_reason"], "")
		page = local_text.approve(self.product, EN, self.accra)
		self.assertIsNone(page["back"])
		frappe.set_user(self.editor)
		self.write(self.accra, title="Changed once more")
		self.assertIsNone(self.back())

	def test_words_taken_back_after_a_second_sending_keep_their_reason(self):
		self.came_back()
		local_text.send(self.product, EN, self.accra)
		page = local_text.send_back(self.product, EN, self.accra)
		self.assertEqual((page["stage"]["key"], page["back"]["box"]), ("sent_back", "short_description"))
		self.assertEqual(page["back"]["by"], frappe.utils.get_fullname(self.manager))

	def test_the_box_is_one_of_the_page_and_no_form_writes_it(self):
		self.write(self.accra, short_description="From Osu.")
		local_text.send(self.product, EN, self.accra)
		frappe.set_user(self.manager)
		with self.assertRaises(frappe.ValidationError):
			local_text.send_back(self.product, EN, self.accra, "Look again.", about="approved_copy")
		frappe.set_user(self.editor)
		local_text.send_back(self.product, EN, self.accra)
		doc = local_text._find(self.product, local_text._spot(self.accra, EN), EN)
		doc.update({"sent_back_reason": "x", "sent_back_box": "Title", "sent_back_marks": "{}"})
		doc.save()
		self.assertFalse(doc.sent_back_reason or doc.sent_back_box or doc.sent_back_marks)

	def test_words_that_came_back_before_the_marks_were_kept_are_not_called_unchanged(self):
		self.came_back(about=None)
		doc = local_text._find(self.product, local_text._spot(self.accra, EN), EN)
		doc.db_set("sent_back_marks", None)
		self.assertEqual((self.back()["changed"], self.back()["right"]), (None, True))

	def test_a_check_leads_on_to_what_waits_next(self):
		"""Words of another product first, then a product; the same product's page leads to its own."""
		other = simple.add_product("LT Sledge Hammer", "lt_tool")["name"]
		local_text.save(other, EN, {"title": "Sledge hammer, Kumasi"}, self.kumasi)
		local_text.send(other, EN, self.kumasi)
		following = self.came_back()["next"]
		self.assertEqual(
			(following["name"], following["product_name"], following["words_for"]),
			(other, "LT Sledge Hammer", {"place": self.kumasi, "shop": "", "locale": EN}),
		)
		self.assertIn("LT Kumasi", following["label"])
		self.assertNotIn("next", local_text.send(self.product, EN, self.accra))
		frappe.set_user(self.manager)
		self.assertEqual(local_text.next_words(self.product), following)
		self.assertEqual(local_text.next_words(other)["name"], self.product)

	def test_the_note_under_the_bell_opens_these_words(self):
		where = "frappe.desk.doctype.notification_log.notification_log.enqueue_create_notification"
		with patch(where) as told:
			self.came_back()
		people, note = told.call_args.args
		self.assertEqual(people, [self.editor])
		self.assertEqual(note["link"], f"/desk/pim-home/product/{self.product}/step-3/-/{EN}/{self.accra}")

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
		page = local_text.text(self.product, EN, self.accra)
		self.assertTrue(page["look_again"])
		self.assertFalse(page["can_confirm"])

	def with_a_new_main_text(self):
		"""Approved words for Accra, and a main text that was changed and approved after them."""
		self.approved(self.accra, short_description="With a spare handle at our Osu branch.")
		frappe.db.set_value("PIM Local Text", {"product_model": self.product}, "approved_on", "2026-01-01")
		frappe.set_user(self.editor)
		simple.save(self.product, {"text": {"short_description": "A fibreglass hammer now."}})
		frappe.set_user(self.manager)
		self.assertFalse(local_text.text(self.product, EN, self.accra)["can_confirm"])
		self.assertEqual(local_text.waiting_for_me(), ([], 0))
		# The product's own review has tests of its own.
		frappe.db.set_value("PIM Product Model", self.product, "editorial_state", "Approved")

	def test_a_manager_says_that_words_on_a_new_main_text_are_still_right(self):
		self.with_a_new_main_text()
		self.assertTrue(local_text.text(self.product, EN, self.accra)["can_confirm"])
		self.assertEqual([row.place for row in local_text.waiting_for_me()[0]], [self.accra])
		self.assertEqual(simple.home()["groups"][-1]["rows"][0]["stage"]["key"], "approved")
		words = local_text.approved_local_texts(self.product)[0]["text"]
		frappe.set_user(self.editor)
		self.assertFalse(local_text.text(self.product, EN, self.accra)["can_confirm"])
		with self.assertRaises(frappe.PermissionError):
			local_text.still_right(self.product, EN, self.accra)
		frappe.set_user(self.manager)
		page = local_text.still_right(self.product, EN, self.accra)
		self.assertEqual((page["stage"]["key"], page["look_again"]), ("approved", False))
		self.assertEqual(local_text.approved_local_texts(self.product)[0]["text"], words)
		self.assertEqual(local_text.waiting_for_me(), ([], 0))
		with self.assertRaises(frappe.ValidationError):
			local_text.still_right(self.product, EN, self.accra)

	def test_words_to_read_again_are_found_among_hundreds_whose_main_text_was_only_saved(self):
		"""Two hundred of them were compared, in no order: the ones behind them were on nobody's list."""
		self.approved(self.kumasi, short_description="With a spare handle at our Adum branch.")
		saved = frappe.db.get_value("PIM Local Text", {"product_model": self.product})
		frappe.db.set_value("PIM Local Text", saved, "approved_on", "2026-01-01")
		frappe.db.set_value("PIM Product Model", self.product, "editorial_state", "Approved")
		copies("PIM Local Text", saved, 201, unique=("text_key", "submitted_by"))
		frappe.set_user(self.editor)
		self.product = simple.add_product("LT Saw", "lt_tool")["name"]
		simple.save(self.product, {"text": {"short_description": MAIN}})
		self.with_a_new_main_text()
		self.assertEqual([row.product_model for row in local_text.waiting_for_me()[0]], [self.product])

	def test_words_suggested_for_me_are_found_behind_five_hundred_of_somebody_else(self):
		self.write(self.accra, short_description="With a spare handle at our Osu branch.")
		name = frappe.db.get_value("PIM Local Text", {"product_model": self.product})

		def suggested(login):
			return json.dumps({"state": "ready", "words": {"title": "Hammer"}, "by": login})

		frappe.db.set_value(
			"PIM Local Text",
			name,
			{"suggested": suggested(self.editor), "modified": "2026-01-01"},
			update_modified=False,
		)
		copies(
			"PIM Local Text",
			name,
			501,
			("text_key",),
			suggested=suggested(self.manager),
			modified="2026-01-02",
		)
		rows, count = local_text.waiting_for_me()
		self.assertEqual(([row.place for row in rows], count), ([self.accra], 1))

	def test_words_that_no_longer_fit_the_main_text_go_back_and_the_shops_keep_them(self):
		self.with_a_new_main_text()
		words = local_text.approved_local_texts(self.product)[0]["text"]
		page = local_text.send_back(
			self.product, EN, self.accra, "It is fibreglass now.", about="short_description"
		)
		self.assertEqual((page["stage"]["key"], page["live"]), ("sent_back", True))
		self.assertEqual(local_text.approved_local_texts(self.product)[0]["text"], words)
		frappe.set_user(self.editor)
		self.assertEqual([row.place for row in local_text.waiting_for_me()[0]], [self.accra])
		self.assertEqual(self.back()["box"], "short_description")

	def test_a_translation_is_read_again_when_the_catalogues_own_text_changes(self):
		self.approved(self.lome, FR, title="Marteau", short_description="Un marteau en acier.")
		name = local_text._find(self.product, local_text._spot(self.lome, FR), FR).name
		self.assertFalse(local_text.text(self.product, FR, self.lome)["look_again"])
		frappe.set_user(self.editor)
		simple.save(self.product, {"text": {"short_description": "A fibreglass hammer now."}})
		read = local_text.text(self.product, FR, self.lome)
		self.assertTrue(read["look_again"])
		# Whoever reads them again sees what the catalogue says now.
		now = {row["box"]: row["text"] for row in read["main_words"]["boxes"]}
		self.assertEqual(now["short_description"], "A fibreglass hammer now.")
		self.assertIsNone(local_text.text(self.product, EN, self.accra)["main_words"])
		# Approved before the mark was kept: nobody is asked to read every translation again.
		frappe.db.set_value("PIM Local Text", name, "approved_main", None)
		self.assertFalse(local_text.text(self.product, FR, self.lome)["look_again"])

	def test_approved_words_on_an_unchanged_main_text_do_not_go_back(self):
		self.approved(self.accra, short_description="With a spare handle at our Osu branch.")
		with self.assertRaises(frappe.ValidationError):
			local_text.send_back(self.product, EN, self.accra, "Look again.")

	def test_words_for_a_place_that_is_no_longer_in_use_ask_nothing(self):
		self.with_a_new_main_text()
		frappe.db.set_value("PIM Place", self.accra, "enabled", 0)
		self.assertEqual(local_text.waiting_for_me(), ([], 0))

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
