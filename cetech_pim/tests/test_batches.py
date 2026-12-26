# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Which goods need a batch number and an expiry date, said before the first stock (D70)."""

import inspect
import json
from unittest.mock import patch

import frappe
from frappe.utils import getdate

from cetech_pim.pim.report.pim_items_without_batches.pim_items_without_batches import execute
from cetech_pim.services import batches, product_kinds, simple
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	ensure_language,
	make_attribute,
	make_family,
	make_group,
	make_item,
	make_model,
	make_sku,
	make_user,
)

# The table of docs/plans/BATCHES_AND_EXPIRY.md in CETECH-ERPNext, each group with one kind of it.
TABLE = {
	"food": ("food_packaged", "drinks", "baby_food", "animal_feed"),
	"health": ("medicines", "supplements", "medical_consumables", "medical_checked"),
	"cosmetics": ("cosmetics_makeup", "skin_hair_care", "hair_colour_relaxer"),
	"chemicals": ("pest_control", "solvents_chemicals", "cleaning_products"),
	"short_life": ("adhesives_sealants", "paint", "cement_masonry"),
	"safety": ("device_batteries", "car_batteries", "chargers_power_strips", "gas_parts", "safety_gear"),
	"plants": ("plants_seeds",),
}


def switch(on=1):
	frappe.db.set_single_value("PIM Settings", batches.SWITCH, on)


def activate(on=1):
	frappe.db.set_single_value("Stock Settings", "enable_serial_and_batch_no_for_item", on)


def warehouse():
	usable = {"is_group": 0, "disabled": 0, "warehouse_type": ["is", "not set"]}
	return frappe.db.get_value("Warehouse", usable) or frappe.db.get_value(
		"Warehouse", {**usable, "company": new_company()}
	)


def new_company():
	"""For a site with ERPNext installed but never set up, as GitHub's is: the records ERPNext's set-up
	wizard makes, and a company with its warehouses, accounts and year."""
	from erpnext.setup.setup_wizard.operations.install_fixtures import install

	if not frappe.db.exists("Stock Entry Type", "Material Receipt"):
		install("Ghana")
	frappe.db.set_value("Currency", "GHS", "enabled", 1)
	company = frappe.get_doc(
		{
			"doctype": "Company",
			"company_name": "PIM Batches Test Co",
			"abbr": "PBTC",
			"default_currency": "GHS",
			"country": "Ghana",
			"create_chart_of_accounts_based_on": "Standard Template",
			"chart_of_accounts": "Standard",
		}
	).insert(ignore_permissions=True)
	year = getdate().year
	if not frappe.db.exists("Fiscal Year", {"year_start_date": f"{year}-01-01"}):
		frappe.get_doc(
			{
				"doctype": "Fiscal Year",
				"year": f"PIM {year}",
				"year_start_date": f"{year}-01-01",
				"year_end_date": f"{year}-12-31",
			}
		).insert(ignore_permissions=True)
	return company.name


def receive(item, **row):
	where = warehouse()
	entry = frappe.get_doc(
		{
			"doctype": "Stock Entry",
			"stock_entry_type": "Material Receipt",
			"purpose": "Material Receipt",
			"company": frappe.db.get_value("Warehouse", where, "company"),
			"items": [{"item_code": item, "qty": 5, "t_warehouse": where, "basic_rate": 1, **row}],
		}
	)
	entry.insert()
	entry.submit()
	return entry


class TestTheMarks(PIMTestCase):
	def test_every_code_is_a_real_kind_and_stands_once(self):
		codes = [kind for group in batches.groups() for kind in group["kinds"]]
		self.assertEqual(set(codes) - set(product_kinds.kinds()), set())
		self.assertEqual(len(codes), len(set(codes)))

	def test_the_groups_of_the_table_are_covered(self):
		groups = {group["code"]: group for group in batches.groups()}
		self.assertEqual(set(groups), set(TABLE))
		for code, wanted in TABLE.items():
			self.assertLessEqual(set(wanted), set(groups[code]["kinds"]), code)
			self.assertEqual(groups[code]["batch"], "short_life" if code == "short_life" else "always")
			self.assertLessEqual(set(groups[code]["kinds"].values()), {"yes", "where_printed"})
		for code in ("food", "health", "cosmetics", "plants"):
			self.assertEqual({groups[code]["kinds"][kind] for kind in TABLE[code]}, {"yes"}, code)

	def test_what_the_table_leaves_out_needs_none(self):
		for kind in ("hand_tools", "fasteners", "cables", "furniture", "clothing", None):
			self.assertIsNone(batches.needs(kind), kind)

	def test_paint_glue_and_cement_need_one_only_when_they_keep_under_two_years(self):
		for kind in TABLE["short_life"]:
			self.assertTrue(batches.needs(kind).ask)
			self.assertTrue(batches.needs(kind, 23).expiry)
			self.assertIsNone(batches.needs(kind, 24))

	def test_erpnext_still_asks_the_same_documents(self):
		"""A new ERPNext that reads more documents before it refuses fails here."""
		from erpnext.stock.doctype.item.item import Item

		source = inspect.getsource(Item._get_linked_submitted_documents).split('if "is_stock_item"')[0]
		read = {line.strip(' \t",') for line in source.splitlines() if line.strip().endswith(' Item",')}
		read |= {"Stock Entry Detail"} if "Stock Entry Detail" in source else set()
		self.assertEqual(read, {*batches.STOCK_DOCUMENTS, "Sales Invoice Item", "Purchase Invoice Item"})


class TestBatches(PIMTestCase):
	def setUp(self):
		super().setUp()
		ensure_language("en-GH")
		if not frappe.db.exists("PIM Product Family", "drinks"):
			make_family("drinks", "Drinks", [])
		if not frappe.db.exists("PIM Product Family", "gas_parts"):
			make_family("gas_parts", "Gas fittings", [])
		self.manager = make_user("batches.manager@example.com", "PIM Manager").name
		self.editor = make_user("batches.editor@example.com", "PIM Editor").name
		switch()
		activate()

	def product(self, code, family="drinks", **item):
		model = make_model(code, code, family).name
		item = make_item(f"{code}-ITEM", **item).name
		make_sku(model, item)
		return model, item

	def lines(self, product, user=None):
		frappe.set_user(user or self.manager)
		try:
			return simple.product(product)["batches"]
		finally:
			frappe.set_user("Administrator")

	def report(self, **filters):
		frappe.set_user(self.manager)
		try:
			_columns, rows, message = execute(filters)
		finally:
			frappe.set_user("Administrator")
		return {row["item"]: row for row in rows}, message

	def test_the_switch_starts_off_and_then_nothing_is_said_or_listed(self):
		self.assertEqual(frappe.get_meta("PIM Settings").get_field(batches.SWITCH).default, "0")
		product, _item = self.product("bat_off")
		switch(0)
		self.assertEqual(self.lines(product), [])
		rows, message = self.report()
		self.assertEqual(rows, {})
		self.assertIn("is not ticked in PIM Settings", message)

	def test_an_item_without_stock_can_still_be_ticked_and_then_nothing_is_said(self):
		product, item = self.product("bat_new")
		before = frappe.db.get_value("Item", item, ["has_batch_no", "modified"])
		text = " ".join(self.lines(product))
		self.assertIn(f"No stock has moved yet for {item}", text)
		self.assertIn("tick Has Batch No and Has Expiry Date", text)
		self.assertEqual(self.report()[0][item]["stock_moved"], 0)
		self.assertEqual(frappe.db.get_value("Item", item, ["has_batch_no", "modified"]), before)
		doc = frappe.get_doc("Item", item)
		doc.update({"has_batch_no": 1, "has_expiry_date": 1})
		doc.save()
		self.assertEqual(self.lines(product), [])
		self.assertNotIn(item, self.report()[0])

	def test_an_item_with_stock_needs_a_new_item_as_erpnext_says(self):
		product, item = self.product("bat_moved")
		entry = receive(item)
		text = " ".join(self.lines(product))
		self.assertIn(f"Stock has already moved for {item}", text)
		self.assertIn("A new Item with Has Batch No and Has Expiry Date ticked is needed", text)
		self.assertNotIn("No stock has moved", text)
		self.assertEqual(self.report()[0][item]["stock_moved"], 1)
		self.assertIn(item, self.report(stock_moved="1")[0])
		self.assertNotIn(item, self.report(stock_moved="0")[0])
		doc = frappe.get_doc("Item", item)
		doc.has_batch_no = 1
		with self.assertRaisesRegex(frappe.ValidationError, "existing submitted transactions"):
			doc.save()
		# Once the only entry is cancelled, ERPNext takes the tick again, and so does the page.
		entry.cancel()
		self.assertIn("No stock has moved yet", " ".join(self.lines(product)))
		doc.reload()
		doc.has_batch_no = 1
		doc.save()

	def test_a_draft_entry_has_moved_nothing(self):
		_product, item = self.product("bat_draft")
		with patch("frappe.model.document.Document.submit"):
			receive(item)
		self.assertEqual(batches.stock_moved([item]), set())

	def test_the_date_can_be_added_when_the_batches_are_there(self):
		product, item = self.product("bat_date", has_batch_no=1, create_new_batch=1)
		receive(item)
		text = " ".join(self.lines(product))
		self.assertIn("has batches but no expiry date", text)
		self.assertNotIn("new Item", text)
		doc = frappe.get_doc("Item", item)
		doc.update({"has_expiry_date": 1, "create_new_batch": 0})
		doc.save()
		self.assertEqual(self.lines(product), [])

	def test_ticked_as_the_page_says_erpnext_asks_for_the_batch_and_the_date(self):
		"""Automatically Create New Batch unticked: ERPNext makes up neither the number nor the date."""
		_product, item = self.product("bat_asks", has_batch_no=1, has_expiry_date=1)
		with self.assertRaises(frappe.ValidationError):
			receive(item)
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc({"doctype": "Batch", "item": item, "batch_id": "BAT-NO-DATE"}).insert()
		frappe.get_doc(
			{"doctype": "Batch", "item": item, "batch_id": "BAT-DATED", "expiry_date": "2099-01-01"}
		).insert()
		receive(item, batch_no="BAT-DATED", use_serial_batch_fields=1)
		self.assertEqual(batches.stock_moved([item]), {item})

	def test_where_a_date_is_not_always_printed_only_the_batch_is_asked_for(self):
		product, item = self.product("bat_gas", "gas_parts")
		text = " ".join(self.lines(product))
		self.assertIn("tick Has Batch No before", text)
		self.assertNotIn("Has Expiry Date", text)
		self.assertEqual(self.report()[0][item]["needs"], "Batch number")
		frappe.db.set_value("Item", item, "has_batch_no", 1)
		self.assertEqual(self.lines(product), [])

	def test_it_says_when_erpnext_does_not_allow_batches_yet_and_changes_no_setting(self):
		product, _item = self.product("bat_inactive")
		activate(0)
		self.assertIn("Activate Serial / Batch No for Item", " ".join(self.lines(product)))
		self.assertIn("Activate Serial / Batch No for Item", self.report()[1])
		self.assertFalse(batches.activated())

	def test_a_product_without_an_item_says_what_to_tick_when_it_is_made(self):
		product = make_model("bat_none", "bat_none", "drinks").name
		self.assertIn("When its stock item is made", " ".join(self.lines(product)))

	def test_goods_that_keep_two_years_need_nothing_and_an_unknown_time_is_asked_for(self):
		if not frappe.db.exists("PIM Attribute", batches.KEEPS_FOR):
			make_attribute(
				batches.KEEPS_FOR, "Keeps for, in months", make_group("bat", "Bat").name, "Integer"
			)
		if not frappe.db.exists("PIM Product Family", "paint"):
			make_family("paint", "Paint", [{"attribute": batches.KEEPS_FOR}])
		product, item = self.product("bat_paint", "paint")
		self.assertIn("Fill in Keeps for", " ".join(self.lines(product)))
		self.assertEqual(self.report()[0][item]["needs"], "Not known yet")
		doc = frappe.get_doc("PIM Product Model", product)
		doc.append("attribute_values", {"attribute": batches.KEEPS_FOR, "value_integer": 12})
		doc.save()
		self.assertIn("Has Expiry Date", " ".join(self.lines(product)))
		doc.attribute_values[0].value_integer = 36
		doc.save()
		self.assertEqual(self.lines(product), [])
		self.assertNotIn(item, self.report()[0])

	def test_other_goods_and_things_without_stock_are_left_alone(self):
		make_family("bat_tools", "Bat tools", [])
		product, item = self.product("bat_tool", "bat_tools")
		service, thing = self.product("bat_service", is_stock_item=0)
		self.assertEqual(self.lines(product) + self.lines(service), [])
		rows, message = self.report()
		self.assertFalse({item, thing} & set(rows))
		self.assertIn("Bat tools", message)

	def test_the_family_s_own_kind_comes_before_its_code(self):
		make_family("bat_soft", "Soft drinks", [], ready_made_kind="drinks")
		product, item = self.product("bat_copy", "bat_soft")
		self.assertTrue(self.lines(product))
		self.assertIn(item, self.report()[0])

	def test_only_staff_who_can_act_see_it_and_only_a_manager_opens_the_list(self):
		product, _item = self.product("bat_who")
		self.assertEqual(self.lines(product, self.editor), [])
		roles = {row.role for row in frappe.get_doc("Report", "PIM Items Without Batches").roles}
		self.assertEqual(roles, {"PIM Manager", "System Manager"})
		# An editor for whom the PIM makes Items can act in time.
		for field, value in (("make_erp_items", 1), ("editors_make_erp_items", 1)):
			frappe.db.set_single_value("PIM Settings", field, value)
		self.assertTrue(self.lines(product, self.editor))

	def test_it_stands_in_nobody_s_way(self):
		product, _item = self.product("bat_free")
		page = simple.product(product)
		self.assertNotIn("batch", json.dumps([page["left"], page["later"], page["worth"]]).lower())


class TestAdviceForWhoeverPresses(PIMTestCase):
	"""D70 for whoever adds a product or presses General details are done (D73).

	That person is mostly not the one who can tick an Item, so the advice is short and says who can.
	It reads only, and it is never among the things the press asks for (`test_details_done`).
	"""

	def setUp(self):
		super().setUp()
		ensure_language("en-GH")
		for code, name in (("drinks", "Drinks"), ("gas_parts", "Gas fittings")):
			if not frappe.db.exists("PIM Product Family", code):
				make_family(code, name, [])
		self.editor = make_user("batch.advice.editor@example.test", "PIM Editor").name
		self.manager = make_user("batch.advice.manager@example.test", "PIM Manager").name
		self.reviewer = make_user("batch.advice.reviewer@example.test", "PIM Reviewer").name
		self.viewer = make_user("batch.advice.viewer@example.test", "PIM Viewer").name
		# An Editor who also looks after stock items in ERPNext.
		keeper = make_user("batch.advice.stock@example.test", "PIM Editor")
		keeper.add_roles("Item Manager")
		self.keeper = keeper.name
		switch()
		activate()

	def product(self, code, family="drinks", items=1, **item):
		model = make_model(code, code, family).name
		codes = [make_item(f"{code}-ITEM-{number}", **item).name for number in range(1, items + 1)]
		for item_code in codes:
			make_sku(model, item_code)
		return model, codes

	def page(self, product, user=None):
		frappe.set_user(user or self.editor)
		try:
			return simple.product(product)
		finally:
			frappe.set_user("Administrator")

	def advice(self, product, user=None):
		return self.page(product, user)["general"]["batches"]

	def test_with_the_switch_off_nothing_is_said_to_anybody(self):
		product, _items = self.product("adv_off")
		switch(0)
		for user in (self.editor, self.manager, self.keeper):
			self.assertEqual(self.advice(product, user), [])

	def test_an_editor_is_told_what_to_tick_before_the_first_goods_and_who_can(self):
		product, (item,) = self.product("adv_new")
		before = frappe.db.get_value("Item", item, ["has_batch_no", "has_expiry_date", "modified"])
		page = self.page(product)
		why, tick = page["general"]["batches"]
		self.assertEqual((why["key"], tick["key"]), ("why", "tick"))
		self.assertIn("so that old goods are not sold and a bad batch can be called back", why["text"])
		self.assertEqual(
			tick["text"],
			f"Tick Has Batch No and Has Expiry Date on the stock item {item} before the first goods come in, "
			"because ERPNext cannot switch batches on afterwards.",
		)
		self.assertEqual(
			tick["who"],
			"Your login cannot change a stock item. Ask whoever looks after stock to do it, on the Item in "
			"ERPNext under Inventory.",
		)
		# The longer note of the page stays with those who can act on it.
		self.assertEqual(page["batches"], [])
		self.assertTrue(self.page(product, self.manager)["batches"])
		# It stands with nothing that holds a product up.
		self.assertNotIn("batch", json.dumps([page["left"], page["later"], page["worth"]]).lower())
		# The PIM read the Item and ticked nothing.
		self.assertEqual(
			frappe.db.get_value("Item", item, ["has_batch_no", "has_expiry_date", "modified"]), before
		)
		# Once a person has ticked it, nothing more is said.
		frappe.db.set_value("Item", item, {"has_batch_no": 1, "has_expiry_date": 1})
		self.assertEqual(self.advice(product), [])

	def test_someone_who_may_change_items_in_erpnext_is_told_that_it_is_theirs_to_do(self):
		product, _items = self.product("adv_own")
		self.assertEqual(
			self.advice(product, self.keeper)[1]["who"],
			"You can do it: open the Item in ERPNext and look under Inventory.",
		)
		# A PIM Manager without that right in ERPNext asks, like an Editor.
		self.assertIn("Ask whoever looks after stock", self.advice(product, self.manager)[1]["who"])

	def test_several_stock_items_are_named_with_the_right_form_of_the_word(self):
		product, items = self.product("adv_two", items=2)
		tick = self.advice(product)[1]
		self.assertIn(
			f"on the stock items {items[0]}, {items[1]} before the first goods come in", tick["text"]
		)

	def test_once_stock_has_moved_it_says_that_it_is_too_late_and_what_to_do(self):
		product, (moved, fresh) = self.product("adv_moved", items=2)
		receive(moved)
		why, tick, late = self.advice(product)
		self.assertEqual((why["key"], tick["key"], late["key"]), ("why", "tick", "moved"))
		# The one without stock can still be ticked, and only that one is asked for.
		self.assertIn(f"the stock item {fresh} before the first goods come in", tick["text"])
		self.assertEqual(
			late["text"],
			f"Stock has already moved for the stock item {moved} without batches. It is too late to tick "
			"them there: ERPNext does not switch batches on once stock has moved.",
		)
		self.assertEqual(
			late["who"],
			"Ask whoever looks after stock for a new stock item with Has Batch No and Has Expiry Date "
			"ticked, and to move the stock to it. Until then, write down the supplier, batch and date of "
			"each delivery.",
		)
		# ERPNext says the same, to whoever tries.
		doc = frappe.get_doc("Item", moved)
		doc.has_batch_no = 1
		with self.assertRaisesRegex(frappe.ValidationError, "existing submitted transactions"):
			doc.save()
		frappe.db.set_value("Item", fresh, {"has_batch_no": 1, "has_expiry_date": 1})
		self.assertEqual([row["key"] for row in self.advice(product)], ["why", "moved"])

	def test_a_product_that_was_just_added_is_told_what_to_tick_when_its_stock_item_is_made(self):
		frappe.set_user(self.editor)
		try:
			made = simple.add_product("Advice orange juice", "drinks")
			# Adding answers as it always did: the page that opens says it.
			self.assertEqual(list(made), ["name"])
		finally:
			frappe.set_user("Administrator")
		why, later = self.advice(made["name"])
		self.assertEqual((why["key"], later["key"]), ("why", "no_item"))
		self.assertEqual(
			later["text"],
			"When its stock item is made, tick Has Batch No and Has Expiry Date on it before the first "
			"goods come in, because ERPNext cannot switch batches on afterwards.",
		)
		self.assertIn("Ask whoever looks after stock", later["who"])

	def test_where_a_date_is_not_always_printed_only_the_batch_is_asked_for(self):
		product, (item,) = self.product("adv_gas", "gas_parts")
		text = json.dumps(self.advice(product))
		self.assertIn(f"Tick Has Batch No on the stock item {item} before", text)
		self.assertNotIn("Expiry", text)

	def test_it_says_when_erpnext_does_not_allow_batches_yet(self):
		product, _items = self.product("adv_inactive")
		activate(0)
		rows = self.advice(product)
		self.assertEqual([row["key"] for row in rows], ["why", "tick", "activate"])
		self.assertIn("Activate Serial / Batch No for Item", rows[2]["text"])
		self.assertFalse(batches.activated())

	def test_paint_asks_first_how_long_it_keeps(self):
		if not frappe.db.exists("PIM Attribute", batches.KEEPS_FOR):
			make_attribute(
				batches.KEEPS_FOR, "Keeps for, in months", make_group("adv", "Adv").name, "Integer"
			)
		if not frappe.db.exists("PIM Product Family", "paint"):
			make_family("paint", "Paint", [{"attribute": batches.KEEPS_FOR}])
		product, _items = self.product("adv_paint", "paint")
		(row,) = self.advice(product)
		self.assertEqual(row["key"], "keeps_for")
		self.assertIn("Fill in Keeps for, in months, under Details", row["text"])
		doc = frappe.get_doc("PIM Product Model", product)
		doc.append("attribute_values", {"attribute": batches.KEEPS_FOR, "value_integer": 36})
		doc.save()
		self.assertEqual(self.advice(product), [])

	def test_a_missing_expiry_date_can_wait_and_is_left_to_the_page_s_own_note(self):
		product, _items = self.product("adv_date", has_batch_no=1, create_new_batch=1)
		self.assertEqual(self.advice(product), [])
		self.assertIn("has batches but no expiry date", " ".join(self.page(product, self.manager)["batches"]))

	def test_other_goods_and_people_who_cannot_press_are_told_nothing(self):
		make_family("adv_tools", "Adv tools", [])
		tool, _items = self.product("adv_tool", "adv_tools")
		service, _items = self.product("adv_service", is_stock_item=0)
		self.assertEqual(self.advice(tool) + self.advice(service), [])
		drink, _items = self.product("adv_who")
		for user in (self.reviewer, self.viewer):
			self.assertEqual(self.advice(drink, user), [])
