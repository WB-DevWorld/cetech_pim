# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Which Google category may be chosen (D58): end categories, broader ones with a reason, or none."""

import frappe

from cetech_pim.api import broad_google_categories
from cetech_pim.services import google_categories as google
from cetech_pim.services import google_chooser as chooser
from cetech_pim.services import simple
from cetech_pim.services.ai import prompts
from cetech_pim.tests.base import PIMTestCase, validation_errors
from cetech_pim.tests.factories import make_category
from cetech_pim.tests.test_google_category_products import (
	ANVILS,
	GRINDERS,
	HAMMERS,
	GoogleCategoryCase,
)

HARDWARE = "632"  # At the top of Google's list.
TOOLS = "1167"  # Has categories below it.
DRILLS = "1217"  # Has categories below it.
STOCK_POTS = "663"
REASON = google.REASONS[0]


class RuleCase(GoogleCategoryCase):
	def choose(self, user, product, category=None, reason=None, note=None, none_fits=0):
		self.as_user(
			user.name, google.choose_google_category, product.name, category, reason, note, none_fits
		)
		return self.doc(product)

	def doc(self, product):
		return frappe.get_doc("PIM Product Model", product.name)

	def refused(self, function, *args, **kwargs):
		with self.assertRaises(validation_errors()) as caught:
			function(*args, **kwargs)
		return str(caught.exception)

	def old_parent(self, suffix, **values):
		"""A product given a broad category before the rule: no fit, no reason."""
		product = self.product(suffix)
		frappe.db.set_value(
			"PIM Product Model",
			product.name,
			{"google_category": TOOLS, "google_category_state": "Confirmed", **values},
			update_modified=False,
		)
		return product


class TestWhatMayBeChosen(RuleCase):
	code = "grule"

	def test_an_end_category_is_taken_and_confirmed(self):
		doc = self.choose(self.editor, self.product("exact"), ANVILS, REASON, "not needed")
		self.assertEqual((doc.google_category_state, doc.google_category_fit), ("Confirmed", "Exact"))
		self.assertFalse(doc.google_category_reason or doc.google_category_note)

	def test_a_broader_one_needs_a_reason_and_a_note(self):
		product = self.product("bare")
		said = self.refused(self.choose, self.editor, product, TOOLS)
		self.assertIn("Choose one of the categories below Hardware > Tools", said)
		self.refused(self.choose, self.editor, product, TOOLS, "Because", "A thing")
		self.assertIn("a few words", self.refused(self.choose, self.editor, product, TOOLS, REASON, " "))
		self.refused(self.choose, self.editor, product, TOOLS, REASON, "x" * 201)
		self.assertFalse(self.doc(product).google_category)

	def test_the_top_of_the_list_is_refused_to_everybody(self):
		product = self.product("top")
		for user in (self.editor, self.manager):
			said = self.refused(self.choose, user, product, HARDWARE, REASON, "A thing")
			self.assertIn("at the top of Google's list", said)

	def test_the_form_and_an_import_meet_the_same_rule(self):
		self.refused(self.product, "typed", google_category=TOOLS)
		doc = self.product(
			"typed2", google_category=TOOLS, google_category_reason=REASON, google_category_note="A"
		)
		self.assertEqual(doc.google_category_fit, "Broader")

	def test_an_editor_proposes_and_a_manager_confirms(self):
		product = self.product("pipe", google_category=ANVILS)
		doc = self.choose(self.editor, product, TOOLS, REASON, "A tool for palm nuts")
		self.assertEqual(
			(doc.google_category_state, doc.google_category_fit, doc.google_category_before),
			("Proposed", "Broader", ANVILS),
		)
		self.assertEqual(doc.google_category_proposed_by, self.editor.name)
		with self.assertRaises(frappe.PermissionError):
			self.as_user(self.editor.name, google.confirm_google_category, product.name)
		# Several at once is for the plain ones: a Manager reads each reason.
		many = self.as_user(self.manager.name, google.confirm_google_categories, [product.name])
		self.assertEqual(many["counts"]["left_out"], 1)
		self.as_user(self.manager.name, google.confirm_google_category, product.name)
		doc = self.doc(product)
		self.assertEqual(
			(doc.google_category_state, doc.google_category_confirmed_by), ("Confirmed", self.manager.name)
		)
		self.assertIsNone(google.confirmed_google_category(doc))

	def test_a_manager_decides_at_any_stage_without_touching_the_approval(self):
		product = self.product("approved")
		self.choose(self.editor, product, TOOLS, REASON, "A tool for palm nuts")
		self.set_stage(product.name, "Approved")
		before = self.row(product.name).editorial_revision
		self.as_user(self.manager.name, google.confirm_google_category, product.name)
		row = self.row(product.name)
		self.assertEqual((row.google_category_state, row.editorial_revision), ("Confirmed", before))
		self.assertEqual(self.doc(product).approved_revision, before)

	def test_a_manager_s_own_exception_is_confirmed_and_shows_that_nobody_else_looked(self):
		product = self.product("alone")
		doc = self.choose(self.manager, product, TOOLS, REASON, "A tool for palm nuts")
		self.assertEqual(doc.google_category_state, "Confirmed")
		look = self.as_user(self.manager.name, chooser.exceptions)["look"]
		rows = {row["name"]: row for group in look for row in group["rows"]}
		self.assertTrue(rows[product.name]["alone"])

	def test_sending_back_empties_the_box_and_says_why(self):
		product = self.product("back")
		self.choose(self.editor, product, TOOLS, REASON, "A tool for palm nuts")
		with self.assertRaises(frappe.PermissionError):
			self.as_user(self.editor.name, google.send_back_google_category, product.name, "Try Grinders")
		self.as_user(self.manager.name, google.send_back_google_category, product.name, "Try Grinders")
		doc = self.doc(product)
		self.assertEqual((doc.google_category, doc.google_category_state), (None, "Sent back"))
		self.assertEqual((doc.google_category_note, doc.google_category_before), ("Try Grinders", TOOLS))
		page = self.as_user(self.editor.name, simple.product, product.name)
		self.assertIn("Choose another Google category", [row["text"] for row in page["later"]])
		groups = self.as_user(self.editor.name, simple.home)["groups"]
		self.assertIn("google_back", [group["key"] for group in groups])
		doc = self.choose(self.editor, product, GRINDERS)
		self.assertEqual((doc.google_category_state, doc.google_category_note), ("Confirmed", None))

	def test_no_category_fits_is_an_answer_the_map_does_not_overrule(self):
		cat = make_category("grule_none", "Odd things")
		product = self.product("none", primary_category=cat.name)
		self.refused(self.choose, self.editor, product, none_fits=1)
		doc = self.choose(self.editor, product, note="A ceremonial stool", none_fits=1)
		look = self.as_user(self.manager.name, chooser.exceptions)["look"]
		self.assertEqual(
			[group["title"] for group in look if product.name in [row["name"] for row in group["rows"]]],
			["No category fits"],
		)
		self.assertEqual((doc.google_category, doc.google_category_state), (None, "No category fits"))
		cat.google_category = ANVILS
		cat.save()
		google.propose_missing_from_map()
		doc = self.doc(product)
		self.assertEqual((doc.google_category, doc.google_category_state), (None, "No category fits"))
		doc.product_name = "Another name"
		doc.save()
		self.assertEqual(self.doc(product).google_category_state, "No category fits")

	def test_a_reviewer_and_a_viewer_only_read(self):
		product = self.product("readers")
		for user in (self.reviewer, self.viewer):
			with self.assertRaises(frappe.PermissionError):
				self.choose(user, product, ANVILS)
			with self.assertRaises(frappe.PermissionError):
				self.as_user(user.name, chooser.exceptions)
			self.assertFalse(self.as_user(user.name, simple.product, product.name)["google"]["can_choose"])


class TestWhatWasThereBefore(RuleCase):
	code = "gold"

	def test_an_older_broad_category_is_kept_and_still_sealed_as_it_was(self):
		product = self.old_parent("kept")
		doc = self.doc(product)
		self.assertEqual(google.confirmed_google_category(doc), TOOLS)
		doc.product_name = "Changed name"
		doc.save()
		doc = self.doc(product)
		self.assertEqual((doc.google_category, doc.google_category_state), (TOOLS, "Confirmed"))
		self.assertIn("more exact", chooser.shown(doc)["mark"]["label"])

	def test_loading_the_list_again_touches_no_product(self):
		product = self.old_parent("migrate", editorial_state="Approved")
		frappe.db.set_value("PIM Product Model", product.name, "approved_revision", 1, update_modified=False)
		before = self.doc(product).as_dict()
		# As on a site that had the list before the PIM marked which categories have others below.
		frappe.db.sql("update `tabPIM Google Category` set has_children = 0")
		self.assertTrue(google.ensure_google_categories()["changed"])
		self.assertEqual(frappe.db.count("PIM Google Category", {"has_children": 1}), google.PARENT_COUNT)
		self.assertFalse(google.ensure_google_categories()["changed"])
		self.assertEqual(self.doc(product).as_dict(), before)

	def test_an_older_broad_proposal_cannot_be_confirmed_as_it_is(self):
		product = self.old_parent("proposal", google_category_state="Proposed")
		self.assertIn("say why none", self.refused(google.confirm, product.name))

	def test_the_map_and_the_ai_give_end_categories_only(self):
		self.refused(make_category, "gold_map", "Tools", google_category=TOOLS)
		cat = make_category("gold_map2", "Tools")
		frappe.db.set_value("PIM Category", cat.name, "google_category", TOOLS)
		product = self.product("mapped", primary_category=cat.name)
		google.propose_missing_from_map()
		self.assertFalse(self.doc(product).google_category)
		# The category itself still saves with what it had.
		cat.reload()
		cat.category_name = "Tools and more"
		cat.save()
		said = self.refused(google.propose, product.name, TOOLS, "AI proposal")
		self.assertIn("more exact categories below it", said)

	def test_the_bridge_can_ask_which_are_broad(self):
		self.assertEqual(broad_google_categories([1167, "1169", None, 632]), {1167, 632})
		self.assertEqual(broad_google_categories([]), set())


class TestFindingOne(RuleCase):
	code = "gfind"

	def test_search_offers_end_categories_and_opens_the_others(self):
		found = chooser.search("drills")
		self.assertTrue(found["rows"])
		self.assertFalse(any(row["opens"] for row in found["rows"]))
		self.assertIn("Drill", found["rows"][0]["name"])
		headings = {row["id"]: row for row in found["headings"]}
		self.assertEqual(headings[DRILLS]["count"], 5)

	def test_search_reads_french_with_or_without_accents(self):
		for text in ("enclumes", "Enclume"):
			self.assertEqual(chooser.search(text)["rows"][0]["id"], ANVILS)

	def test_words_google_does_not_have_do_not_empty_the_answer(self):
		found = chooser.search("silverine anvil")
		self.assertTrue(found["loose"])
		self.assertEqual(found["rows"][0]["id"], ANVILS)
		self.assertEqual(chooser.search("zzzz")["rows"], [])
		self.assertEqual(chooser.search("")["rows"], [])

		drill = chooser.search("cordless drill")
		self.assertIn(DRILLS, [row["id"] for row in drill["headings"]])
		self.assertIn("Tools > Drills", drill["rows"][0]["path"])

	def test_every_parent_found_by_its_name_leads_somewhere(self):
		for name in ("Hardware", "Tools", "Hammers", "Grains"):
			found = chooser.search(name)
			self.assertTrue(found["rows"] or found["headings"], name)

	def test_the_list_one_level_at_a_time(self):
		top = chooser.browse()
		self.assertIsNone(top["parent"])
		self.assertEqual(len(top["rows"]), 21)
		self.assertFalse(chooser.browse(HARDWARE)["parent"]["may_be_exception"])
		tools = chooser.browse(TOOLS)
		self.assertTrue(tools["parent"]["may_be_exception"])
		self.assertEqual(tools["parent"]["up"], HARDWARE)
		rows = {row["id"]: row for row in tools["rows"]}
		self.assertTrue(rows[DRILLS]["opens"])
		self.assertFalse(rows[ANVILS]["opens"])

	def test_suggestions_name_where_they_come_from(self):
		cat = make_category("gfind_cat", "Hammers", google_category=HAMMERS)
		self.product("other", primary_category=cat.name, google_category=ANVILS)
		product = self.product("this", primary_category=cat.name)
		rows = self.as_user(self.editor.name, chooser.suggestions, product.name)
		self.assertEqual([row["id"] for row in rows], [HAMMERS, ANVILS])
		self.assertIn("Hammers", rows[0]["from"][0])
		self.assertEqual(rows[1]["examples"], ["Google test other"])

	def test_a_kind_of_many_goods_offers_only_what_the_name_shares_a_word_with(self):
		self.product("pot", google_category=STOCK_POTS)
		product = self.product("bottle")
		ask = lambda name: (  # noqa: E731
			frappe.db.set_value("PIM Product Model", product.name, "product_name", name),
			self.as_user(self.editor.name, chooser.suggestions, product.name),
		)[1]
		[row] = ask("Google test steel water bottle, 1 litre")
		self.assertTrue(row["path"].endswith("> Water Bottles"))
		self.assertEqual(row["from"], ["The product's name says so"])
		self.assertEqual(ask("Google test asanka"), [])
		self.assertIn(STOCK_POTS, [row["id"] for row in ask("Google test big pot for soup")])

	def test_the_ai_is_offered_end_categories_only(self):
		product = self.product("ai")
		frappe.db.set_value("PIM Product Model", product.name, "product_name", "Total Angle Grinder 750W")
		offered = prompts.google_candidates(product.name)
		self.assertIn(GRINDERS, offered)
		self.assertFalse(broad_google_categories(offered))


class TestANewListFromGoogle(PIMTestCase):
	def test_the_comparison_names_what_changes_and_writes_nothing(self):
		google.ensure_google_categories()
		self.assertEqual(
			{key: rows for key, rows in google.compare_google_list().items() if rows},
			{"version": google.TAXONOMY_VERSION},
		)
		# The list as it stands here is made older; the app's own file is then the newer one.
		change = lambda name, **values: frappe.db.set_value("PIM Google Category", name, values)  # noqa: E731
		change(ANVILS, name_en="Anvil", path="Hardware > Tools > Anvil")
		change(TOOLS, has_children=0)
		change(GRINDERS, parent_google_category=HARDWARE)
		frappe.db.delete("PIM Google Category", {"name": HAMMERS})
		frappe.db.bulk_insert(
			"PIM Google Category",
			["name", "google_id", "path", "in_current_list"],
			[["9999999", 9999999, "Gone", 1]],
		)
		found = google.compare_google_list()
		ids = {key: [row["id"] for row in found[key]] for key in found if key not in ("version", "products")}
		self.assertEqual(
			ids,
			{
				"added": [HAMMERS],
				"renamed": [ANVILS],
				"moved": [GRINDERS],
				"withdrawn": ["9999999"],
				"became_parents": [TOOLS],
				"became_ends": [],
			},
		)


class TestOurOwnCategories(RuleCase):
	code = "gown"

	def test_a_group_of_categories_is_not_newly_chosen(self):
		group = make_category("gown_tools", "Our Tools", is_group=1)
		inside = make_category("gown_hammers", "Our Hammers", parent=group.name)
		self.assertIn(
			"Choose one of the categories inside it",
			self.refused(self.product, "a", primary_category=group.name),
		)
		product = self.product("b", primary_category=inside.name)
		doc = self.doc(product)
		doc.append("additional_categories", {"category": group.name})
		self.refused(doc.save)
		# A product that has one from before keeps it.
		frappe.db.set_value("PIM Product Model", product.name, "primary_category", group.name)
		doc = self.doc(product)
		doc.product_name = "Another name"
		doc.save()
		self.assertEqual(self.doc(product).primary_category, group.name)
		self.assertIsNone(simple.usual_category(self.family.name, "Our tools"))
