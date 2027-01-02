# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The simple product pages (D36), each step as the role that takes it, never as Administrator."""

import re
from pathlib import Path

import frappe
from frappe.permissions import add_user_permission

from cetech_pim.pim.report.pim_catalogue_health import pim_catalogue_health as catalogue_health
from cetech_pim.pim.report.pim_product_review_queue import pim_product_review_queue as review_queue
from cetech_pim.services import local_text, simple
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	ensure_language,
	ensure_uom,
	leaf_item_group,
	make_attribute,
	make_category,
	make_family,
	make_group,
	make_instance,
	make_item,
	make_media_asset,
	make_option,
	make_private_file,
	make_product_media,
	make_surface,
	make_system,
	make_user,
)
from cetech_pim.tests.many import copies
from cetech_pim.tests.test_company_skus import company


class TestSimplePages(PIMTestCase):
	def setUp(self):
		super().setUp()
		ensure_language("en-GH")
		group = make_group("sp_group", "Simple")
		make_attribute("sp_material", "Material", group.name, "Text")
		make_attribute("sp_colour", "Colour", group.name, "Select")
		self.red = make_option("sp_colour", "red", "Red").name
		self.blue = make_option("sp_colour", "blue", "Blue").name
		make_family("sp_tool", "Simple Tool", [{"attribute": "sp_material", "required": 1}])
		make_family(
			"sp_paint", "Simple Paint", [{"attribute": "sp_colour", "required": 1, "variant_dimension": 1}]
		)
		self.category = make_category("sp_cat", "Simple Tools").name
		system = make_system("sp_system", "Simple system")
		instance = make_instance("sp_instance", "Simple shop", system.name)
		self.shop = make_surface("sp_shop", "Simple online shop", instance.name).name
		self.items = [make_item(f"SP-ITEM-{number}").name for number in range(3)]
		self.editor = make_user("sp.editor@example.com", "PIM Editor").name
		self.reviewer = make_user("sp.reviewer@example.com", "PIM Reviewer").name
		self.manager = make_user("sp.manager@example.com", "PIM Manager").name
		self.viewer = make_user("sp.viewer@example.com", "PIM Viewer").name

	def as_(self, user):
		frappe.set_user(user)
		return simple

	def filled(self, name="Simple hammer"):
		"""A product with everything the review step asks for, entered on the page by an Editor."""
		page = self.as_(self.editor)
		made = page.add_product(name, "sp_tool")["name"]
		page.save(
			made,
			{
				"product": {"primary_category": self.category},
				"text": {"short_description": "A hammer.", "long_description": "One.\nTwo & <three>."},
				"details": {"sp_material": "Steel"},
			},
		)
		frappe.set_user("Administrator")
		code = re.sub(r"\W+", "_", made.lower())
		asset = make_media_asset(f"sp_{code}", name, file=make_private_file(f"sp-{code}.png").name)
		make_product_media(made, asset.name, "primary_image")
		frappe.set_user(self.editor)
		return made

	def on_sale(self, name="Simple hammer", item=0):
		made = self.filled(name)
		simple.add_versions(made, [{"values": {}, "erp_item": self.items[item], "label": ""}], "1 piece")
		simple.set_place(made, self.shop, 1)
		return made

	def listing_states(self, name):
		return frappe.get_all("PIM Listing", {"product_model": name, "enabled": 1}, pluck="editorial_state")

	# ---- adding and filling in

	def test_two_answers_make_a_product_and_the_page_says_what_is_left(self):
		page = self.as_(self.editor)
		name = page.add_product("  Simple hammer  ", "sp_tool")["name"]
		product = page.product(name)
		self.assertEqual(product["product_name"], "Simple hammer")
		self.assertEqual(product["text"]["title"], "Simple hammer")
		self.assertTrue(product["can_edit"] and product["can_send"])
		self.assertEqual({row["part"] for row in product["left"]}, {"pictures", "words", "basics", "details"})
		self.assertIn("Fill in Material", [row["text"] for row in product["left"]])
		with self.assertRaises(frappe.ValidationError):
			page.send_for_check(name)
		self.assertEqual(frappe.db.get_value("PIM Product Model", name, "editorial_state"), "Draft")

	def test_nothing_left_on_the_page_means_the_review_step_takes_it(self):
		name = self.filled()
		self.assertEqual(simple.product(name)["left"], [])
		simple.send_for_check(name)
		self.assertEqual(
			frappe.db.get_value("PIM Product Model", name, "editorial_state"), "Ready for Review"
		)

	def test_the_next_product_of_a_kind_is_offered_the_usual_category(self):
		frappe.db.set_value("PIM Product Model", self.filled(), "editorial_state", "Approved")
		page = simple.product(simple.add_product("Mallet, a simple tool", "sp_tool")["name"])
		self.assertEqual(page["primary_category"], "")
		self.assertEqual(page["category_idea"]["value"], self.category)

	def test_a_kind_of_many_goods_offers_no_category_that_the_name_does_not_say(self):
		"""Seen on staging: Stock Pots, offered on the main button for a steel water bottle."""
		pots = make_category("sp_pots", "Stock Pots").name
		bottles = make_category("sp_bottles", "Water Bottles").name
		for name, category in (("Big pot", pots), ("Small pot", pots), ("Green bottle", bottles)):
			frappe.db.set_value(
				"PIM Product Model",
				simple.add_product(name, "sp_tool")["name"],
				{"primary_category": category, "editorial_state": "Approved"},
			)
		idea = lambda name: simple.product(simple.add_product(name, "sp_tool")["name"])["category_idea"]  # noqa: E731
		self.assertEqual(idea("Steel water bottle")["value"], bottles)
		self.assertEqual(idea("Steel pot with lid")["value"], pots)
		self.assertIsNone(idea("Steel kettle"))

	def test_plain_text_is_kept_as_paragraphs_and_comes_back_as_typed(self):
		text = simple.product(self.filled())["text"]
		self.assertEqual(text["long_description"], "One.\nTwo & <three>.")
		self.assertFalse(text["formatted"])
		self.assertTrue(simple.is_formatted("<p>a <strong>b</strong></p>"))

	def test_a_box_the_page_does_not_have_is_refused(self):
		name = self.filled()
		for changes in (
			{"product": {"editorial_state": "Approved"}},
			{"product": {"approved_by": self.editor}},
			{"text": {"product_model": "other"}},
		):
			with self.assertRaises(frappe.ValidationError):
				simple.save(name, changes)

	# ---- versions and places

	def test_versions_are_made_with_the_way_they_are_sold(self):
		page = self.as_(self.editor)
		name = page.add_product("Simple paint", "sp_paint")["name"]
		answer = page.add_versions(
			name,
			[
				{"values": {"sp_colour": self.red}, "erp_item": self.items[0], "label": "Red"},
				{"values": {"sp_colour": self.blue}, "erp_item": self.items[1], "label": "Blue"},
			],
			"1 bucket",
		)
		self.assertEqual((answer["added"], answer["failed"]), (2, []))
		versions = answer["product"]["versions"]
		self.assertEqual([version["label"] for version in versions], ["Red", "Blue"])
		self.assertEqual({offer["label"] for v in versions for offer in v["sold_as"]}, {"1 bucket"})
		# The same stock item again is refused in words, and nothing else is lost.
		again = page.add_versions(
			name, [{"values": {"sp_colour": self.red}, "erp_item": self.items[2], "label": "Red"}], "1 bucket"
		)
		self.assertEqual(again["added"], 0)
		self.assertEqual(len(again["failed"]), 1)

	def test_a_version_without_a_stock_item_is_refused_where_the_pim_makes_none(self):
		page = self.as_(self.editor)
		name = page.add_product("Simple hammer", "sp_tool")["name"]
		before = frappe.db.count("Item")
		with self.assertRaises(frappe.ValidationError):
			page.add_versions(name, [{"values": {}, "erp_item": "", "label": ""}])
		self.assertEqual(frappe.db.count("Item"), before)

	def test_an_item_the_pim_makes_is_counted_in_the_unit_chosen_on_the_page(self):
		for unit in ("Nos", "Box", "Meter"):
			ensure_uom(unit)
		group = leaf_item_group()
		for field, value in {
			"make_erp_items": 1,
			"new_item_group": group,
			"new_item_stock_uom": "",
			"items_need_cost_centre": 0,
		}.items():
			frappe.db.set_single_value("PIM Settings", field, value)
		name = simple.add_product("Simple cable", "sp_tool")["name"]
		# With none in PIM Settings, Frappe would put ERPNext's default on the item: the page says so.
		frappe.db.set_default("stock_uom", "Nos")
		self.assertEqual(simple.product(name)["item_unit"], "Nos")
		row = [{"values": {}, "erp_item": "", "label": ""}]
		answer = simple.add_versions(name, row, "1 metre", "Meter")
		self.assertEqual((answer["added"], answer["failed"]), (1, []))
		item = frappe.db.get_value("PIM SKU", {"product_model": name}, "erp_item")
		self.assertEqual(frappe.db.get_value("Item", item, "stock_uom"), "Meter")
		# The unit in PIM Settings fills the box, and the person may change it.
		frappe.db.set_single_value("PIM Settings", "new_item_stock_uom", "Box")
		self.assertEqual(simple.product(name)["item_unit"], "Box")

	def test_a_place_is_switched_on_and_off_and_a_pack_follows(self):
		name = self.on_sale()
		self.assertEqual(self.listing_states(name), ["Draft"])
		simple.add_pack(name, "Box of 12", 12, "Box")
		self.assertEqual(len(self.listing_states(name)), 2)
		simple.set_place(name, self.shop, 0)
		self.assertEqual(self.listing_states(name), [])
		simple.set_place(name, self.shop, 1)
		self.assertEqual(len(self.listing_states(name)), 2)

	def test_a_stock_item_in_use_is_not_offered_and_a_search_says_why(self):
		self.on_sale()
		self.assertNotIn(self.items[0], [row["value"] for row in simple.choices("item")])
		found = {row["value"]: row for row in simple.choices("item", self.items[0])}
		self.assertTrue(found[self.items[0]]["disabled"])

	def test_the_stock_items_that_carry_the_products_name_are_offered_first(self):
		for code, item_name in (
			("SP-NAME-1", "Zeta brush soft, blue"),
			("SP-NAME-2", "Zeta brush soft, green"),
		):
			frappe.db.set_value("Item", make_item(code).name, "item_name", item_name)
		name = simple.add_product("Zeta Brush", "sp_paint")["name"]
		codes = [row["value"] for row in simple.choices("item", product=name, version="Green")]
		self.assertEqual(codes[:2], ["SP-NAME-2", "SP-NAME-1"])
		self.assertEqual(len(codes), len(set(codes)))
		# Typing searches as before, and a product nobody may read says nothing of its name.
		self.assertEqual(
			[row["value"] for row in simple.choices("item", "SP-NAME-1", product=name)], ["SP-NAME-1"]
		)
		self.assertEqual(simple._items_of_its_name("no such product"), [])

	# ---- checking

	def test_one_press_each_takes_a_product_and_its_places_to_approved(self):
		name = self.on_sale()
		simple.send_for_check(name)
		self.assertEqual(self.listing_states(name), ["Ready for Review"])
		self.as_(self.reviewer).pass_product(name)
		self.assertEqual(self.listing_states(name), ["Reviewed"])
		answer = self.as_(self.manager).pass_product(name)
		self.assertEqual(answer["problems"], [])
		self.assertEqual(answer["product"]["stage"]["key"], "approved")
		self.assertEqual(self.listing_states(name), ["Approved"])
		# Approving made it ready (D65); the button may still be pressed, and changes nothing.
		self.assertEqual(answer["product"]["shop_copies"], {"approved": 1, "ready": 1, "why": []})
		self.assertEqual(simple.make_ready_for_shops(name)["problems"], [])

	def test_sending_back_carries_one_reason_and_the_editor_sees_it_first(self):
		name = self.on_sale()
		simple.send_for_check(name)
		self.as_(self.reviewer).send_back(name, "Say how heavy it is.")
		self.as_(self.editor)
		self.assertEqual(simple.home()["groups"][0]["key"], "sent_back")
		product = simple.product(name)
		self.assertIn("Say how heavy it is.", product["sent_back"]["reason"])
		self.assertTrue(product["can_edit"])
		self.assertNotIn("Ready for Review", self.listing_states(name))
		simple.send_for_check(name)
		self.assertEqual(self.listing_states(name), ["Ready for Review"])

	def test_after_sending_one_the_next_that_is_open_is_named(self):
		back, begun, other = (self.filled(name) for name in ("Claw hammer", "Tack hammer", "Club hammer"))
		for name in (back, other):
			simple.send_for_check(name)
			self.as_(self.reviewer).send_back(name, "Say how heavy it is.")
			self.as_(self.editor)
		# What was sent back comes before what was begun, whatever list was open.
		found = simple.send_for_check(back)["next"]
		self.assertEqual((found["name"], found["list"], found["count"]), (other, "Sent back to you", 1))
		self.assertTrue(found["step"])
		# From the list of what was begun it goes on in that list.
		frappe.db.set_value("PIM Product Model", other, "changes_requested_by", None)
		third = self.filled("Ball hammer")
		found = simple.send_for_check(third, group="mine")["next"]
		self.assertEqual(found["list"], "Finish what you started")
		self.assertIn(found["name"], (begun, other))
		# The one that stood after it on the screen comes first, unless it is not open any more.
		fourth, fifth = self.filled("Sledge hammer"), self.filled("Mallet")
		found = simple.send_for_check(fourth, group="mine", following=frappe.as_json([third, begun]))["next"]
		self.assertEqual((found["name"], found["list"]), (begun, "Finish what you started"))
		found = simple.send_for_check(fifth, group="mine", following=frappe.as_json([third]))["next"]
		self.assertIn(found["name"], (begun, other))
		# Any other word is no list of an editor's.
		self.assertEqual(simple.send_for_check(other, group="approve")["next"]["name"], begun)
		self.assertIsNone(simple.send_for_check(begun)["next"])

	def test_nobody_passes_their_own_product(self):
		frappe.get_doc("User", self.editor).add_roles("PIM Reviewer", "PIM Manager")
		name = self.on_sale()
		simple.send_for_check(name)
		product = simple.product(name)
		self.assertTrue(product["own_submission"])
		self.assertFalse(product["can_pass"])
		with self.assertRaises(frappe.ValidationError):
			simple.pass_product(name)
		self.assertEqual(
			frappe.db.get_value("PIM Product Model", name, "editorial_state"), "Ready for Review"
		)

	def test_a_product_that_was_sent_cannot_be_changed_from_the_page(self):
		name = self.on_sale()
		simple.send_for_check(name)
		for attempt in (
			lambda: simple.save(name, {"product": {"product_name": "Other"}}),
			lambda: simple.save(name, {"text": {"title": "Other"}}),
			lambda: simple.save(name, {"details": {"sp_material": "Wood"}}),
			lambda: simple.set_place(name, self.shop, 0),
		):
			with self.assertRaises(frappe.ValidationError):
				attempt()

	# ---- who may do what

	def test_each_role_gets_only_its_own_presses(self):
		name = self.on_sale()
		for user in (self.viewer, self.reviewer):
			page = self.as_(user)
			self.assertFalse(page.home()["can_add"])
			product = page.product(name)
			self.assertFalse(product["can_edit"] or product["can_send"] or product["can_pass"])
			for attempt in (
				lambda page=page: page.add_product("Mine", "sp_tool"),
				lambda page=page: page.save(name, {"product": {"product_name": "Mine"}}),
				lambda page=page: page.save(name, {"text": {"title": "Mine"}}),
				lambda page=page: page.send_for_check(name),
				lambda page=page: page.give_to(name, self.editor),
			):
				with self.assertRaises((frappe.PermissionError, frappe.ValidationError)):
					attempt()
		with self.assertRaises((frappe.PermissionError, frappe.ValidationError)):
			self.as_(self.editor).give_to(name, self.editor)

	def test_someone_outside_the_pim_reads_nothing(self):
		name = self.on_sale()
		self.as_(make_user("sp.outside@example.com", "Sales User").name)
		for attempt in (
			simple.home,
			simple.products,
			lambda: simple.product(name),
			lambda: simple.choices("item"),
			lambda: simple.choices("family"),
			simple.people,
		):
			with self.assertRaises(frappe.PermissionError):
				attempt()

	def test_a_manager_gives_a_product_to_someone_and_sending_it_clears_that(self):
		name = self.on_sale()
		product = self.as_(self.manager).give_to(name, self.editor)
		self.assertEqual(len(product["given_to"]), 1)
		self.assertEqual(self.as_(self.editor).home()["groups"][0]["key"], "given")
		simple.send_for_check(name)
		self.assertEqual(simple.product(name)["given_to"], [])

	def test_every_row_of_a_group_is_in_reach_and_who_waited_longest_stands_first(self):
		"""My Work showed the six that were sent last. The oldest was found only among all products."""
		name = self.on_sale()
		simple.send_for_check(name)
		once_only = ("product_model_code", "lasting_id")
		copies("PIM Product Model", name, 30, unique=once_only, submitted_on="2026-01-02")
		frappe.db.set_value("PIM Product Model", f"{name}-30", "submitted_on", "2026-01-01")
		self.as_(self.reviewer)
		shown = next(group for group in simple.home()["groups"] if group["key"] == "check")
		self.assertEqual((shown["count"], len(shown["rows"])), (31, 6))
		self.assertEqual(shown["rows"][0]["name"], f"{name}-30")
		page = simple.group("check")
		self.assertEqual((page["title"], page["count"], len(page["rows"])), (shown["title"], 31, 24))
		page = simple.group("check", most=len(page["rows"]) + page["step"])
		self.assertEqual([row["name"] for row in page["rows"]][-1], name)
		self.assertEqual(len(page["rows"]), 31)
		# A group is read with the rights of whoever asks, and one that is not there has no rows.
		self.as_(self.editor)
		for key in ("check", "approve", "anything", "home"):
			self.assertEqual(simple.group(key)["rows"], [], key)
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			simple.group("check")

	def test_a_login_limited_to_one_company_reads_numbers_of_its_own_products_only(self):
		"""The same fault as on Orders and Shops, seen on staging: the number counted every company's."""
		first, second = self.filled("Simple hammer"), self.filled("Simple mallet")
		mine, another = company("Simple Owner Ltd", "SIOL"), company("Simple Other Ltd", "SIXL")
		frappe.set_user("Administrator")
		for name, owner in ((first, mine), (second, another)):
			frappe.db.set_value("PIM Product Model", name, "owning_business", owner)
			frappe.get_doc(
				{
					"doctype": "PIM Local Text",
					"product_model": name,
					"sales_surface": self.shop,
					"locale": "en-GH",
					"title": "Hammer of this shop",
				}
			).insert()
		frappe.db.set_value("PIM Local Text", {"sales_surface": self.shop}, "owner", self.editor)
		before = self.as_(self.editor).home()["counts"]["drafts"]
		self.assertEqual(local_text.few_phrases_for_me()[1], 2)
		frappe.set_user("Administrator")
		add_user_permission("Company", mine, self.editor)
		self.addCleanup(frappe.cache.hdel, "user_permissions", self.editor)
		home = self.as_(self.editor).home()
		listed = [row["name"] for row in simple.products(stage="draft")["rows"]]
		self.assertIn(first, listed)
		self.assertNotIn(second, listed)
		self.assertEqual(home["counts"]["drafts"], len(listed))
		self.assertLess(home["counts"]["drafts"], before)
		groups = {group["key"]: group for group in home["groups"]}
		for key in ("mine", "local_phrases"):
			self.assertEqual((groups[key]["count"], len(groups[key]["rows"])), (1, 1), key)
		for report in (catalogue_health, review_queue):
			shown = {row.name for row in report.execute({})[1]}
			self.assertEqual((first in shown, second in shown), (True, False), report.__name__)

	def test_a_product_given_to_me_long_ago_stays_on_the_list_behind_a_hundred_done_ones(self):
		mine = self.as_(self.manager).add_product("Simple rake", "sp_tool")["name"]
		done = simple.add_product("Simple hoe", "sp_tool")["name"]
		for name in (mine, done):
			simple.give_to(name, self.editor)
		frappe.db.set_value("PIM Product Model", done, "editorial_state", "Approved")
		todo = {name: frappe.db.get_value("ToDo", {"reference_name": name}) for name in (mine, done)}
		frappe.db.set_value("ToDo", todo[mine], "creation", "2026-01-01", update_modified=False)
		copies("ToDo", todo[done], 101)
		group = self.as_(self.editor).home()["groups"][0]
		self.assertEqual((group["key"], [row["name"] for row in group["rows"]]), ("given", [mine]))

	def test_the_list_finds_by_name_and_by_stage(self):
		first, second = self.on_sale("Simple hammer"), self.filled("Simple zzmallet")
		simple.send_for_check(first)
		names = [row["name"] for row in simple.products("zzmallet")["rows"]]
		self.assertEqual(names, [second])
		self.assertIn(first, [row["name"] for row in simple.products(stage="waiting")["rows"]])
		self.assertNotIn(second, [row["name"] for row in simple.products(stage="waiting")["rows"]])


class TestSimplePagesSource(PIMTestCase):
	def test_every_change_is_a_post_and_no_check_is_lifted_on_a_product(self):
		source = Path(simple.__file__).read_text(encoding="utf-8")
		changing = {
			"add_product",
			"save",
			"make_main_picture",
			"add_versions",
			"add_pack",
			# D77: the packs ERPNext does not know yet, written by `services/items.py` and nowhere else.
			"tell_item_units",
			"change_item",
			"remove_version",
			"set_place",
			"send_for_check",
			"pass_product",
			"send_back",
			"make_changes",
			"make_ready_for_shops",
			"give_to",
		}
		posts = set(
			re.findall(r'@frappe\.whitelist\(methods=\["POST"\]\)\n(?:@done_afresh\n)?def (\w+)', source)
		)
		self.assertEqual(posts, changing)
		# The one record saved past the rights is the person's own reminder, closed when handed in.
		self.assertEqual(source.count("ignore_permissions"), 1)
		self.assertNotIn("ignore_validate", source)
		self.assertNotIn("ignore_links", source)

	def test_the_page_is_read_whole_with_the_files_of_every_job(self):
		"""`pim_home.js` names the files beside it, and Frappe puts them in when it reads the page."""
		page = frappe.get_doc("Page", "pim-home")
		page.load_assets()
		self.assertNotIn("{% include", page.script)
		files = sorted(Path(page.get_folder_path()).glob("pim_home_*.js"))
		self.assertGreater(len(files), 10)
		for file in files:
			self.assertEqual(page.script.count(file.read_text(encoding="utf-8")), 1, file.name)
