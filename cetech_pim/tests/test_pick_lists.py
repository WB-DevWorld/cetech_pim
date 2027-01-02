# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The windows for a category and a kind of product: found, said, and a way on when missing (D83)."""

from types import SimpleNamespace
from unittest.mock import patch

import frappe

from cetech_pim.services import kind_setup, pick_lists, product_kinds, simple
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import make_category, make_family, make_user

LAPTOPS, TELEVISIONS = "328", "404"
NOTE = "frappe.desk.doctype.notification_log.notification_log.enqueue_create_notification"


class TestPickLists(PIMTestCase):
	def setUp(self):
		super().setUp()
		# A site may have these already: they are out of the way until the test is over.
		frappe.db.sql("update `tabPIM Category` set enabled = 0")
		for code in ("costumes", "computers", "televisions_projectors"):
			frappe.db.delete("PIM Product Family", {"name": code})
		self.group = make_category("pl_group", "Zedtronics", is_group=1).name
		self.notebooks = make_category(
			"pl_portable", "Portable machines", self.group, google_category=LAPTOPS
		).name
		self.screens = make_category(
			"pl_screens", "Big screens", self.group, google_category=TELEVISIONS
		).name
		self.pots = make_category("pl_pots", "Zedpots").name
		self.editor = make_user("pl.editor@example.com", "PIM Editor").name
		self.manager = make_user("pl.manager@example.com", "PIM Manager").name

	def found(self, text=None, kind="category"):
		frappe.set_user(self.editor)
		rows = simple.choices(kind, text)
		frappe.set_user("Administrator")
		return [row["value"] for row in rows]

	# ---- finding a category

	def test_a_category_is_found_by_its_name_first_then_by_group_and_googles_words(self):
		self.assertEqual(self.found(), [self.screens, self.notebooks, self.pots])
		self.assertEqual(self.found("machin"), [self.notebooks])
		self.assertEqual(self.found("Laptops"), [self.notebooks])
		self.assertEqual(self.found("zedtronics"), [self.screens, self.notebooks])
		near = make_category("pl_bags", "Laptop covers").name
		self.assertEqual(self.found("laptop"), [near, self.notebooks])
		# The one of that very name stands first, whatever the alphabet says.
		bags = make_category("pl_cases", "Cases for laptops").name
		same = make_category("pl_laptops", "Laptops").name
		self.assertEqual(self.found("laptop"), [same, near, bags, self.notebooks])

	def test_a_word_only_the_ready_made_kinds_know_finds_it_too(self):
		self.assertEqual(self.found("tv"), [self.screens])
		# It comes after what the names say, and a part of a word after a word.
		mounts = make_category("pl_mounts", "TV mounts").name
		cameras = make_category("pl_cctv", "CCTV cameras").name
		self.assertEqual(self.found("tv"), [mounts, cameras, self.screens])
		self.assertEqual(self.found("qwertz"), [])

	def test_googles_top_level_says_too_little_to_find_by(self):
		# "Electronics > Computers > Laptops".
		self.assertEqual(self.found("computers"), [self.notebooks])
		self.assertNotIn(self.pots, self.found("electronics"))

	def test_groups_and_switched_off_ones_are_not_offered(self):
		frappe.db.set_value("PIM Category", self.pots, "enabled", 0)
		self.assertEqual(self.found("zed"), [self.screens, self.notebooks])

	def test_a_list_that_was_cut_says_so_and_one_that_was_not_does_not(self):
		rows = [pick_lists.row(number, f"Row {number}") for number in range(4)]
		self.assertEqual(pick_lists.with_more(rows, 4), rows)
		cut = pick_lists.with_more(rows, 3)
		self.assertEqual([row["value"] for row in cut], [0, 1, 2, ""])
		self.assertTrue(cut[-1]["more"] and cut[-1]["disabled"])
		for number in range(simple.CHOICES_SHOWN + 1):
			frappe.get_doc({"doctype": "Brand", "brand": f"Zedbrand {number:02}"}).insert()
		brands = simple.choices("brand", "Zedbrand")
		self.assertEqual(len(brands), simple.CHOICES_SHOWN + 1)
		self.assertTrue(brands[-1]["more"])
		self.assertFalse(simple.choices("brand", "Zedbrand 0")[-1].get("more"))

	# ---- a category that is offered

	def test_the_name_says_the_category_only_by_what_stands_last(self):
		for name, category, words in (
			("HP EliteBook 840 G8 Laptop", "Laptops", 1),
			("Phone case for iPhone 12, black", "Phone cases", 2),
			("Paint brush 2 inch", "Paint brushes", 0),
			("Set of paint brushes (5)", "Paint brushes", 2),
			("Bicycle pump", "Bicycles", 0),
			("Car battery", "Car batteries", 2),
			("Gas lighter", "Lighters and matches", 1),
			("Steel kettle", "Electric kettles", 0),
		):
			with self.subTest(name=name, category=category):
				self.assertEqual(pick_lists._says(name, category), words)

	def test_a_product_is_offered_what_google_or_its_name_says_and_nothing_when_two_fit(self):
		ask = lambda name, google=None: pick_lists.category_of_its_name(  # noqa: E731
			SimpleNamespace(product_name=name, google_category=google)
		)
		self.assertEqual(ask("HP EliteBook 840", LAPTOPS)[0], self.notebooks)
		self.assertEqual(ask("Steel zedpot")[:2], (self.pots, "Zedpots"))
		self.assertIsNone(ask("Steel kettle"))
		make_category("pl_pots_2", "Zedpots and lids")
		self.assertIsNone(ask("Steel zedpot"))

	def test_the_page_offers_it_and_saves_nothing_by_itself(self):
		make_family("pl_kind", "Zed kind", [])
		name = simple.add_product("Steel zedpot", "pl_kind")["name"]
		page = simple.product(name)
		self.assertEqual((page["primary_category"], page["category_idea"]["value"]), ("", self.pots))

	# ---- kinds of product

	def test_a_ready_made_kind_that_is_not_in_use_here_is_shown_as_that(self):
		frappe.set_user(self.editor)
		rows = {row["value"]: row for row in simple.choices("family", "laptop")}
		self.assertTrue(rows["computers"]["ready"] and rows["computers"]["disabled"])
		self.assertNotIn("computers", [row["value"] for row in simple.choices("family")])
		frappe.set_user(self.manager)
		product_kinds.add_kind("computers")
		frappe.set_user(self.editor)
		rows = {row["value"]: row for row in simple.choices("family", "notebook")}
		self.assertFalse(rows["computers"].get("ready"))

	def test_a_kind_that_was_switched_off_is_not_offered_as_ready_made(self):
		make_family("costumes", "Costumes", [])
		frappe.db.set_value("PIM Product Family", "costumes", "enabled", 0)
		self.assertNotIn("costumes", self.found("costume", "family"))

	# ---- a category that is missing

	def test_a_manager_adds_a_category_once_and_an_editor_asks_for_it(self):
		sent = []
		frappe.set_user(self.editor)
		with self.assertRaises(frappe.PermissionError):
			kind_setup.add_category("Zedlaptops")
		with patch(NOTE, side_effect=lambda users, doc: sent.append((users, doc))):
			answer = kind_setup.ask_manager("Zedlaptops", category=1)
		self.assertIn(frappe.utils.get_fullname(self.manager), answer["asked"])
		self.assertIn("asks for a category in our shops: Zedlaptops", sent[0][1]["subject"])
		self.assertEqual(sent[0][1]["link"], "/desk/pim-category")
		frappe.set_user(self.manager)
		self.assertIn(self.group, [row["value"] for row in kind_setup.category_groups()])
		made = kind_setup.add_category("  Zedlaptops <b>& bags</b> ", self.group)
		self.assertEqual((made["label"], made["added"]), ("Zedlaptops & bags", True))
		self.assertEqual(
			frappe.db.get_value("PIM Category", made["value"], ["parent_pim_category", "enabled"]),
			(self.group, 1),
		)
		again = kind_setup.add_category("zedlaptops & BAGS")
		self.assertEqual((again["value"], again["added"]), (made["value"], False))

	def test_adding_switches_nothing_on_again_and_needs_a_name(self):
		frappe.db.set_value("PIM Category", self.pots, "enabled", 0)
		frappe.set_user(self.manager)
		with self.assertRaises(frappe.ValidationError) as caught:
			kind_setup.add_category("zedpots")
		self.assertIn("switched off", str(caught.exception))
		with self.assertRaises(frappe.ValidationError):
			kind_setup.add_category(" ")
