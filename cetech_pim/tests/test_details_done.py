# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The press General details are done (D73), each time as the role that presses, never as Administrator.

One press does all of it or nothing: the versions put in on the page are saved as their own button
saves them, each version gets the company SKU of the business that owns its goods, a new draft takes
the review's first step, and the product keeps who pressed and when. It makes no price and no stock.
"""

import json
import re

import frappe

from cetech_pim.services import batches, company_skus, details_done, simple
from cetech_pim.services.sku_codes import CODE_PATTERN, SERIES_KEY, ensure_code_counter
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	ensure_language,
	ensure_uom,
	leaf_item_group,
	make_attribute,
	make_category,
	make_family,
	make_group,
	make_item,
	make_media_asset,
	make_option,
	make_private_file,
	make_product_media,
	make_user,
)
from cetech_pim.tests.test_company_skus import company

PRODUCT = "PIM Product Model"
VERSION = "PIM SKU"
COMPANY_SKU = "PIM Company SKU"
ONE = [{"values": {}, "erp_item": "", "label": ""}]


def _counter():
	return int(frappe.db.sql("select `current` from `tabSeries` where `name` = %s", (SERIES_KEY,))[0][0])


def _money_and_stock():
	"""What the press must never add to: prices, stock and the ledgers behind them."""
	return [
		frappe.db.count(doctype) for doctype in ("Item Price", "Bin", "Stock Ledger Entry", "Stock Entry")
	]


class TestGeneralDetailsAreDone(PIMTestCase):
	def setUp(self):
		super().setUp()
		ensure_language("en-GH")
		ensure_code_counter()
		self.owner = company("Details Done Owner Ltd", "DDOL")
		self.other = company("Details Done Other Ltd", "DDXL")
		group = make_group("dd_group", "Details done")
		make_attribute("dd_material", "Material", group.name, "Text")
		make_attribute("dd_colour", "Colour", group.name, "Select")
		self.red = make_option("dd_colour", "red", "Red").name
		self.blue = make_option("dd_colour", "blue", "Blue").name
		make_family("dd_tool", "Details Done Tool", [{"attribute": "dd_material", "required": 1}])
		make_family(
			"dd_paint",
			"Details Done Paint",
			[{"attribute": "dd_colour", "required": 1, "variant_dimension": 1}],
		)
		self.category = make_category("dd_cat", "Details Done Tools").name
		self.items = [make_item(f"DD-ITEM-{number}").name for number in range(4)]
		self.editor = make_user("dd.editor@example.test", "PIM Editor").name
		self.reviewer = make_user("dd.reviewer@example.test", "PIM Reviewer").name
		self.manager = make_user("dd.manager@example.test", "PIM Manager").name
		self.viewer = make_user("dd.viewer@example.test", "PIM Viewer").name
		for field, value in {"make_erp_items": 0, "default_owning_business": ""}.items():
			frappe.db.set_single_value("PIM Settings", field, value)
		frappe.set_user(self.editor)

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	# ---- what the tests start from

	def filled(self, name="Details hammer", kind="dd_tool", owner=True):
		"""A product with its general details entered on the page by an Editor, and no version yet."""
		made = simple.add_product(name, kind)["name"]
		boxes = {"primary_category": self.category}
		if owner:
			boxes["owning_business"] = self.owner
		changes = {"product": boxes}
		if kind == "dd_tool":
			changes["details"] = {"dd_material": "Steel"}
		simple.save(made, changes)
		return made

	def linked(self, item=0, label="", values=None):
		return {"values": values or {}, "erp_item": self.items[item], "label": label}

	def pressed(self, name="Details hammer", item=0):
		made = self.filled(name)
		details_done.press(made, [self.linked(item)], "1 piece")
		return made

	def versions(self, name):
		return frappe.get_all(
			VERSION, {"product_model": name}, ["name", "sku_code", "erp_item"], order_by="creation asc"
		)

	def company_skus(self, name):
		return frappe.get_all(
			COMPANY_SKU,
			{"sku": ["in", [row.name for row in self.versions(name)] or [""]]},
			["sku", "company", "code", "enabled"],
			order_by="creation asc",
		)

	def record(self, name):
		return frappe.db.get_value(
			PRODUCT, name, ["editorial_state", "details_done_by", "details_done_on"], as_dict=True
		)

	def let_the_pim_make_items(self, editors=0):
		frappe.set_user("Administrator")
		for unit in ("Nos", "Meter"):
			ensure_uom(unit)
		for field, value in {
			"make_erp_items": 1,
			"editors_make_erp_items": editors,
			"new_item_group": leaf_item_group(),
			"new_item_stock_uom": "Nos",
			"items_need_cost_centre": 0,
		}.items():
			frappe.db.set_single_value("PIM Settings", field, value)
		frappe.set_user(self.editor)

	# ---- what is missing

	def test_what_is_missing_is_listed_and_nothing_is_done(self):
		name = simple.add_product("Details chisel", "dd_tool")["name"]
		before = (_counter(), frappe.db.count(VERSION), frappe.db.count(COMPANY_SKU))
		left = details_done.still_needed(name)
		self.assertEqual(
			[(row["part"], row["text"]) for row in left],
			[
				("basics", "Choose a category"),
				("details", "Fill in Material"),
				("versions", "Choose its stock item"),
				("general", "Choose the business that owns the goods"),
			],
		)
		with self.assertRaises(frappe.ValidationError) as refused:
			details_done.press(name)
		message = str(refused.exception)
		for text, part in (
			("Choose a category", "Category and brand"),
			("Fill in Material", "Details"),
			("Choose its stock item", "Stock item"),
			("Choose the business that owns the goods", "General details"),
		):
			self.assertIn(f"<li>{text}, under {part}</li>", message)
		self.assertEqual((_counter(), frappe.db.count(VERSION), frappe.db.count(COMPANY_SKU)), before)
		record = self.record(name)
		self.assertEqual(
			(record.editorial_state, record.details_done_by, record.details_done_on), ("Draft", None, None)
		)
		# Words, pictures and the text for the shops are not asked for: the page still lists them.
		self.assertTrue(simple.product(name)["left"])

	def test_one_missing_thing_keeps_back_even_the_versions_put_in(self):
		name = self.filled(owner=False)
		before = _counter()
		with self.assertRaises(frappe.ValidationError) as refused:
			details_done.press(name, [self.linked()], "1 piece")
		self.assertIn("Choose the business that owns the goods", str(refused.exception))
		self.assertNotIn("stock item", str(refused.exception))
		self.assertEqual(self.versions(name), [])
		self.assertEqual(_counter(), before)
		self.assertEqual(self.record(name).editorial_state, "Draft")

	def test_a_product_with_choices_needs_at_least_one_version(self):
		name = self.filled("Details paint", "dd_paint")
		self.assertEqual(
			[(row["part"], row["text"]) for row in details_done.still_needed(name)],
			[("versions", "Add the versions you sell")],
		)
		with self.assertRaises(frappe.ValidationError) as refused:
			details_done.press(name)
		self.assertIn("Add the versions you sell, under Sizes, colours and stock", str(refused.exception))

	# ---- the press

	def test_the_press_on_a_new_product_does_all_of_it(self):
		name = self.filled()
		before = _counter()
		untouched = _money_and_stock()
		items = frappe.db.count("Item")
		answer = details_done.press(name, [self.linked()], "1 piece")
		self.assertTrue(answer["first"])
		# The version came into being as its own button makes it: one PIM code, sold by the one.
		(version,) = self.versions(name)
		self.assertTrue(CODE_PATTERN.match(version.sku_code))
		self.assertEqual(version.erp_item, self.items[0])
		offers = frappe.get_all(
			"PIM Sellable Offer", {"sku": version.name}, ["display_label", "quantity", "enabled"]
		)
		self.assertEqual(
			[(row.display_label, row.quantity, row.enabled) for row in offers], [("1 piece", 1, 1)]
		)
		# The business that owns the goods has its own code, the next of the same counter.
		(given,) = self.company_skus(name)
		self.assertEqual((given.sku, given.company, given.enabled), (version.name, self.owner, 1))
		self.assertTrue(CODE_PATTERN.match(given.code))
		self.assertNotEqual(given.code, version.sku_code)
		self.assertEqual(_counter(), before + 2)
		# The review's own first step, and who pressed and when.
		record = self.record(name)
		self.assertEqual(record.editorial_state, "Enrichment")
		self.assertEqual(record.details_done_by, self.editor)
		self.assertTrue(record.details_done_on)
		self.assertEqual(
			answer["did"],
			[
				"The general details are marked as done.",
				"1 version was saved.",
				f"{self.owner} sells it under the company SKU {given.code}.",
				"On the full form its state is now Enrichment.",
			],
		)
		# The page shows it from then on.
		general = answer["product"]["general"]
		self.assertTrue(general["done"]["on"])
		self.assertEqual(general["done"]["by"], "PIM Editor")
		self.assertEqual(
			general["company_skus"],
			{version.name: [{"company": self.owner, "code": given.code, "owner": True, "packs": []}]},
		)
		self.assertEqual(general["without_code"], 0)
		# No Item was made (the switch is off), and no price, no stock.
		self.assertEqual(frappe.db.count("Item"), items)
		self.assertEqual(_money_and_stock(), untouched)

	def test_pressing_twice_changes_nothing(self):
		name = self.pressed()
		first = self.record(name)
		before = (_counter(), self.versions(name), self.company_skus(name))
		answer = details_done.press(name)
		self.assertFalse(answer["first"])
		self.assertEqual(answer["did"], ["Nothing was missing: every version has its company SKU already."])
		# Somebody else pressing later does not become the one who did it.
		frappe.set_user(self.manager)
		self.assertFalse(details_done.press(name)["first"])
		self.assertEqual((_counter(), self.versions(name), self.company_skus(name)), before)
		self.assertEqual(self.record(name), first)

	def test_a_version_added_later_gets_its_code_at_the_next_press(self):
		name = self.filled("Details paint", "dd_paint")
		details_done.press(name, [self.linked(0, "Red", {"dd_colour": self.red})], "1 tin")
		(red,) = self.company_skus(name)
		simple.add_versions(name, [self.linked(1, "Blue", {"dd_colour": self.blue})], "1 tin")
		# Adding a version is as it was: it gives no company SKU by itself, and the page says one is missing.
		self.assertEqual(len(self.company_skus(name)), 1)
		self.assertEqual(simple.product(name)["general"]["without_code"], 1)
		answer = details_done.press(name)
		self.assertEqual(answer["did"], [f"{self.owner} got its company SKU for 1 version."])
		kept, new = self.company_skus(name)
		self.assertEqual(kept, red)
		self.assertEqual(new.company, self.owner)
		self.assertEqual(len({red.code, new.code, *[row.sku_code for row in self.versions(name)]}), 4)
		self.assertEqual(answer["product"]["general"]["without_code"], 0)

	def test_one_version_that_cannot_be_saved_stops_the_whole_press(self):
		taken = self.pressed("Details mallet", item=0)
		self.assertEqual(len(self.versions(taken)), 1)
		name = self.filled("Details paint", "dd_paint")
		before = (_counter(), frappe.db.count(VERSION), frappe.db.count(COMPANY_SKU))
		rows = [
			self.linked(1, "Red", {"dd_colour": self.red}),
			# The stock item of another product: this row is refused.
			self.linked(0, "Blue", {"dd_colour": self.blue}),
		]
		with self.assertRaises(frappe.ValidationError) as refused:
			details_done.press(name, rows, "1 tin")
		self.assertIn("is already item", str(refused.exception))
		self.assertIn("Use that item, or choose another ERPNext Item.</li>", str(refused.exception))
		self.assertEqual((_counter(), frappe.db.count(VERSION), frappe.db.count(COMPANY_SKU)), before)
		record = self.record(name)
		self.assertEqual((record.editorial_state, record.details_done_on), ("Draft", None))

	# ---- stock items: no earlier and no differently

	def test_with_the_switch_off_the_press_makes_no_stock_item(self):
		name = self.filled()
		items = frappe.db.count("Item")
		left = details_done.still_needed(name, ONE)
		self.assertEqual([row["part"] for row in left], ["versions"])
		self.assertIn("The PIM does not make stock items on this site", left[0]["text"])
		with self.assertRaises(frappe.ValidationError):
			details_done.press(name, ONE, "1 piece")
		self.assertEqual(frappe.db.count("Item"), items)
		self.assertEqual(self.versions(name), [])
		self.assertEqual(self.record(name).details_done_on, None)

	def test_with_the_switch_on_an_editor_it_is_not_made_for_still_picks_one(self):
		self.let_the_pim_make_items(editors=0)
		name = self.filled()
		items = frappe.db.count("Item")
		left = details_done.still_needed(name, ONE)
		self.assertIn("ask a PIM Manager to add it", left[0]["text"])
		with self.assertRaises(frappe.ValidationError):
			details_done.press(name, ONE, "1 piece")
		self.assertEqual(frappe.db.count("Item"), items)
		self.assertEqual(self.versions(name), [])

	def test_with_the_switch_on_the_item_is_made_as_the_versions_button_makes_it(self):
		self.let_the_pim_make_items(editors=1)
		name = self.filled()
		items = frappe.db.count("Item")
		untouched = _money_and_stock()
		self.assertEqual(details_done.still_needed(name, ONE), [])
		answer = details_done.press(name, ONE, "1 metre", "Meter")
		(version,) = self.versions(name)
		self.assertEqual(frappe.db.count("Item"), items + 1)
		# The Item carries the PIM code, as before (D32). The company's code is a second one.
		self.assertEqual(version.erp_item, version.sku_code)
		self.assertEqual(frappe.db.get_value("Item", version.erp_item, "stock_uom"), "Meter")
		self.assertEqual(frappe.db.get_value(VERSION, version.name, "item_made_by_pim"), 1)
		(given,) = self.company_skus(name)
		self.assertNotEqual(given.code, version.erp_item)
		self.assertFalse(frappe.db.exists("Item", given.code))
		self.assertEqual(_money_and_stock(), untouched)
		self.assertEqual(answer["product"]["general"]["company_skus"][version.name][0]["code"], given.code)

	# ---- goods that expire (D70): advice beside the press, never a reason to refuse it

	def drinks(self, on=1):
		frappe.set_user("Administrator")
		if not frappe.db.exists("PIM Product Family", "drinks"):
			make_family("drinks", "Drinks", [])
		frappe.db.set_single_value("PIM Settings", batches.SWITCH, on)
		# ERPNext's own tick, so that the page has nothing to say about it.
		frappe.db.set_single_value("Stock Settings", "enable_serial_and_batch_no_for_item", 1)
		frappe.set_user(self.editor)

	def test_advice_about_batches_stands_beside_the_press_and_never_stops_it(self):
		self.drinks()
		name = self.filled("Details juice", kind="drinks")
		before = simple.product(name)["general"]["batches"]
		self.assertEqual([row["key"] for row in before], ["why", "no_item"])
		# It is no part of what the press asks for, before or after.
		self.assertEqual(details_done.still_needed(name, [self.linked(0)]), [])
		answer = details_done.press(name, [self.linked(0)], "1 piece")
		self.assertTrue(answer["first"])
		self.assertEqual(self.record(name).details_done_by, self.editor)
		self.assertNotIn("batch", json.dumps(answer["did"]).lower())
		# The page that comes back names the stock item that is still to tick, and who can.
		why, tick = answer["product"]["general"]["batches"]
		self.assertEqual((why["key"], tick["key"]), ("why", "tick"))
		self.assertIn(f"on the stock item {self.items[0]} before the first goods come in", tick["text"])
		self.assertIn("Ask whoever looks after stock", tick["who"])
		# The PIM ticked nothing on the Item: a person does.
		self.assertEqual(
			frappe.db.get_value("Item", self.items[0], ["has_batch_no", "has_expiry_date"]), (0, 0)
		)
		# A Reviewer, who cannot press, reads the section without it.
		frappe.set_user(self.reviewer)
		self.assertEqual(simple.product(name)["general"]["batches"], [])

	def test_an_item_the_pim_makes_at_the_press_is_not_ticked_and_the_page_says_so(self):
		self.drinks()
		self.let_the_pim_make_items(editors=1)
		name = self.filled("Details made juice", kind="drinks")
		answer = details_done.press(name, ONE, "1 piece", "Nos")
		(version,) = self.versions(name)
		self.assertEqual(frappe.db.get_value(VERSION, version.name, "item_made_by_pim"), 1)
		self.assertEqual(
			frappe.db.get_value("Item", version.erp_item, ["has_batch_no", "has_expiry_date"]), (0, 0)
		)
		tick = answer["product"]["general"]["batches"][1]
		self.assertIn(f"on the stock item {version.erp_item} before the first goods come in", tick["text"])

	def test_with_the_batches_switch_off_the_press_and_its_page_are_what_they_were(self):
		self.drinks(on=0)
		name = self.filled("Details quiet juice", kind="drinks")
		self.assertEqual(simple.product(name)["general"]["batches"], [])
		answer = details_done.press(name, [self.linked(0)], "1 piece")
		self.assertEqual(answer["product"]["general"]["batches"], [])
		self.assertEqual(answer["product"]["batches"], [])

	# ---- who may press

	def test_a_reviewer_and_a_viewer_may_not_press(self):
		name = self.filled()
		for user in (self.reviewer, self.viewer):
			frappe.set_user(user)
			self.assertFalse(simple.product(name)["general"]["can_press"])
			with self.assertRaises(frappe.PermissionError):
				details_done.press(name, [self.linked()], "1 piece")
		frappe.set_user(self.editor)
		self.assertEqual(self.versions(name), [])
		self.assertEqual(self.record(name).details_done_on, None)

	def test_a_manager_presses_and_the_state_moves_only_where_the_review_lets_it(self):
		name = self.filled()
		frappe.set_user(self.manager)
		expected = (
			"Enrichment" if "Begin Enrichment" in simple._actions(frappe.get_doc(PRODUCT, name)) else "Draft"
		)
		answer = details_done.press(name, [self.linked()], "1 piece")
		record = self.record(name)
		self.assertEqual(record.editorial_state, expected)
		self.assertEqual(record.details_done_by, self.manager)
		self.assertEqual(len(self.company_skus(name)), 1)
		self.assertEqual(
			"On the full form its state is now Enrichment." in answer["did"], expected == "Enrichment"
		)

	def test_an_approved_product_keeps_its_state_its_approval_and_its_date(self):
		name = self.filled("Details approved")
		simple.save(name, {"text": {"short_description": "A hammer.", "long_description": "One."}})
		frappe.set_user("Administrator")
		code = re.sub(r"\W+", "_", name.lower())
		asset = make_media_asset(f"dd_{code}", name, file=make_private_file(f"dd-{code}.png").name)
		make_product_media(name, asset.name, "primary_image")
		frappe.set_user(self.editor)
		simple.add_versions(name, [self.linked()], "1 piece")
		simple.send_for_check(name)
		frappe.set_user(self.reviewer)
		simple.pass_product(name)
		frappe.set_user(self.manager)
		simple.pass_product(name)
		fields = [
			"editorial_state",
			"editorial_revision",
			"reviewed_revision",
			"approved_revision",
			"approved_by",
			"modified",
			"modified_by",
		]
		before = frappe.db.get_value(PRODUCT, name, fields, as_dict=True)
		self.assertEqual(before.editorial_state, "Approved")
		frappe.set_user(self.editor)
		# Versions cannot be put in any more, and nothing is half done.
		with self.assertRaises(frappe.ValidationError):
			details_done.press(name, [self.linked(1)], "1 piece")
		self.assertEqual(self.company_skus(name), [])
		answer = details_done.press(name)
		self.assertTrue(answer["first"])
		self.assertEqual(len(self.company_skus(name)), 1)
		self.assertEqual(frappe.db.get_value(PRODUCT, name, fields, as_dict=True), before)
		self.assertEqual(self.record(name).details_done_by, self.editor)
		self.assertEqual(answer["product"]["stage"]["key"], "approved")

	# ---- who and when

	def test_who_and_when_are_never_typed_and_never_copied(self):
		name = self.filled()
		frappe.set_user("Administrator")
		doc = frappe.get_doc(PRODUCT, name)
		doc.details_done_by = self.viewer
		doc.details_done_on = "2026-01-01 08:00:00"
		doc.save()
		self.assertEqual(self.record(name).details_done_on, None)
		self.assertEqual(self.record(name).details_done_by, None)
		new = frappe.get_doc(
			{
				"doctype": PRODUCT,
				"product_name": "Details typed",
				"product_family": "dd_tool",
				"details_done_by": self.viewer,
				"details_done_on": "2026-01-01 08:00:00",
			}
		).insert()
		self.assertEqual((new.details_done_by, new.details_done_on), (None, None))
		frappe.set_user(self.editor)
		details_done.press(name, [self.linked()], "1 piece")
		pressed = self.record(name)
		frappe.set_user("Administrator")
		doc = frappe.get_doc(PRODUCT, name)
		doc.details_done_by = self.viewer
		doc.details_done_on = None
		doc.save()
		self.assertEqual(self.record(name).details_done_by, self.editor)
		self.assertEqual(self.record(name).details_done_on, pressed.details_done_on)
		copy = frappe.copy_doc(frappe.get_doc(PRODUCT, name), ignore_no_copy=False)
		self.assertEqual((copy.details_done_by, copy.details_done_on), (None, None))

	def test_the_general_details_can_be_changed_afterwards_as_before(self):
		name = self.pressed()
		pressed = self.record(name)
		simple.save(
			name, {"product": {"product_name": "Details hammer, large"}, "details": {"dd_material": "Brass"}}
		)
		self.assertEqual(frappe.db.get_value(PRODUCT, name, "product_name"), "Details hammer, large")
		after = self.record(name)
		self.assertEqual(
			(after.details_done_by, after.details_done_on), (pressed.details_done_by, pressed.details_done_on)
		)
		self.assertEqual(after.editorial_state, "Enrichment")
		self.assertEqual(len(self.company_skus(name)), 1)

	# ---- whose goods

	def test_the_owner_is_the_product_s_or_the_one_of_pim_settings(self):
		frappe.set_user("Administrator")
		frappe.db.set_single_value("PIM Settings", "default_owning_business", self.other)
		frappe.set_user(self.editor)
		usual = self.filled("Details usual", owner=False)
		self.assertEqual(details_done.still_needed(usual, [self.linked(0)]), [])
		self.assertFalse(simple.product(usual)["general"]["owner_needed"])
		details_done.press(usual, [self.linked(0)], "1 piece")
		self.assertEqual([row.company for row in self.company_skus(usual)], [self.other])
		own = self.filled("Details own")
		details_done.press(own, [self.linked(1)], "1 piece")
		self.assertEqual([row.company for row in self.company_skus(own)], [self.owner])

	def test_the_page_asks_for_the_owner_only_while_nobody_is_known(self):
		name = self.filled(owner=False)
		general = simple.product(name)["general"]
		self.assertTrue(general["owner_needed"])
		self.assertIn(self.owner, general["companies"])
		self.assertIsNone(general["done"])
		self.assertFalse(general["can_add_company"])
		frappe.set_user(self.viewer)
		general = simple.product(name)["general"]
		self.assertEqual((general["owner_needed"], general["companies"]), (False, []))
		frappe.set_user(self.editor)
		simple.save(name, {"product": {"owning_business": self.owner}})
		general = simple.product(name)["general"]
		# Answered, and not asked for again: it can still be changed until the press gives the codes.
		self.assertEqual((general["owner_needed"], general["owner_open"]), (False, True))
		self.assertEqual(general["owner"], self.owner)
		self.assertIn(self.other, general["companies"])
		frappe.set_user(self.manager)
		general = simple.product(name)["general"]
		self.assertTrue(general["can_add_company"])
		self.assertIn(self.other, general["companies"])

	def test_the_owner_can_be_changed_until_the_press_gives_the_codes(self):
		name = self.filled("Details changed owner")
		simple.save(name, {"product": {"owning_business": self.other}})
		self.assertEqual(simple.product(name)["general"]["owner"], self.other)
		details_done.press(name, [self.linked(0)], "1 piece")
		self.assertEqual([row.company for row in self.company_skus(name)], [self.other])
		general = simple.product(name)["general"]
		self.assertEqual((general["owner_open"], general["companies"]), (False, []))
		# Whoever may not press is offered nothing to change.
		other = self.filled("Details for a reader")
		frappe.set_user(self.viewer)
		general = simple.product(other)["general"]
		self.assertEqual((general["owner_open"], general["companies"]), (False, []))

	def test_a_manager_adds_a_company_that_sells_a_version(self):
		name = self.pressed()
		(version,) = self.versions(name)
		with self.assertRaises(frappe.PermissionError):
			company_skus.add_company(name, version.name, self.other)
		frappe.set_user(self.manager)
		answer = company_skus.add_company(name, version.name, self.other)
		rows = answer["product"]["general"]["company_skus"][version.name]
		self.assertEqual(
			[(row["company"], row["owner"]) for row in rows], [(self.owner, True), (self.other, False)]
		)
		self.assertEqual(answer["code"], rows[1]["code"])
		# Asking again gives the same code, and a company that was switched off comes back with it.
		self.assertEqual(company_skus.add_company(name, version.name, self.other)["code"], answer["code"])
		record = frappe.db.get_value(COMPANY_SKU, {"code": answer["code"]}, "name")
		doc = frappe.get_doc(COMPANY_SKU, record)
		doc.enabled = 0
		doc.save()
		self.assertEqual(len(simple.product(name)["general"]["company_skus"][version.name]), 1)
		self.assertEqual(company_skus.add_company(name, version.name, self.other)["code"], answer["code"])
		self.assertEqual(len(simple.product(name)["general"]["company_skus"][version.name]), 2)
		# Several versions are named at once, each once, and an empty choice is asked about.
		again = company_skus.add_company(name, frappe.as_json([version.name, version.name]), self.other)
		self.assertEqual(again["codes"], [answer["code"]])
		with self.assertRaises(frappe.ValidationError):
			company_skus.add_company(name, "[]", self.other)
		# A version of another product is not reached through this one.
		other = self.filled("Details other")
		with self.assertRaises(frappe.DoesNotExistError):
			company_skus.add_company(other, version.name, self.other)
		with self.assertRaises(frappe.DoesNotExistError):
			company_skus.add_company(name, ["no such version"], self.other)


class TestGeneralDetailsSource(PIMTestCase):
	def test_what_changes_something_is_a_post_and_no_check_is_lifted(self):
		from pathlib import Path

		from cetech_pim.services import till, twins

		posts = {}
		for module in (details_done, company_skus, till, twins):
			source = Path(module.__file__).read_text(encoding="utf-8")
			posts[module.__name__.rsplit(".", 1)[-1]] = set(
				re.findall(r'@frappe\.whitelist\(methods=\["POST"\]\)\n(?:@done_afresh\n)?def (\w+)', source)
			)
			for lifted in ("ignore_permissions", "ignore_validate", "ignore_links", "ignore_mandatory"):
				self.assertNotIn(lifted, source, module.__name__)
		self.assertEqual(
			posts, {"details_done": {"press"}, "company_skus": {"add_company"}, "till": set(), "twins": set()}
		)
		# The two that only read from ERPNext and the catalogue have nothing that writes.
		for module in (till, twins):
			source = Path(module.__file__).read_text(encoding="utf-8")
			for writing in (
				".insert(",
				".save(",
				"set_value",
				"db_insert",
				"db_set",
				"frappe.db.sql",
				".delete(",
			):
				self.assertNotIn(writing, source, module.__name__)
