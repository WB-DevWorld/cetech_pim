# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Words for a shop (D74): the shop first, a copy for another market, search phrases that are
checked, and what a shop of one country is given. Each step as the role that takes it."""

import json

import frappe

from cetech_pim.services import local_text, places, simple
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	ensure_language,
	make_attribute,
	make_family,
	make_group,
	make_instance,
	make_item,
	make_listing,
	make_offer,
	make_sku,
	make_surface,
	make_system,
	make_user,
)
from cetech_pim.tests.test_local_text import make_place

EN = "en-GH"
FR = "fr"
MAIN = "A steel claw hammer with a wooden handle. Drives nails and pulls them out again."
OSU = "Collect it at our Osu branch, where the handle is fitted while you wait."
TEN = "\n".join(f"claw hammer for roofing {number}" for number in range(10))
# What the store app takes from each row today (its `woocommerce/local_words.py` and `medusa/products.py`).
STORE_APP_READS = ("place", "place_name", "kind", "inside", "country", "only_here", "locale", "text")


def as_before(product, sales_surface=None):
	"""`approved_local_texts` as release 0.36.0 had it, to compare with word for word."""
	in_use = {row.name: row for row in places.enabled_places()}
	result = []
	for row in frappe.get_all(
		"PIM Local Text",
		filters={"product_model": product, "enabled": 1, "approved_copy": ["is", "set"]},
		fields=["place", "sales_surface", "locale", "approved_copy", "approved_on"],
	):
		if row.sales_surface and row.sales_surface != sales_surface:
			continue
		place = in_use.get(row.place) if row.place else frappe._dict()
		if place is None or (row.place and row.locale not in place.languages):
			continue
		text = {field: value for field, value in json.loads(row.approved_copy).items() if value}
		result.append(
			{
				"place": place.name or None,
				"place_name": place.place_name or None,
				"kind": place.place_kind.lower() if place else "everywhere",
				"inside": place.parent_place or None,
				"country": str(frappe.db.get_value("Country", place.country, "code") or "").upper()
				if place
				else None,
				"only_here": bool(row.sales_surface),
				"locale": row.locale,
				"text": text,
				"approved_on": str(row.approved_on or ""),
			}
		)
	return sorted(result, key=lambda row: (row["place"] or "", row["locale"], not row["only_here"]))


class WordsCase(PIMTestCase):
	def setUp(self):
		super().setUp()
		ensure_language(EN)
		ensure_language(FR, "Français", enabled=1)
		for country, code in (("Ghana", "gh"), ("Togo", "tg")):
			if not frappe.db.exists("Country", country):
				frappe.get_doc({"doctype": "Country", "country_name": country, "code": code}).insert()
		group = make_group("ws_group", "Words")
		make_attribute("ws_material", "Material", group.name, "Text")
		make_family("ws_tool", "Words Tool", [{"attribute": "ws_material"}])
		self.ghana = make_place("WS Ghana", "Country", country="Ghana").name
		self.accra = make_place("WS Accra", parent=self.ghana, popular_areas="Osu\nMadina").name
		self.kumasi = make_place("WS Kumasi", parent=self.ghana).name
		self.togo = make_place("WS Togo", "Country", country="Togo", languages=(EN, FR)).name
		self.lome = make_place("WS Lomé", parent=self.togo, languages=(EN, FR)).name
		instance = make_instance("ws_store", "Words store", make_system("ws_system", "Words system").name)
		self.one, self.other = (
			make_surface(f"ws_{code}", f"WS Shop {code}", instance.name).name for code in ("a", "b")
		)
		self.editor = make_user("ws.editor@example.test", "PIM Editor").name
		self.reviewer = make_user("ws.reviewer@example.test", "PIM Reviewer").name
		self.manager = make_user("ws.manager@example.test", "PIM Manager").name
		frappe.set_user(self.editor)
		self.product = simple.add_product("WS Claw Hammer", "ws_tool")["name"]
		simple.save(self.product, {"text": {"short_description": MAIN}})

	def write(self, place, locale=EN, shop=None, **boxes):
		frappe.set_user(self.editor)
		return local_text.save(self.product, locale, boxes, place, shop)

	def approved(self, place, locale=EN, shop=None, **boxes):
		self.write(place, locale, shop, **boxes)
		local_text.send(self.product, locale, place, shop)
		frappe.set_user(self.manager)
		page = local_text.approve(self.product, locale, place, shop)
		frappe.set_user(self.editor)
		return page

	def record(self, place, locale=EN, shop=None):
		return local_text._find(self.product, local_text._spot(place, locale, shop), locale)

	def my_work(self, key):
		groups = {group["key"]: group for group in simple.home()["groups"]}
		return groups.get(key, {"count": 0, "rows": []})


class TestSearchPhrases(WordsCase):
	def test_changing_the_phrases_asks_for_a_new_check(self):
		page = self.approved(self.accra, short_description=OSU, search_words=TEN)
		self.assertEqual(page["stage"]["key"], "approved")
		page = self.write(self.accra, search_words=TEN + "\nhammer shop osu")
		self.assertEqual(page["stage"]["key"], "draft")
		# The shops keep what was approved until the new phrases are.
		row = local_text.approved_local_texts(self.product)[0]
		self.assertEqual(len(row["search_words"]), 10)
		self.assertNotIn("hammer shop osu", row["search_words"])
		local_text.send(self.product, EN, self.accra)
		with self.assertRaises(frappe.ValidationError):
			self.write(self.accra, search_words="something else")
		frappe.set_user(self.manager)
		local_text.approve(self.product, EN, self.accra)
		self.assertIn("hammer shop osu", local_text.approved_local_texts(self.product)[0]["search_words"])

	def test_the_shops_get_a_tidy_list_beside_the_text(self):
		typed = "  claw hammer   accra ,Claw Hammer Accra\nroofing hammer price\n\n" + "x" * 81 + ",\nmarteau"
		self.approved(self.accra, title="Hammer, Accra", short_description=OSU, search_words=typed)
		row = local_text.approved_local_texts(self.product)[0]
		self.assertEqual(row["search_words"], ["claw hammer accra", "roofing hammer price", "marteau"])
		# What the store app reads today is as it was: the phrases are not among the boxes.
		self.assertEqual(row["text"], {"title": "Hammer, Accra", "short_description": OSU})
		self.assertEqual(list(row)[-1], "search_words")

	def test_phrases_alone_are_checked_and_reach_the_shop_beside_the_main_words(self):
		"""The words written first for a product are its main words. The phrases typed beside them are the
		shop's, and until now nobody could send them: the page's own button was refused."""
		self.write(None, shop=self.one, search_words=" , ")
		with self.assertRaisesRegex(frappe.ValidationError, "Nothing is written for"):
			local_text.send(self.product, EN, None, self.one)
		page = self.approved(None, shop=self.one, search_words=TEN)
		self.assertEqual(page["stage"]["key"], "approved")
		(row,) = local_text.approved_local_texts(self.product, self.one)
		self.assertEqual((row["text"], len(row["search_words"]), row["only_here"]), ({}, 10, True))
		self.assertEqual(local_text.approved_local_texts(self.product, self.other), [])
		# They stand on no text, so a newer main text asks nobody to read them again.
		frappe.set_user(self.editor)
		simple.save(self.product, {"text": {"short_description": "A hammer for roofs and for floors."}})
		self.assertFalse(local_text.text(self.product, EN, None, self.one)["look_again"])
		row = self.record(None, shop=self.one)
		self.assertFalse(local_text.main_text_changed(row))
		self.approved(None, shop=self.one, title="Hammer for Shop A")
		self.write(None, shop=self.one, title="Hammer for Shop A")
		simple.save(self.product, {"text": {"short_description": "A hammer for walls."}})
		self.assertTrue(local_text.main_text_changed(self.record(None, shop=self.one)))

	def test_at_most_thirty_phrases_of_eighty_characters(self):
		many = ", ".join(f"hammer number {number}" for number in range(40))
		self.assertEqual(len(local_text.phrases(many)), 30)
		self.assertEqual(local_text.phrases("a" * 80 + "\n" + "b" * 81), ["a" * 80])
		self.assertEqual(local_text.phrases(None), [])
		advice = self.write(self.accra, short_description=OSU, search_words=many + "\n" + "b" * 81)["phrases"]
		self.assertEqual(advice["count"], 30)
		self.assertTrue(any("first 30" in line for line in advice["advice"]))
		self.assertTrue(any("at most 80 characters" in line for line in advice["advice"]))

	def test_words_approved_before_the_upgrade_keep_their_approval(self):
		self.approved(self.accra, title="Hammer, Accra", short_description=OSU)
		doc = self.record(self.accra)
		# As release 0.36.0 left it: phrases typed for the writer, and a copy that never held them.
		old_copy = {field: doc.get(field) or "" for field in local_text.FIELDS}
		doc.db_set({"search_words": "hammer accra\nosu hammer", "approved_copy": json.dumps(old_copy)})
		before = json.dumps(as_before(self.product))
		rows = local_text.approved_local_texts(self.product)
		self.assertEqual(rows[0]["search_words"], [])
		self.assertEqual(
			json.dumps([{k: v for k, v in row.items() if k != "search_words"} for row in rows]), before
		)
		# Saving it again with nothing changed asks for nothing.
		page = self.write(self.accra, title="Hammer, Accra", search_words="hammer accra\nosu hammer")
		self.assertEqual(page["stage"]["key"], "approved")
		doc = self.record(self.accra)
		doc.enabled = 1
		doc.save()
		self.assertEqual(doc.check_state, "Approved")
		# The first change of the phrases does.
		self.assertEqual(self.write(self.accra, search_words="hammer accra")["stage"]["key"], "draft")
		self.assertEqual(json.dumps(as_before(self.product)), before)

	def test_fewer_than_ten_is_advice_and_stops_nothing(self):
		page = self.write(self.accra, short_description=OSU, search_words="osu hammer, roofing hammer")
		self.assertEqual((page["phrases"]["count"], page["phrases"]["fewest"]), (2, 10))
		self.assertIn(
			"Add at least 10 search phrases people in WS Accra would type.", page["phrases"]["advice"]
		)
		mine = self.my_work("local_phrases")
		self.assertEqual((mine["count"], mine["rows"][0]["words_for"]["place"]), (1, self.accra))
		frappe.set_user(self.manager)
		self.assertEqual(self.my_work("local_phrases")["count"], 0)
		frappe.set_user(self.editor)
		self.assertEqual(local_text.send(self.product, EN, self.accra)["stage"]["key"], "check")
		self.assertEqual(self.my_work("local_phrases")["count"], 0)
		frappe.set_user(self.manager)
		page = local_text.text(self.product, EN, self.accra)
		self.assertEqual(page["phrases"]["sent"], ["osu hammer", "roofing hammer"])
		self.assertEqual(local_text.approve(self.product, EN, self.accra)["stage"]["key"], "approved")

	def test_ten_phrases_need_no_advice(self):
		page = self.write(self.accra, short_description=OSU, search_words=TEN)
		self.assertEqual(page["phrases"]["advice"], [])
		self.assertEqual(self.my_work("local_phrases")["count"], 0)

	def test_a_shop_without_a_place_is_asked_for_its_customers_phrases(self):
		page = self.write(None, shop=self.one, short_description=OSU)
		self.assertIn(
			"Add at least 10 search phrases customers of WS Shop a would type.", page["phrases"]["advice"]
		)
		self.assertIsNone(local_text.text(self.product, FR)["phrases"])

	def test_only_a_place_or_only_the_products_name_is_advised_against(self):
		typed = TEN + "\nWS Accra\nosu, ws accra\nws claw hammer\nhammer in WS Accra"
		advice = self.write(self.accra, short_description=OSU, search_words=typed)["phrases"]["advice"]
		self.assertEqual(len(advice), 2)
		self.assertIn("“WS Accra” is only the name of a place", advice[0])
		self.assertIn("“ws claw hammer” is only the product's own name", advice[1])

	def test_a_reviewer_reads_the_phrases_and_does_not_change_them(self):
		self.write(self.accra, short_description=OSU, search_words="osu hammer")
		frappe.set_user(self.reviewer)
		page = local_text.text(self.product, EN, self.accra)
		self.assertEqual((page["can_edit"], page["phrases"]["sent"]), (False, ["osu hammer"]))
		with self.assertRaises(frappe.PermissionError):
			local_text.save(self.product, EN, {"search_words": "mine"}, self.accra)
		frappe.set_user(self.manager)
		page = local_text.save(self.product, EN, {"search_words": "osu hammer\nmadina hammer"}, self.accra)
		self.assertEqual(page["phrases"]["count"], 2)


class TestCopies(WordsCase):
	def copy(self, to_place=None, to_locale=EN, to_shop=None, place=None, locale=EN, shop=None):
		return local_text.copy(self.product, locale, to_locale, place, shop, to_place, to_shop)

	def test_a_copy_for_another_shop_is_a_draft_of_its_own(self):
		self.approved(
			self.accra, shop=self.one, title="Hammer, Accra", short_description=OSU, search_words=TEN
		)
		page = self.copy(self.accra, to_shop=self.other, place=self.accra, shop=self.one)
		self.assertTrue(page["copied"])
		self.assertEqual(
			(page["stage"]["key"], page["shop"], page["place"]), ("draft", self.other, self.accra)
		)
		self.assertEqual(page["boxes"]["title"], "Hammer, Accra")
		self.assertEqual(page["boxes"]["short_description"], OSU)
		self.assertEqual(page["phrases"]["count"], 10)
		self.assertIn(
			"Copied from WS Ghana, WS Accra, WS Shop a, English and still the same", page["copy_note"]
		)
		# Nothing of the source moved, and each is changed without the other.
		self.assertEqual(self.record(self.accra, shop=self.one).check_state, "Approved")
		self.write(self.accra, shop=self.other, short_description="Brought to your door from our warehouse.")
		self.assertEqual(self.record(self.accra, shop=self.one).short_description, OSU)
		self.write(self.accra, shop=self.one, title="Changed in the first shop")
		copy = self.record(self.accra, shop=self.other)
		self.assertEqual(copy.title, "Hammer, Accra")
		self.assertEqual(local_text.text(self.product, EN, self.accra, self.other)["copy_note"], "")
		# Only the first shop has approved words, and only for itself.
		self.assertEqual(local_text.approved_local_texts(self.product, self.other), [])

	def test_the_same_words_as_another_shop_are_warned_about_and_never_refused(self):
		"""Found by walking two shops of one product: a copy was sent word for word for the second
		shop and the page said nothing. The owner's brief: strongly warn before sharing identical copy."""
		self.approved(
			self.accra, shop=self.one, title="Hammer, Accra", short_description=OSU, search_words=TEN
		)
		page = self.copy(self.accra, to_shop=self.other, place=self.accra, shop=self.one)
		same = page["same_as"]
		self.assertEqual(same["boxes"], "the short description")
		self.assertIn("WS Shop a", same["shop"])
		self.assertIn("WS Accra", same["shop"])
		self.assertEqual(same["for"], "WS Shop b")
		# It needs no switch: PIM Settings' advice on shops without words of their own is off here.
		self.assertFalse(local_text.advises_on_shared_words())
		# The first shop's words are approved: nothing is said there, and nothing there is sent.
		self.assertIsNone(local_text.text(self.product, EN, self.accra, self.one)["same_as"])
		# A warning: the words can be sent as they are.
		sent = local_text.send(self.product, EN, self.accra, self.other)
		self.assertEqual(sent["stage"]["key"], "check")
		self.assertIsNone(sent["same_as"])

	def test_words_of_its_own_end_the_warning(self):
		self.write(self.accra, shop=self.one, short_description=OSU)
		page = self.write(self.accra, shop=self.other, short_description=OSU)
		self.assertTrue(page["same_as"])
		# The other shop's draft is warned about too: either of the two can be the one to change.
		self.assertTrue(local_text.text(self.product, EN, self.accra, self.one)["same_as"])
		page = self.write(
			self.accra, shop=self.other, short_description="Brought to your door from our warehouse."
		)
		self.assertIsNone(page["same_as"])
		self.assertIsNone(local_text.text(self.product, EN, self.accra, self.one)["same_as"])
		# Words for every shop are no other shop's words.
		self.assertIsNone(self.write(self.accra, short_description=OSU)["same_as"])

	def test_a_title_alone_is_a_name_but_a_title_with_the_same_phrases_is_a_copy(self):
		"""The walk's copy had no description at all: a title and ten search phrases, word for word."""
		self.write(self.accra, shop=self.one, title="Claw hammer 16 oz")
		page = self.write(self.accra, shop=self.other, title="Claw hammer 16 oz")
		self.assertIsNone(page["same_as"])
		self.write(self.accra, shop=self.one, search_words=TEN)
		same = self.write(self.accra, shop=self.other, search_words=TEN)["same_as"]
		self.assertEqual(same["boxes"], "the title, the search phrases")
		# One phrase of its own, or a title of its own, and it is no copy any more.
		own = TEN + "\nhammer for roofing sheets in tema"
		self.assertIsNone(self.write(self.accra, shop=self.other, search_words=own)["same_as"])
		self.write(self.accra, shop=self.other, search_words=TEN)
		self.assertIsNone(
			self.write(self.accra, shop=self.other, title="Claw hammer for site work")["same_as"]
		)

	def test_nothing_is_copied_onto_words_that_are_there(self):
		self.write(self.accra, shop=self.one, short_description=OSU)
		self.write(self.accra, shop=self.other, short_description="Brought to your door.")
		page = self.copy(self.accra, to_shop=self.other, place=self.accra, shop=self.one)
		self.assertFalse(page["copied"])
		self.assertEqual(page["boxes"]["short_description"], "Brought to your door.")
		self.assertEqual(frappe.db.count("PIM Local Text", {"product_model": self.product}), 2)
		with self.assertRaises(frappe.ValidationError):
			self.copy(self.accra, to_shop=self.one, place=self.accra, shop=self.one)
		with self.assertRaises(frappe.ValidationError):
			self.copy(place=self.accra, shop=self.one)
		with self.assertRaises(frappe.ValidationError):
			self.copy(self.kumasi, place=self.ghana)

	def test_a_copy_into_another_language_waits_for_its_translation(self):
		self.write(self.togo, title="Claw hammer", short_description=OSU, search_words=TEN)
		page = self.copy(self.togo, FR, place=self.togo)
		self.assertIn("still to be translated into French: the short description", page["copy_note"])
		self.assertTrue(any("were copied from" in line for line in page["phrases"]["advice"]))
		with self.assertRaises(frappe.ValidationError) as caught:
			local_text.send(self.product, FR, self.togo)
		self.assertIn("still reads as it was copied from WS Togo, English", str(caught.exception))
		self.assertIn("Write it in French", str(caught.exception))
		# The title may be a name that is the same in both languages; the sentences are translated.
		french = "Retirez-le à notre agence, où le manche est monté pendant que vous attendez."
		page = self.write(self.togo, FR, short_description=french, search_words="marteau de charpentier")
		self.assertEqual(page["copy_note"], "")
		self.assertEqual(local_text.send(self.product, FR, self.togo)["stage"]["key"], "check")
		self.assertEqual(self.record(self.togo).short_description, OSU)

	def test_english_for_another_country_is_no_translation(self):
		self.write(self.accra, shop=self.one, short_description=OSU)
		page = self.copy(self.lome, to_shop=self.other, place=self.accra, shop=self.one)
		self.assertIn("still the same: the short description. Change what is different", page["copy_note"])
		self.assertEqual(local_text.send(self.product, EN, self.lome, self.other)["stage"]["key"], "check")

	def test_the_same_page_for_two_towns_of_one_shop_is_still_refused(self):
		self.write(self.accra, short_description="Carpenters in WS Accra choose it for its spare handle.")
		self.copy(self.kumasi, place=self.accra)
		with self.assertRaises(frappe.ValidationError) as caught:
			local_text.send(self.product, EN, self.kumasi)
		message = str(caught.exception)
		self.assertIn("says the same as the text for WS Accra", message)
		self.assertIn("Write what is different for customers in WS Kumasi, or empty the box", message)

	def test_the_main_text_is_copied_and_then_has_to_say_something_of_its_own(self):
		page = self.copy(to_shop=self.one)
		self.assertTrue(page["copied"])
		self.assertEqual(page["boxes"]["short_description"], MAIN)
		self.assertIn("Copied from the main text, English", page["copy_note"])
		with self.assertRaises(frappe.ValidationError):
			local_text.send(self.product, EN, None, self.one)
		self.assertTrue(simple.product(self.product)["words"]["can_copy"])
		self.assertEqual(simple.product(self.product)["words"]["main_locale"], EN)

	def test_an_editor_and_a_manager_copy_and_a_reviewer_does_not(self):
		self.write(self.accra, short_description=OSU)
		self.assertTrue(local_text.text(self.product, EN, self.accra)["can_copy"])
		frappe.set_user(self.reviewer)
		self.assertFalse(local_text.text(self.product, EN, self.accra)["can_copy"])
		self.assertFalse(simple.product(self.product)["words"]["can_copy"])
		with self.assertRaises(frappe.PermissionError):
			self.copy(self.kumasi, place=self.accra)
		frappe.set_user(self.manager)
		self.assertTrue(self.copy(self.accra, to_shop=self.one, place=self.accra)["copied"])

	def test_what_a_copy_came_from_is_not_changed_from_the_form(self):
		self.write(self.togo, short_description=OSU)
		self.copy(self.togo, FR, place=self.togo)
		doc = self.record(self.togo, FR)
		doc.copied_from = None
		doc.save()
		self.assertTrue(self.record(self.togo, FR).copied_from)
		with self.assertRaises(frappe.ValidationError):
			local_text.send(self.product, FR, self.togo)


class TestTheShopFirst(WordsCase):
	def rows(self, shop=None):
		"""The picker's rows for the places of this test; a site may have others switched on."""
		mine = {"", self.ghana, self.accra, self.kumasi, self.togo, self.lome}
		return [
			(row["place"], row["locale"], row["label"])
			for row in local_text.choices(self.product, shop)["rows"]
			if row["place"] in mine
		]

	def shops(self, key):
		answer = local_text.choices(self.product)["shops"]
		return {row["value"]: row[key] for row in answer if row["value"] in (self.one, self.other)}

	def test_a_shop_that_says_nothing_is_offered_as_before(self):
		answer = local_text.choices(self.product, self.one)
		self.assertEqual(answer["start"], {})
		self.assertEqual(
			self.rows(self.one),
			[
				("", EN, "Everywhere, English"),
				("", FR, "Everywhere, French"),
				(self.ghana, EN, "WS Ghana, English"),
				(self.accra, EN, "WS Ghana, WS Accra, English"),
				(self.kumasi, EN, "WS Ghana, WS Kumasi, English"),
				(self.togo, EN, "WS Togo, English"),
				(self.togo, FR, "WS Togo, French"),
				(self.lome, EN, "WS Togo, WS Lomé, English"),
				(self.lome, FR, "WS Togo, WS Lomé, French"),
			],
		)
		self.assertEqual(self.shops("hint"), {self.one: "", self.other: ""})
		# The main words are written in English only: that is what this shop shows until it has its own.
		said = {(row["place"], row["locale"]): row["stage"]["label"] for row in answer["rows"]}
		self.assertEqual(said[("", EN)], "Shows the product's main words")
		self.assertEqual(said[(self.ghana, EN)], "Shows the product's main words")
		self.assertEqual(said[("", FR)], "Not written")
		self.assertEqual({row["stage"]["key"] for row in answer["rows"]}, {"none"})

	def test_a_manager_says_where_a_shops_words_start(self):
		frappe.set_user(self.manager)
		before = self.rows(self.other)
		shop = frappe.get_doc("PIM Sales Surface", self.other)
		shop.update({"sells_in_country": "Togo", "shop_language": FR})
		shop.save()
		answer = local_text.choices(self.product, self.other)
		self.assertEqual(answer["start"], {"country": "Togo", "locale": FR, "label": "Togo, French"})
		# The rows are the same ones; the start only says which to offer first.
		self.assertEqual(self.rows(self.other), before)
		togo = [
			row for row in answer["rows"] if row["place"] in (self.togo, self.lome) and row["locale"] == FR
		]
		self.assertEqual({row["country"] for row in togo}, {"Togo"})
		self.assertEqual([row["place"] for row in togo], [self.togo, self.lome])
		self.assertEqual([row["hint"] for row in togo], ["The whole country", ""])
		self.assertEqual(self.shops("hint"), {self.one: "", self.other: "Togo, French"})
		self.assertEqual(local_text.choices(self.product, self.one)["start"], {})

	def test_an_editor_does_not_say_where_a_shops_words_start(self):
		shop = frappe.get_doc("PIM Sales Surface", self.one)
		shop.sells_in_country = "Ghana"
		with self.assertRaises(frappe.PermissionError):
			shop.save()
		frappe.set_user(self.manager)
		ensure_language("pt", "Português", enabled=0)
		shop = frappe.get_doc("PIM Sales Surface", self.one)
		shop.shop_language = "pt"
		with self.assertRaises(frappe.ValidationError):
			shop.save()

	def test_words_for_every_shop_are_counted_apart(self):
		self.write(self.accra, short_description=OSU)
		self.write(self.accra, shop=self.one, short_description="Brought to your door.")
		answer = local_text.choices(self.product)
		self.assertEqual(answer["every_shop"], 1)
		self.assertEqual(self.shops("written"), {self.one: 1, self.other: 0})


class TestSharedWords(WordsCase):
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		self.instance = frappe.db.get_value("PIM Sales Surface", self.one, "external_instance")
		sku = make_sku(self.product, make_item("WS-ITEM", item_name="WS Claw Hammer").name)
		self.offer = make_offer("ws-each", sku.name, "Each", quantity=1).name
		frappe.set_user(self.editor)

	def listed_in(self, *shops):
		frappe.set_user("Administrator")
		for shop in shops:
			make_listing(self.offer, shop)
		frappe.set_user(self.editor)

	def advise(self, on=1):
		frappe.db.set_single_value("PIM Settings", "advise_shared_words", on)

	def shared(self):
		return [row["label"] for row in simple.product(self.product)["words"]["shared"]]

	def test_while_the_advice_is_off_nothing_is_said(self):
		self.listed_in(self.one, self.other)
		self.assertEqual(frappe.db.get_single_value("PIM Settings", "advise_shared_words"), 0)
		self.assertEqual(self.shared(), [])
		self.assertEqual(self.my_work("local_shared")["count"], 0)
		page = self.write(self.accra, short_description=OSU)
		self.assertEqual(page["ask_before_send"], "")
		self.assertEqual(local_text.send(self.product, EN, self.accra)["stage"]["key"], "check")

	def test_each_shop_without_words_of_its_own_is_named(self):
		self.listed_in(self.one, self.other)
		self.advise()
		self.assertEqual(self.shared(), ["WS Shop a", "WS Shop b"])
		mine = self.my_work("local_shared")
		self.assertEqual(
			(mine["count"], mine["rows"][0]["name"], mine["rows"][0]["part"]), (1, self.product, "words")
		)
		# Words for every shop are not a shop's own.
		self.write(self.accra, short_description=OSU)
		self.assertEqual(self.shared(), ["WS Shop a", "WS Shop b"])
		self.write(self.accra, shop=self.one, short_description="Brought to your door in a day.")
		self.assertEqual(self.shared(), ["WS Shop b"])
		self.assertEqual(self.my_work("local_shared")["count"], 1)
		self.write(None, shop=self.other, short_description="Sold by the box of ten.")
		self.assertEqual(self.shared(), [])
		self.assertEqual(self.my_work("local_shared")["count"], 0)

	def test_a_product_in_one_shop_or_at_a_till_is_not_talked_about(self):
		self.advise()
		self.listed_in(self.one)
		self.assertEqual(self.shared(), [])
		frappe.set_user("Administrator")
		till = make_surface("ws_till", "WS Till", self.instance, surface_kind="POS").name
		self.listed_in(till)
		self.assertEqual(self.shared(), [])
		self.assertEqual(self.my_work("local_shared")["count"], 0)

	def test_sending_words_for_every_shop_asks_and_refuses_nothing(self):
		self.advise()
		page = self.write(self.accra, short_description=OSU)
		self.assertIn("Each shop does better with its own words.", page["ask_before_send"])
		own = self.write(self.accra, shop=self.one, short_description="Brought to your door in a day.")
		self.assertEqual(own["ask_before_send"], "")
		self.assertEqual(local_text.send(self.product, EN, self.accra)["stage"]["key"], "check")
		# Once sent there is nothing left to ask about.
		self.assertEqual(local_text.text(self.product, EN, self.accra)["ask_before_send"], "")

	def test_the_advice_is_for_whoever_writes_words(self):
		self.listed_in(self.one, self.other)
		self.advise()
		frappe.set_user(self.reviewer)
		self.assertEqual(self.shared(), [])
		self.assertEqual(self.my_work("local_shared")["count"], 0)
		frappe.set_user(self.manager)
		self.assertEqual(self.shared(), ["WS Shop a", "WS Shop b"])
		self.assertEqual(self.my_work("local_shared")["count"], 1)


class TestWordsOfAnotherCountry(WordsCase):
	def setUp(self):
		super().setUp()
		self.approved(self.ghana, title="Hammer for Ghana", search_words=TEN)
		self.approved(self.accra, short_description=OSU)
		self.approved(self.togo, short_description="Sent from Lomé to every town within three days.")
		self.approved(self.lome, FR, title="Marteau de charpentier")
		self.approved(None, shop=self.one, short_description="Sold by the box of ten in this shop.")
		self.approved(self.togo, shop=self.other, title="Hammer for the other shop")

	def places_for(self, shop, country):
		return [row["place"] for row in local_text.approved_local_texts(self.product, shop, country)]

	def test_a_shop_of_one_country_is_not_given_anothers_words(self):
		everything = [None, self.ghana, self.accra, self.togo, self.lome]
		self.assertEqual(self.places_for(self.one, None), everything)
		for togo in ("Togo", "tg", "TG"):
			self.assertEqual(self.places_for(self.one, togo), [None, self.togo, self.lome])
		self.assertEqual(self.places_for(self.one, "Ghana"), [None, self.ghana, self.accra])
		# The shop's own words for a place of another country stay out as well.
		self.assertEqual(self.places_for(self.other, "Ghana"), [self.ghana, self.accra])
		self.assertEqual(self.places_for(self.other, "Togo"), [self.togo, self.togo, self.lome])
		# A country nobody knows gets no words for any place.
		self.assertEqual(self.places_for(self.one, "Atlantis"), [None])
		self.assertEqual(self.places_for(None, "Atlantis"), [])

	def test_without_a_country_the_answer_is_as_it_was(self):
		ghana = local_text.approved_local_texts(self.product)[0]
		self.assertEqual((ghana["text"], len(ghana["search_words"])), ({"title": "Hammer for Ghana"}, 10))
		# Every approved copy as release 0.36.0 stored it: the boxes, and no phrases.
		for name, held in frappe.get_all(
			"PIM Local Text",
			filters={"product_model": self.product},
			fields=["name", "approved_copy"],
			as_list=True,
		):
			old = {field: json.loads(held)[field] for field in local_text.FIELDS}
			frappe.db.set_value("PIM Local Text", name, "approved_copy", json.dumps(old, ensure_ascii=False))
		for shop in (None, self.one, self.other):
			before = as_before(self.product, shop)
			now = local_text.approved_local_texts(self.product, shop)
			for nothing in (None, ""):
				again = local_text.approved_local_texts(self.product, shop, nothing)
				self.assertEqual(json.dumps(now), json.dumps(again))
			# Byte for byte what release 0.36.0 gave, with the one new key at the end of each row.
			self.assertTrue(all(list(row)[-1] == "search_words" and row["search_words"] == [] for row in now))
			without = [{key: value for key, value in row.items() if key != "search_words"} for row in now]
			self.assertEqual(json.dumps(without, ensure_ascii=False), json.dumps(before, ensure_ascii=False))
			taken = [{field: row[field] for field in STORE_APP_READS} for row in now]
			self.assertEqual(taken, [{field: row[field] for field in STORE_APP_READS} for row in before])
		self.assertEqual(len(as_before(self.product, self.one)), 5)

	def test_the_other_app_takes_it_from_the_public_surface(self):
		from cetech_pim import api

		rows = api.approved_local_texts(self.product, self.one, country="GH")
		self.assertEqual([row["country"] for row in rows], [None, "GH", "GH"])
