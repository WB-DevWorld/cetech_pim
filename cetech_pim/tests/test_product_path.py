# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""A product's page in four steps and a review (D81), each time as the role that works there.

What is kept is only how far a person has taken a product. It opens the page at the right step and
is shown in the lists. It refuses nothing and satisfies no rule of the review: these tests say so.
With it: the shops a product can be prepared for, each with its own texts, and what the store app
says about delivery at a shop, which the PIM only passes on.
"""

import re
from unittest.mock import patch

import frappe
from frappe.utils import now_datetime

from cetech_pim.services import local_text, places, product_path, simple
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	ensure_language,
	make_attribute,
	make_category,
	make_family,
	make_group,
	make_instance,
	make_item,
	make_media_asset,
	make_private_file,
	make_product_media,
	make_surface,
	make_system,
	make_user,
)
from cetech_pim.tests.test_local_text import make_place

EN = "en-GH"
PRODUCT = "PIM Product Model"
HERE = "cetech_pim.tests.test_product_path."
# The names the owner fixed for the steps, in his order. The review has no number.
TITLES = [
	(1, "Check photos and documents"),
	(2, "Set up the product for sale"),
	(3, "Prepare a shop and market"),
	(4, "Choose and check pictures"),
	(0, "Review and publish"),
]
ASKED = []
# What a store app that takes a country was told: (product, shop, country).
TOLD = []


def answers(product, surface):
	"""A store app's answer about delivery, with a key the PIM does not know."""
	ASKED.append((product, surface))
	return {
		"state": "ready",
		"title": "Delivery is set up",
		"lines": ["Ghana: delivered in two days."],
		"holds": False,
		"who": "",
		"fix": None,
		"shop": "A shop",
		"wish": None,
		"change_wish": None,
		"new_key": 1,
	}


def answers_for_a_country(product, surface, country=None):
	"""A store app that can be told the country, and says which one it answered for."""
	TOLD.append((product, surface, country))
	return {**answers(product, surface), "country": country} if country else answers(product, surface)


def knows_no_such_country(product, surface, country=None):
	"""A store app that takes a country and could not place this one: its answer is for the shop."""
	TOLD.append((product, surface, country))
	return answers(product, surface)


def takes_whatever_comes(**asked):
	TOLD.append((asked.get("product"), asked.get("surface"), asked.get("country")))
	return {**answers(asked["product"], asked["surface"]), "country": asked.get("country")}


def says_nothing(product, surface):
	return None


def fails(product, surface):
	raise ValueError("no connection")


def only(hook, paths):
	"""`frappe.get_hooks` that answers one hook with `paths` and every other as the site does."""
	original = frappe.get_hooks

	def hooks(name=None, *args, **kwargs):
		if name == hook:
			return [HERE + path for path in paths]
		return original(name, *args, **kwargs)

	return patch("frappe.get_hooks", side_effect=hooks)


class PathCase(PIMTestCase):
	def setUp(self):
		super().setUp()
		ensure_language(EN)
		group = make_group("pp_group", "Path")
		make_attribute("pp_material", "Material", group.name, "Text")
		make_family("pp_tool", "Path Tool", [{"attribute": "pp_material", "required": 1}])
		self.category = make_category("pp_cat", "Path Tools").name
		self.items = [make_item(f"PP-ITEM-{number}").name for number in range(2)]
		self.editor = make_user("pp.editor@example.test", "PIM Editor").name
		self.reviewer = make_user("pp.reviewer@example.test", "PIM Reviewer").name
		self.manager = make_user("pp.manager@example.test", "PIM Manager").name
		self.viewer = make_user("pp.viewer@example.test", "PIM Viewer").name
		# A login of the same company that has no role in the PIM.
		self.outsider = make_user("pp.sales@example.test", "Sales User").name
		frappe.db.set_single_value("PIM Settings", product_path.SWITCH, 0)
		frappe.set_user(self.editor)

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def added(self, name="Path hammer"):
		return simple.add_product(name, "pp_tool")["name"]

	def filled(self, name="Path hammer"):
		"""A product with everything the review asks for, entered on the page by an Editor."""
		made = self.added(name)
		simple.save(
			made,
			{
				"product": {"primary_category": self.category},
				"text": {"short_description": "A hammer.", "long_description": "One.\nTwo."},
				"details": {"pp_material": "Steel"},
			},
		)
		frappe.set_user("Administrator")
		code = re.sub(r"\W+", "_", made.lower())
		asset = make_media_asset(f"pp_{code}", name, file=make_private_file(f"pp-{code}.png").name)
		make_product_media(made, asset.name, "primary_image")
		frappe.set_user(self.editor)
		return made

	def stored(self, name):
		return frappe.db.get_value(PRODUCT, name, product_path.FIELD)

	def record(self, name):
		"""Everything on the product's record except the step itself."""
		row = frappe.get_doc(PRODUCT, name).as_dict()
		row.pop(product_path.FIELD, None)
		return row


class TestHowFarAProductIs(PathCase):
	def test_where_nothing_is_stored_the_records_say_it(self):
		when = now_datetime()
		self.assertEqual(product_path.reached({}), "source")
		self.assertEqual(product_path.reached({"editorial_state": "Draft"}), "source")
		self.assertEqual(product_path.reached({"editorial_state": "Enrichment"}), "source")
		self.assertEqual(product_path.reached({"details_done_on": when}), "words")
		# Sent for checking once, before there were steps: what is left stands at the review.
		self.assertEqual(product_path.reached({"submitted_by": self.editor}), "publish")
		self.assertEqual(
			product_path.reached({"submitted_by": self.editor, "details_done_on": when}), "publish"
		)

	def test_a_product_being_checked_or_approved_is_at_the_review_whatever_was_stored(self):
		for state in ("Ready for Review", "Reviewed", "Approved", "Archived"):
			with self.subTest(state=state):
				self.assertEqual(
					product_path.reached({"editorial_state": state, "path_step": "Step 2"}), "publish"
				)

	def test_a_stored_step_is_kept(self):
		for stored, key in zip(product_path.STORED, product_path.STEPS, strict=True):
			with self.subTest(stored=stored):
				self.assertEqual(product_path.reached({"path_step": stored}), key)
				self.assertEqual(product_path.stored(key), stored)
		# General details that were pressed are never behind Step 3, and nothing is taken back.
		when = now_datetime()
		self.assertEqual(product_path.reached({"path_step": "Step 1", "details_done_on": when}), "words")
		self.assertEqual(product_path.reached({"path_step": "Step 4", "details_done_on": when}), "pictures")
		# A value nobody stores is read as nothing.
		self.assertEqual(product_path.reached({"path_step": "Somewhere"}), "source")

	def test_a_new_product_opens_at_step_1_with_the_steps_named_as_the_owner_named_them(self):
		name = self.added()
		path = simple.product(name)["path"]
		self.assertEqual(path["at"], "source")
		self.assertEqual([(row["number"], row["title"]) for row in path["steps"]], TITLES)
		self.assertEqual([row["key"] for row in path["steps"]], list(product_path.STEPS))
		self.assertEqual({row["of"] for row in path["steps"]}, {4})
		self.assertFalse(self.stored(name))

	def test_general_details_pressed_open_the_page_at_step_3(self):
		name = self.added()
		frappe.db.set_value(PRODUCT, name, "details_done_on", now_datetime(), update_modified=False)
		self.assertEqual(simple.product(name)["path"]["at"], "words")

	def test_noting_a_step_never_goes_back_and_is_no_change_to_the_product(self):
		name = self.added()
		before = frappe.db.get_value(PRODUCT, name, "modified")
		self.assertEqual(product_path.at_least(name, "pictures"), "pictures")
		self.assertEqual(self.stored(name), "Step 4")
		self.assertEqual(product_path.at_least(name, "general"), "pictures")
		self.assertEqual(self.stored(name), "Step 4")
		self.assertEqual(product_path.at_least(name, "pictures"), "pictures")
		# Somebody else who has the page open gets no clash from it.
		self.assertEqual(frappe.db.get_value(PRODUCT, name, "modified"), before)
		self.assertIsNone(product_path.at_least("PIM-PM-NO-SUCH", "words"))


class TestGoingOn(PathCase):
	def test_an_editor_goes_on_and_nothing_else_on_the_product_changes(self):
		name = self.added()
		before = self.record(name)
		skus = frappe.db.count("PIM Company SKU")
		self.assertEqual(product_path.go_on(name, "general"), {"at": "general"})
		self.assertEqual(self.stored(name), "Step 2")
		self.assertEqual(product_path.go_on(name, "words"), {"at": "words"})
		self.assertEqual(self.stored(name), "Step 3")
		# Going back on the page stores nothing: the product stays as far as it was taken.
		self.assertEqual(product_path.go_on(name, "source"), {"at": "words"})
		self.assertEqual(self.stored(name), "Step 3")
		# A step is no press: general details are not done by it, no code is given, no state moves.
		self.assertEqual(self.record(name), before)
		self.assertIsNone(frappe.db.get_value(PRODUCT, name, "details_done_on"))
		self.assertEqual(frappe.db.count("PIM Company SKU"), skus)

	def test_a_remembered_step_satisfies_no_rule_of_the_review(self):
		name = self.added()
		left = simple.product(name)["left"]
		self.assertTrue(left)
		self.assertEqual(product_path.go_on(name, "publish"), {"at": "publish"})
		page = simple.product(name)
		self.assertEqual(page["path"]["at"], "publish")
		self.assertEqual(page["left"], left)
		with self.assertRaises(frappe.ValidationError):
			simple.send_for_check(name)
		self.assertEqual(frappe.db.get_value(PRODUCT, name, "editorial_state"), "Draft")

	def test_a_step_that_is_no_step_is_refused(self):
		name = self.added()
		for step in ("nowhere", "", "Step 2", "stage"):
			with self.subTest(step=step), self.assertRaises(frappe.ValidationError):
				product_path.go_on(name, step)
		self.assertFalse(self.stored(name))

	def test_only_who_may_change_the_product_moves_its_step(self):
		name = self.added()
		# A Reviewer's login may write the record, to take the review's own steps, but edits no product.
		for user in (self.viewer, self.reviewer, self.outsider):
			frappe.set_user(user)
			with self.subTest(user=user), self.assertRaises(frappe.PermissionError):
				product_path.go_on(name, "general")
		frappe.set_user(self.manager)
		self.assertEqual(product_path.go_on(name, "general"), {"at": "general"})
		self.assertEqual(self.stored(name), "Step 2")

	def test_a_product_that_is_being_checked_does_not_move(self):
		name = self.filled()
		simple.send_for_check(name)
		self.assertEqual(frappe.db.get_value(PRODUCT, name, "editorial_state"), "Ready for Review")
		frappe.db.set_value(PRODUCT, name, product_path.FIELD, "Step 2", update_modified=False)
		frappe.set_user(self.manager)
		self.assertEqual(product_path.go_on(name, "pictures"), {"at": "publish"})
		self.assertEqual(self.stored(name), "Step 2")
		self.assertEqual(simple.product(name)["path"]["at"], "publish")


class TestListsAndTheReview(PathCase):
	def rows(self, name):
		return [row for row in simple.products("Path hammer")["rows"] if row["name"] == name]

	def test_the_lists_say_the_step(self):
		name = self.added()
		self.assertEqual(
			self.rows(name)[0]["step"],
			{"key": "source", "number": 1, "of": 4, "title": "Check photos and documents"},
		)
		product_path.go_on(name, "words")
		self.assertEqual(self.rows(name)[0]["step"]["key"], "words")
		self.assertEqual(self.rows(name)[0]["step"]["number"], 3)
		mine = [row for group in simple.home()["groups"] for row in group["rows"] if row["name"] == name]
		self.assertTrue(mine)
		self.assertEqual({row["step"]["key"] for row in mine}, {"words"})

	def test_sending_for_review_stores_the_last_step_and_a_product_sent_back_opens_there(self):
		name = self.filled()
		product_path.go_on(name, "general")
		simple.send_for_check(name)
		self.assertEqual(self.stored(name), "Review and publish")
		self.assertEqual(self.rows(name)[0]["step"]["number"], 0)
		frappe.set_user(self.reviewer)
		simple.send_back(name, "The description names the wrong size.")
		frappe.set_user(self.editor)
		page = simple.product(name)
		self.assertTrue(page["can_edit"])
		self.assertEqual(page["path"]["at"], "publish")
		# Nobody said which step it is about: every step is offered, and the lists say the review.
		self.assertIsNone(page["sent_back"]["step"])
		self.assertEqual(self.rows(name)[0]["step"]["key"], "publish")

	def test_a_product_sent_back_about_a_step_is_listed_and_opened_at_that_step(self):
		"""Found by walking a review: the product came back with a reason and four steps to choose
		from, and the page's dark button led to something the reason was not about."""
		name = self.filled()
		product_path.go_on(name, "general")
		simple.send_for_check(name)
		frappe.set_user(self.reviewer)
		simple.send_back(name, "The pack of 6 has no picture of its own.", "pictures")
		frappe.set_user(self.editor)
		self.assertEqual(frappe.db.get_value("PIM Product Model", name, "changes_requested_step"), "Step 4")
		page = simple.product(name)
		self.assertEqual(page["sent_back"]["step"], "pictures")
		# Where the product has got to is unchanged; only where it opens and what the lists say.
		self.assertEqual(page["path"]["at"], "publish")
		self.assertEqual(self.stored(name), "Review and publish")
		self.assertEqual(
			self.rows(name)[0]["step"],
			{"key": "pictures", "number": 4, "of": 4, "title": "Choose and check pictures"},
		)
		mine = [row for group in simple.home()["groups"] for row in group["rows"] if row["name"] == name]
		self.assertTrue(mine)
		self.assertEqual({row["step"]["key"] for row in mine}, {"pictures"})
		# Sent again, the round is over: nothing says a step any more.
		simple.send_for_check(name)
		self.assertIsNone(frappe.db.get_value("PIM Product Model", name, "changes_requested_step"))
		self.assertEqual(self.rows(name)[0]["step"]["key"], "publish")

	def test_the_page_says_when_nothing_was_changed_since_it_was_sent_back(self):
		"""Found by walking a repair: the right words were typed into another box, and the product
		was sent, checked and passed on with the text the reviewer had refused."""
		name = self.filled()
		simple.send_for_check(name)
		frappe.set_user(self.reviewer)
		simple.send_back(name, "The title is wrong.", "words")
		frappe.set_user(self.editor)
		self.assertTrue(simple.product(name)["sent_back"]["unchanged"])
		# Going to another step is no change; a change to the product is.
		product_path.go_on(name, "publish")
		self.assertTrue(simple.product(name)["sent_back"]["unchanged"])
		doc = frappe.get_doc("PIM Product Model", name)
		doc.product_name = "Lantern, put right"
		# Nobody writes the kept revision from a form.
		doc.changes_requested_revision = 99
		doc.save()
		self.assertFalse(simple.product(name)["sent_back"]["unchanged"])
		# It is a word on the page and stops nothing; the next round starts empty.
		simple.send_for_check(name)
		self.assertEqual(frappe.db.get_value("PIM Product Model", name, "changes_requested_revision"), 0)
		# A product sent back before this was kept: nothing is known, so nothing is said.
		frappe.set_user(self.reviewer)
		simple.send_back(name, "Once more.")
		frappe.set_user(self.editor)
		frappe.db.set_value("PIM Product Model", name, "changes_requested_revision", 0)
		self.assertFalse(simple.product(name)["sent_back"]["unchanged"])

	def test_an_approved_product_that_was_opened_again_says_so_until_it_is_sent(self):
		row = frappe._dict(editorial_state="Enrichment", approved_on="2026-12-20 10:00:00")
		self.assertTrue(product_path.reopened(frappe._dict(row, submitted_on="2026-12-19 10:00:00")))
		# Sent since then, and sent back: that is another matter, with a reason of its own.
		self.assertFalse(product_path.reopened(frappe._dict(row, submitted_on="2026-12-21 10:00:00")))
		self.assertFalse(product_path.reopened(frappe._dict(row, editorial_state="Approved")))
		self.assertFalse(product_path.reopened(frappe._dict(row, approved_on=None)))
		name = self.added()
		self.assertIsNone(simple.product(name)["reopened"])
		frappe.db.set_value(
			"PIM Product Model",
			name,
			{"editorial_state": "Enrichment", "approved_on": "2026-12-20 10:00:00", "approved_revision": 1},
		)
		frappe.db.set_value("PIM Product Model", name, "editorial_revision", 1)
		self.assertEqual(simple.product(name)["reopened"], {"unchanged": True})
		frappe.db.set_value("PIM Product Model", name, "editorial_revision", 2)
		self.assertEqual(simple.product(name)["reopened"], {"unchanged": False})
		rows = [row for group in simple.home()["groups"] for row in group["rows"] if row["name"] == name]
		self.assertEqual({row["reopened"] for row in rows}, {True})

	def test_a_step_that_is_not_one_of_the_four_is_read_as_not_said(self):
		name = self.filled()
		simple.send_for_check(name)
		for step in ("publish", "nothing", "", None, "Step 9"):
			frappe.set_user(self.reviewer)
			simple.send_back(name, "The title is wrong.", step)
			frappe.set_user(self.editor)
			self.assertIsNone(frappe.db.get_value("PIM Product Model", name, "changes_requested_step"), step)
			self.assertIsNone(simple.product(name)["sent_back"]["step"], step)
			simple.send_for_check(name)

	def test_the_step_a_reason_is_about_cannot_be_written_from_a_form(self):
		name = self.filled()
		simple.send_for_check(name)
		frappe.set_user(self.reviewer)
		simple.send_back(name, "The title is wrong.", "general")
		frappe.set_user(self.editor)
		doc = frappe.get_doc("PIM Product Model", name)
		doc.changes_requested_step = "Step 1"
		doc.save()
		self.assertEqual(frappe.db.get_value("PIM Product Model", name, "changes_requested_step"), "Step 2")
		# A step said for a try that was refused is not taken by the next one.
		from cetech_pim.services import review

		simple.send_for_check(name)
		frappe.set_user(self.reviewer)
		review.note_change_reason("PIM Product Model", name, "First try.", "Step 3")
		simple.send_back(name, "Second try, about no step.")
		self.assertIsNone(frappe.db.get_value("PIM Product Model", name, "changes_requested_step"))

	def test_with_the_old_page_switched_on_nothing_says_a_step(self):
		name = self.added()
		frappe.db.set_single_value("PIM Settings", product_path.SWITCH, 1)
		self.assertFalse(product_path.switched_on())
		self.assertIsNone(simple.product(name)["path"])
		self.assertIsNone(self.rows(name)[0]["step"])
		mine = [row for group in simple.home()["groups"] for row in group["rows"] if row["name"] == name]
		self.assertEqual({row["step"] for row in mine}, {None})
		# The switch changes what is shown, and nothing on a product: the step that was reached stays.
		product_path.go_on(name, "general")
		frappe.db.set_single_value("PIM Settings", product_path.SWITCH, 0)
		self.assertEqual(simple.product(name)["path"]["at"], "general")


class TestShopsToPrepare(PathCase):
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		if not frappe.db.exists("Country", "Ghana"):
			frappe.get_doc({"doctype": "Country", "country_name": "Ghana", "code": "gh"}).insert()
		self.ghana = make_place("PP Ghana", "Country", country="Ghana").name
		self.accra = make_place("PP Accra", parent=self.ghana).name
		instance = make_instance("pp_store", "Path store", make_system("pp_system", "Path system").name)
		self.web = make_surface(
			"pp_web", "PP Web shop", instance.name, sells_in_country="Ghana", shop_language=EN
		).name
		self.market = make_surface("pp_market", "PP Market shop", instance.name).name
		self.till = make_surface("pp_till", "PP Till", instance.name, surface_kind="POS").name
		self.staff = make_surface(
			"pp_staff", "PP Staff catalogue", instance.name, surface_kind="Internal Catalogue"
		).name
		self.closed = make_surface("pp_closed", "PP Closed shop", instance.name, enabled=0).name
		frappe.set_user(self.editor)
		self.product = self.added()

	def shops(self):
		rows = product_path.destinations(self.product)["shops"]
		return {row["value"]: row for row in rows if row["label"].startswith("PP ")}

	def test_only_shops_whose_customers_read_words_are_listed(self):
		shops = self.shops()
		# In the order staff read them: by name.
		self.assertEqual(list(shops), [self.market, self.web])
		for name in (self.till, self.staff, self.closed):
			self.assertNotIn(name, shops)
		self.assertEqual(shops[self.web]["label"], "PP Web shop")
		self.assertEqual(shops[self.web]["start"], f"Ghana, {places.language_name(EN)}")
		self.assertEqual(shops[self.market]["start"], "")
		self.assertEqual(shops[self.market]["texts"], [])

	def test_sold_here_follows_the_listing(self):
		self.assertFalse(self.shops()[self.web]["on"])
		simple.add_versions(self.product, [{"values": {}, "erp_item": self.items[0], "label": ""}], "1 piece")
		simple.set_place(self.product, self.web, 1)
		shops = self.shops()
		self.assertTrue(shops[self.web]["on"])
		self.assertFalse(shops[self.web]["fixed"])
		self.assertFalse(shops[self.market]["on"])
		simple.set_place(self.product, self.web, 0)
		self.assertFalse(self.shops()[self.web]["on"])

	def test_each_text_of_a_shop_says_how_far_it_is_and_counts_its_phrases(self):
		typed = "  claw hammer   accra ,Claw Hammer Accra\nroofing hammer price\n\nhammer for nails"
		local_text.save(
			self.product, EN, {"title": "Hammer, Ghana", "search_words": typed}, self.ghana, self.web
		)
		local_text.save(self.product, EN, {"search_words": "hammer"}, None, self.web)
		# Words for every shop are no shop's own.
		local_text.save(self.product, EN, {"title": "Hammer, Accra"}, self.accra, None)
		texts = {row["place"]: row for row in self.shops()[self.web]["texts"]}
		self.assertEqual(set(texts), {self.ghana, ""})
		language = places.language_name(EN)
		self.assertEqual(
			texts[self.ghana],
			{
				"place": self.ghana,
				"locale": EN,
				"label": f"PP Ghana, {language}",
				"stage": local_text._stage(local_text.DRAFT),
				# Lines and commas, tidied, each once whatever its capitals.
				"phrases": 3,
				"own_words": True,
				"yours": False,
				"mine": True,
				"with": frappe.utils.get_fullname(self.editor),
				"back": None,
				"look_again": False,
				"live": False,
			},
		)
		self.assertEqual(texts[""]["label"], f"Everywhere it sells, {language}")
		self.assertEqual(texts[""]["phrases"], 1)
		self.assertFalse(texts[""]["own_words"])
		# Any box that customers read is a word of its own, not the title alone.
		local_text.save(self.product, EN, {"short_description": "For this shop's builders."}, None, self.web)
		again = {row["place"]: row["own_words"] for row in self.shops()[self.web]["texts"]}
		self.assertEqual(again, {self.ghana: True, "": True})
		self.assertEqual(self.shops()[self.market]["texts"], [])
		# A text that is being checked says so.
		local_text.send(self.product, EN, self.ghana, self.web)
		stages = {row["place"]: row["stage"]["key"] for row in self.shops()[self.web]["texts"]}
		self.assertEqual(stages, {self.ghana: "check", "": "draft"})

	def test_words_that_wait_say_whose_turn_it_is(self):
		"""Approving the product does not approve them, so the page asks whoever may approve them."""
		local_text.save(self.product, EN, {"title": "Hammer, Ghana"}, self.ghana, self.web)
		local_text.save(self.product, EN, {"title": "Hammer"}, None, self.web)

		def yours():
			return {row["place"]: row["yours"] for row in self.shops()[self.web]["texts"]}

		frappe.set_user(self.manager)
		self.assertEqual(yours(), {self.ghana: False, "": False})
		frappe.set_user(self.editor)
		local_text.send(self.product, EN, self.ghana, self.web)
		# Whoever sent them does not approve them.
		self.assertEqual(yours(), {self.ghana: False, "": False})
		frappe.set_user(self.manager)
		self.assertEqual(yours(), {self.ghana: True, "": False})

	def test_words_that_came_back_say_who_has_them_and_why(self):
		local_text.save(self.product, EN, {"title": "Hammer, Ghana"}, self.ghana, self.web)
		local_text.send(self.product, EN, self.ghana, self.web)
		frappe.set_user(self.manager)
		local_text.send_back(self.product, EN, self.ghana, "Name the handle.", self.web, about="title")

		def row():
			return self.shops()[self.web]["texts"][0]

		self.assertEqual((row()["stage"]["key"], row()["mine"]), ("sent_back", False))
		self.assertEqual(row()["with"], frappe.utils.get_fullname(self.editor))
		self.assertEqual((row()["back"]["reason"], row()["back"]["right"]), ("Name the handle.", False))
		frappe.set_user(self.editor)
		self.assertTrue(row()["mine"])
		local_text.save(self.product, EN, {"title": "Hammer, wooden handle"}, self.ghana, self.web)
		self.assertTrue(row()["back"]["right"])
		local_text.send(self.product, EN, self.ghana, self.web)
		self.assertIsNone(row()["back"])

	def test_a_till_is_told_from_a_shop_that_is_sent_things(self):
		places_ = {row["surface"]: row["in_person"] for row in simple.product(self.product)["places"]}
		self.assertTrue(places_[self.till])
		self.assertFalse(places_[self.web])

	def test_the_advised_number_of_phrases_and_who_may_write(self):
		answer = product_path.destinations(self.product)
		self.assertEqual(answer["fewest"], local_text.FEWEST_PHRASES)
		self.assertEqual(answer["fewest"], 10)
		self.assertTrue(answer["may_write"])
		for user in (self.viewer, self.reviewer):
			frappe.set_user(user)
			with self.subTest(user=user):
				self.assertFalse(product_path.destinations(self.product)["may_write"])

	def test_whoever_may_not_read_the_product_is_refused(self):
		frappe.set_user(self.outsider)
		with self.assertRaises(frappe.PermissionError):
			product_path.destinations(self.product)

	def test_reading_the_shops_changes_nothing(self):
		before = (
			self.record(self.product),
			frappe.db.count("PIM Listing"),
			frappe.db.count("PIM Local Text"),
		)
		product_path.destinations(self.product)
		self.assertEqual(
			(self.record(self.product), frappe.db.count("PIM Listing"), frappe.db.count("PIM Local Text")),
			before,
		)

	def test_a_text_says_its_place_and_its_language_apart(self):
		language = places.language_name(EN)
		with_place = local_text.text(self.product, EN, self.ghana, self.web)
		self.assertEqual((with_place["where"], with_place["language"]), ("PP Ghana", language))
		inside = local_text.text(self.product, EN, self.accra, self.web)
		# A place inside a country is named with the country it is in, and never with the shop.
		labels = {row.name: row.label for row in places.enabled_places()}
		self.assertEqual(inside["where"], labels[self.accra])
		self.assertIn("PP Accra", inside["where"])
		self.assertNotIn("PP Web shop", inside["where"])
		whole_shop = local_text.text(self.product, EN, None, self.web)
		self.assertEqual((whole_shop["where"], whole_shop["language"]), ("", language))
		self.assertEqual(whole_shop["shop_name"], "PP Web shop")
		main = local_text.text(self.product, EN)
		self.assertEqual((main["where"], main["language"], main["shop"]), ("", language, ""))


class TestDeliveryAtAShop(PathCase):
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		instance = make_instance(
			"pd_store", "Delivery store", make_system("pd_system", "Delivery system").name
		)
		self.shop = make_surface("pd_web", "PD Web shop", instance.name).name
		frappe.set_user(self.editor)
		self.product = self.added()
		ASKED.clear()

	def test_with_no_store_app_delivery_is_not_known_and_never_called_ready(self):
		with only("pim_product_delivery", []):
			answer = product_path.delivery(self.product, self.shop)
		self.assertEqual(answer["state"], "unknown")
		self.assertNotEqual(answer["state"], "ready")
		self.assertTrue(answer["title"])
		self.assertEqual(len(answer["lines"]), 1)
		self.assertFalse(answer["holds"])
		self.assertIsNone(answer["fix"])

	def test_what_the_store_app_says_is_passed_on_as_it_is(self):
		with only("pim_product_delivery", ["answers"]):
			answer = product_path.delivery(self.product, self.shop)
		self.assertEqual(answer, answers(self.product, self.shop))
		self.assertEqual(ASKED[0], (self.product, self.shop))

	def test_an_app_that_says_nothing_leaves_the_question_to_the_next(self):
		with only("pim_product_delivery", ["says_nothing", "answers"]):
			self.assertEqual(product_path.delivery(self.product, self.shop)["state"], "ready")
		with only("pim_product_delivery", ["says_nothing"]):
			self.assertEqual(product_path.delivery(self.product, self.shop)["state"], "unknown")

	def test_a_store_app_that_fails_gives_not_known_and_is_logged(self):
		with only("pim_product_delivery", ["fails", "answers"]), patch.object(frappe, "log_error") as logged:
			answer = product_path.delivery(self.product, self.shop)
		self.assertEqual(answer["state"], "unknown")
		self.assertFalse(answer["holds"])
		logged.assert_called_once()
		self.assertEqual(ASKED, [])

	def test_a_failure_writes_an_error_log(self):
		before = frappe.db.count("Error Log")
		with only("pim_product_delivery", ["fails"]):
			product_path.delivery(self.product, self.shop)
		self.assertEqual(frappe.db.count("Error Log"), before + 1)

	def test_a_shop_that_does_not_exist_is_refused_before_any_app_is_asked(self):
		with only("pim_product_delivery", ["answers"]), self.assertRaises(frappe.ValidationError):
			product_path.delivery(self.product, "pd_no_such_shop")
		self.assertEqual(ASKED, [])

	def test_who_may_read_the_product_may_ask_and_nobody_else(self):
		frappe.set_user(self.viewer)
		with only("pim_product_delivery", ["answers"]):
			self.assertEqual(product_path.delivery(self.product, self.shop)["state"], "ready")
		frappe.set_user(self.outsider)
		with only("pim_product_delivery", ["answers"]), self.assertRaises(frappe.PermissionError):
			product_path.delivery(self.product, self.shop)

	def test_asking_changes_nothing(self):
		before = self.record(self.product)
		with only("pim_product_delivery", ["answers"]):
			product_path.delivery(self.product, self.shop)
		self.assertEqual(self.record(self.product), before)


class TestDeliveryForTheMarketBeingPrepared(PathCase):
	"""Step 3 prepares one shop and market: the store app is asked about that market's country."""

	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		for country, code in (("Ghana", "gh"), ("Togo", "tg")):
			if not frappe.db.exists("Country", country):
				frappe.get_doc({"doctype": "Country", "country_name": country, "code": code}).insert()
		self.ghana = make_place("PM Ghana", "Country", country="Ghana").name
		self.accra = make_place("PM Accra", parent=self.ghana).name
		self.togo = make_place("PM Togo", "Country", country="Togo").name
		self.unused = make_place("PM Closed", "Country", country="Togo", enabled=0).name
		instance = make_instance("pm_store", "Market store", make_system("pm_system", "Market system").name)
		self.shop = make_surface("pm_web", "PM Web shop", instance.name).name
		self.in_ghana = make_surface("pm_gh", "PM Ghana shop", instance.name, sells_in_country="Ghana").name
		frappe.set_user(self.editor)
		self.product = self.added()
		ASKED.clear()
		TOLD.clear()

	def ask(self, hook, place=None, shop=None):
		with only("pim_product_delivery", [hook]):
			return product_path.delivery(self.product, shop or self.shop, place)

	def test_the_country_of_the_market_is_handed_to_the_store_app(self):
		answer = self.ask("answers_for_a_country", self.togo)
		self.assertEqual(TOLD, [(self.product, self.shop, "Togo")])
		self.assertEqual(answer["country"], "Togo")
		self.assertEqual(answer["market"], {"country": "Togo", "where": "PM Togo", "answered": True})
		# What the store app said stays as it said it.
		self.assertEqual(
			{key: value for key, value in answer.items() if key not in ("market", "country")},
			answers(self.product, self.shop),
		)

	def test_a_place_inside_a_country_asks_about_its_country_and_names_the_place(self):
		answer = self.ask("answers_for_a_country", self.accra)
		self.assertEqual(TOLD[0][2], "Ghana")
		self.assertEqual(answer["market"]["country"], "Ghana")
		self.assertIn("PM Accra", answer["market"]["where"])
		self.assertIn("PM Ghana", answer["market"]["where"])
		self.assertTrue(answer["market"]["answered"])

	def test_with_no_place_the_country_given_to_the_shop_is_asked_about(self):
		answer = self.ask("answers_for_a_country", shop=self.in_ghana)
		self.assertEqual(TOLD, [(self.product, self.in_ghana, "Ghana")])
		# No place is named: the country is the one a PIM Manager gave the shop.
		self.assertEqual(answer["market"], {"country": "Ghana", "where": "", "answered": True})
		# An empty place is no place.
		self.assertEqual(self.ask("answers_for_a_country", "", self.in_ghana)["market"]["country"], "Ghana")
		self.assertEqual(self.ask("answers_for_a_country", "  ", self.in_ghana)["market"]["country"], "Ghana")

	def test_a_place_counts_before_the_country_given_to_the_shop(self):
		answer = self.ask("answers_for_a_country", self.togo, self.in_ghana)
		self.assertEqual(TOLD[0][2], "Togo")
		self.assertEqual(answer["market"]["country"], "Togo")

	def test_with_no_place_and_no_country_the_shop_is_asked_as_a_whole(self):
		answer = self.ask("answers_for_a_country")
		self.assertEqual(TOLD, [(self.product, self.shop, None)])
		self.assertEqual(answer, answers(self.product, self.shop))
		self.assertNotIn("market", answer)

	def test_an_older_store_app_is_asked_as_before_and_its_answer_is_not_called_the_markets(self):
		# `answers` takes the product and the shop only, as the store app did before it knew countries.
		answer = self.ask("answers", self.togo)
		self.assertEqual(ASKED, [(self.product, self.shop)])
		self.assertEqual(answer["state"], "ready")
		self.assertEqual(answer["market"], {"country": "Togo", "where": "PM Togo", "answered": False})
		self.assertNotIn("country", answer)

	def test_a_store_app_that_could_not_place_the_country_is_not_taken_as_answering_for_it(self):
		answer = self.ask("knows_no_such_country", self.togo)
		self.assertEqual(TOLD[0][2], "Togo")
		self.assertFalse(answer["market"]["answered"])

	def test_a_function_that_takes_whatever_comes_is_told_the_country(self):
		answer = self.ask("takes_whatever_comes", self.togo)
		self.assertEqual(TOLD, [(self.product, self.shop, "Togo")])
		self.assertTrue(answer["market"]["answered"])

	def test_a_market_that_is_not_in_use_is_refused_before_any_app_is_asked(self):
		for place in ("pm_no_such_place", self.unused):
			with self.subTest(place=place), self.assertRaises(frappe.ValidationError):
				self.ask("answers_for_a_country", place)
		self.assertEqual(TOLD, [])
		self.assertEqual(ASKED, [])

	def test_not_known_is_said_for_a_market_as_for_a_shop(self):
		with only("pim_product_delivery", []):
			answer = product_path.delivery(self.product, self.shop, self.togo)
		self.assertEqual(answer["state"], "unknown")
		self.assertNotIn("market", answer)
		with only("pim_product_delivery", ["fails"]), patch.object(frappe, "log_error") as logged:
			answer = product_path.delivery(self.product, self.shop, self.togo)
		self.assertEqual(answer["state"], "unknown")
		self.assertFalse(answer["holds"])
		logged.assert_called_once()

	def test_who_may_not_read_the_product_learns_nothing_about_a_market_either(self):
		frappe.set_user(self.viewer)
		self.assertEqual(self.ask("answers_for_a_country", self.togo)["market"]["country"], "Togo")
		frappe.set_user(self.outsider)
		with self.assertRaises(frappe.PermissionError):
			self.ask("answers_for_a_country", self.togo)

	def test_asking_about_a_market_changes_nothing(self):
		before = self.record(self.product)
		self.ask("answers_for_a_country", self.togo)
		self.ask("answers", self.accra)
		self.assertEqual(self.record(self.product), before)
