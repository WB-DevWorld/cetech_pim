# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Can the till sell it? (D73): read from ERPNext as a catalogue login, and nothing is written.

The tills, price lists, warehouses, prices and stock of these tests are plain rows put straight into
ERPNext's tables: a bare test site has no chart of accounts to make a real till with, and only a
few boxes of each are read.
"""

import json

import frappe
from frappe.utils import add_days, today

from cetech_pim.services import company_skus, details_done, simple, till
from cetech_pim.services.sku_codes import ensure_code_counter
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
	make_user,
)
from cetech_pim.tests.test_company_skus import company

PRODUCT = "PIM Product Model"
RATE = 123.45
COUNT = 7.5


def plain_row(doctype, name, **boxes):
	if name and frappe.db.exists(doctype, name):
		return name
	doc = frappe.new_doc(doctype)
	doc.update(boxes)
	if name:
		doc.name = name
	doc.db_insert()
	return doc.name


def warehouse(name, owner):
	return plain_row("Warehouse", name, warehouse_name=name, company=owner, is_group=0, disabled=0)


def price_list(name):
	return plain_row("Price List", name, price_list_name=name, currency="GHS", selling=1, enabled=1)


def pos_profile(name, owner, store, prices, disabled=0):
	return plain_row(
		"POS Profile",
		name,
		company=owner,
		warehouse=store,
		selling_price_list=prices,
		currency="GHS",
		disabled=disabled,
	)


def price(item, prices, rate=RATE, **more):
	boxes = {
		"item_code": item,
		"price_list": prices,
		"price_list_rate": rate,
		"selling": 1,
		"currency": "GHS",
	}
	return plain_row("Item Price", None, **{**boxes, **more})


def stock(item, store, count=COUNT):
	return plain_row("Bin", None, item_code=item, warehouse=store, actual_qty=count)


class TestCanTheTillSellIt(PIMTestCase):
	def setUp(self):
		super().setUp()
		ensure_language("en-GH")
		ensure_code_counter()
		self.owner = company("Till Owner Ltd", "TLOL")
		self.shop = company("Till Shop Ltd", "TLSL")
		self.store = warehouse("Till Counter Store - TLOL", self.owner)
		self.back = warehouse("Till Back Store - TLOL", self.owner)
		self.shop_store = warehouse("Till Shop Store - TLSL", self.shop)
		self.retail = price_list("Till Retail Prices")
		self.trade = price_list("Till Trade Prices")
		self.counter = pos_profile("Till Counter One", self.owner, self.store, self.retail)
		group = make_group("till_group", "Till")
		make_attribute("till_material", "Material", group.name, "Text")
		make_family("till_tool", "Till Tool", [{"attribute": "till_material"}])
		self.category = make_category("till_cat", "Till Tools").name
		self.item = make_item("TILL-ITEM-0").name
		self.editor = make_user("till.editor@example.test", "PIM Editor").name
		self.manager = make_user("till.manager@example.test", "PIM Manager").name
		self.viewer = make_user("till.viewer@example.test", "PIM Viewer").name
		for field, value in {"make_erp_items": 0, "default_owning_business": self.owner}.items():
			frappe.db.set_single_value("PIM Settings", field, value)
		frappe.set_user(self.editor)

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def product(self, name="Till hammer", item=None, press=True):
		made = simple.add_product(name, "till_tool")["name"]
		simple.save(made, {"product": {"primary_category": self.category}})
		row = [{"values": {}, "erp_item": item or self.item, "label": ""}]
		if press:
			details_done.press(made, row, "1 piece")
		else:
			simple.add_versions(made, row, "1 piece")
		return made

	def row(self, name):
		answer = till.read(name)
		self.assertEqual(len(answer["rows"]), 1)
		return answer["rows"][0]

	def missing(self, name):
		return [line["key"] for line in self.row(name)["missing"]]

	# ---- when the panel is there

	def test_there_is_no_panel_until_somebody_has_pressed(self):
		name = self.product(press=False)
		price(self.item, self.retail)
		stock(self.item, self.store)
		self.assertIsNone(till.read(name))
		details_done.press(name)
		self.assertTrue(self.row(name)["answer"])

	# ---- price and stock

	def test_with_no_price_and_no_stock_the_answer_is_no_and_says_who_does_what(self):
		name = self.product()
		row = self.row(name)
		self.assertFalse(row["answer"])
		self.assertEqual([line["key"] for line in row["missing"]], ["price", "stock", "barcode"])
		by_key = {line["key"]: line for line in row["missing"]}
		self.assertEqual(
			by_key["price"]["text"], f"No selling price on the price list of a till of {self.owner}."
		)
		self.assertIn("Whoever looks after prices", by_key["price"]["who"])
		self.assertEqual(by_key["stock"]["text"], f"No stock at a till of {self.owner}.")
		self.assertIn("Whoever receives the goods", by_key["stock"]["who"])
		self.assertEqual(
			[(at["price"], at["stock"], at["can"]) for at in row["tills"]], [(False, False, False)]
		)
		self.assertEqual(row["code"], frappe.db.get_value("PIM SKU", row["sku"], "sku_code"))

	def test_a_price_on_the_till_s_list_and_stock_at_the_till_make_it_yes(self):
		name = self.product()
		price(self.item, self.retail)
		self.assertEqual(self.missing(name), ["stock", "barcode"])
		self.assertFalse(self.row(name)["answer"])
		stock(self.item, self.store)
		row = self.row(name)
		self.assertTrue(row["answer"])
		# The barcode holds nothing up: it is said, and the answer stays yes.
		self.assertEqual([line["key"] for line in row["missing"]], ["barcode"])
		self.assertEqual([(at["price"], at["stock"], at["can"]) for at in row["tills"]], [(True, True, True)])
		plain_row(
			"Item Barcode",
			None,
			parent=self.item,
			parenttype="Item",
			parentfield="barcodes",
			barcode="5901234123457",
		)
		self.assertEqual(self.missing(name), [])

	def test_stock_without_a_price_is_still_no(self):
		name = self.product()
		stock(self.item, self.store)
		self.assertEqual(self.missing(name), ["price", "barcode"])
		self.assertFalse(self.row(name)["answer"])

	def test_a_price_on_another_list_and_stock_in_another_warehouse_do_not_count(self):
		name = self.product()
		price(self.item, self.trade)
		stock(self.item, self.back)
		stock(self.item, self.shop_store)
		self.assertEqual(self.missing(name), ["price", "stock", "barcode"])
		self.assertFalse(self.row(name)["answer"])

	def test_a_price_that_does_not_count_today_is_no_price(self):
		name = self.product()
		stock(self.item, self.store)
		price(self.item, self.retail, rate=0)
		price(self.item, self.retail, valid_upto=add_days(today(), -1))
		price(self.item, self.retail, valid_from=add_days(today(), 1))
		price(self.item, self.retail, customer="Till One Customer")
		price(self.item, self.retail, selling=0, buying=1)
		self.assertEqual(self.missing(name), ["price", "barcode"])
		price(self.item, self.retail, valid_from=add_days(today(), -1), valid_upto=add_days(today(), 1))
		self.assertEqual(self.missing(name), ["barcode"])

	def test_stock_of_nought_is_no_stock(self):
		name = self.product()
		price(self.item, self.retail)
		stock(self.item, self.store, 0)
		self.assertEqual(self.missing(name), ["stock", "barcode"])

	def test_goods_erpnext_does_not_count_need_a_price_only(self):
		frappe.set_user("Administrator")
		service = make_item("TILL-ITEM-SERVICE", is_stock_item=0).name
		frappe.set_user(self.editor)
		name = self.product("Till fitting", service)
		self.assertEqual(self.missing(name), ["price", "barcode"])
		price(service, self.retail)
		row = self.row(name)
		self.assertTrue(row["answer"])
		self.assertEqual([(at["price"], at["stock"], at["can"]) for at in row["tills"]], [(True, None, True)])

	def test_a_till_without_a_price_list_of_its_own_sells_at_the_usual_one(self):
		frappe.set_user("Administrator")
		frappe.db.set_value("POS Profile", self.counter, "selling_price_list", None)
		frappe.db.set_single_value("Selling Settings", "selling_price_list", self.trade)
		frappe.set_user(self.editor)
		name = self.product()
		stock(self.item, self.store)
		price(self.item, self.retail)
		self.assertEqual(self.missing(name), ["price", "barcode"])
		price(self.item, self.trade)
		self.assertTrue(self.row(name)["answer"])

	# ---- the item and the till

	def test_an_item_switched_off_or_not_for_sale_cannot_be_sold(self):
		name = self.product()
		price(self.item, self.retail)
		stock(self.item, self.store)
		self.assertTrue(self.row(name)["answer"])
		frappe.db.set_value("Item", self.item, "is_sales_item", 0, update_modified=False)
		self.assertEqual(self.missing(name), ["not_for_sale", "barcode"])
		self.assertFalse(self.row(name)["answer"])
		frappe.db.set_value("Item", self.item, {"is_sales_item": 1, "disabled": 1}, update_modified=False)
		self.assertEqual(self.missing(name), ["off", "barcode"])
		self.assertFalse(self.row(name)["answer"])

	def test_a_company_without_a_till_is_said(self):
		name = self.product()
		price(self.item, self.retail)
		stock(self.item, self.store)
		frappe.db.set_value("POS Profile", self.counter, "disabled", 1)
		row = self.row(name)
		self.assertFalse(row["answer"])
		self.assertEqual([line["key"] for line in row["missing"]], ["till", "barcode"])
		self.assertEqual(row["missing"][0]["text"], f"No till is set up in ERPNext for {self.owner}.")
		self.assertEqual(row["tills"], [])

	def test_a_company_whose_code_was_switched_off_no_longer_sells_it(self):
		name = self.product()
		price(self.item, self.retail)
		stock(self.item, self.store)
		frappe.set_user(self.manager)
		record = frappe.get_doc("PIM Company SKU", {"company": self.owner})
		record.enabled = 0
		record.save()
		self.assertEqual(self.missing(name), ["company", "barcode"])
		self.assertFalse(self.row(name)["answer"])

	def test_a_shop_company_a_manager_added_sells_at_its_own_till(self):
		pos_profile("Till Shop Counter", self.shop, self.shop_store, self.trade)
		name = self.product()
		price(self.item, self.trade)
		stock(self.item, self.shop_store)
		row = self.row(name)
		self.assertFalse(row["answer"])
		self.assertEqual([at["company"] for at in row["tills"]], [self.owner])
		frappe.set_user(self.manager)
		company_skus.add_company(name, row["sku"], self.shop)
		frappe.set_user(self.editor)
		row = self.row(name)
		# One till that can sell it is enough for yes; what the other till lacks is still said.
		self.assertTrue(row["answer"])
		self.assertEqual(
			[(at["company"], at["can"]) for at in row["tills"]], [(self.owner, False), (self.shop, True)]
		)
		self.assertEqual([line["key"] for line in row["missing"]], ["price", "stock", "barcode"])
		self.assertTrue(all(self.owner in line["text"] for line in row["missing"][:2]))

	def test_a_till_limited_to_other_item_groups_does_not_sell_it(self):
		name = self.product()
		price(self.item, self.retail)
		stock(self.item, self.store)
		own = frappe.db.get_value("Item", self.item, "item_group")
		frappe.set_user("Administrator")
		other = frappe.get_doc(
			{
				"doctype": "Item Group",
				"item_group_name": "Till Other Goods",
				"parent_item_group": frappe.db.get_value("Item Group", own, "parent_item_group"),
				"is_group": 0,
			}
		).insert()
		limit = plain_row(
			"POS Item Group",
			None,
			parent=self.counter,
			parenttype="POS Profile",
			parentfield="item_groups",
			item_group=other.name,
		)
		frappe.set_user(self.editor)
		row = self.row(name)
		self.assertFalse(row["answer"])
		self.assertEqual([line["key"] for line in row["missing"]], ["group", "barcode"])
		self.assertEqual(
			row["missing"][0]["text"], f"Goods of its item group are not sold at a till of {self.owner}."
		)
		# The group above the item's own lets it through, as ERPNext's till reads it.
		above = frappe.db.get_value("Item Group", own, "parent_item_group")
		frappe.db.set_value("POS Item Group", limit, "item_group", above)
		self.assertTrue(self.row(name)["answer"])

	# ---- no version, so no stock item

	def test_with_no_version_left_it_says_why_there_is_no_stock_item(self):
		name = self.product()
		(version,) = simple.product(name)["versions"]
		simple.remove_version(name, version["sku"])
		answer = till.read(name)
		self.assertEqual(answer["rows"], [])
		self.assertEqual(answer["none"]["text"], "No stock item yet.")
		self.assertIn("The PIM does not make stock items on this site", answer["none"]["who"])
		self.assertIn("under Stock item", answer["none"]["who"])
		frappe.set_user("Administrator")
		ensure_uom("Nos")
		for field, value in {
			"make_erp_items": 1,
			"editors_make_erp_items": 0,
			"new_item_group": leaf_item_group(),
			"new_item_stock_uom": "Nos",
		}.items():
			frappe.db.set_single_value("PIM Settings", field, value)
		frappe.set_user(self.editor)
		self.assertIn("Your login may not have the PIM make one", till.read(name)["none"]["who"])
		frappe.set_user(self.manager)
		self.assertIn("the PIM makes the stock item", till.read(name)["none"]["who"])

	# ---- what a catalogue login may see, and what is written

	def test_a_login_that_may_not_see_prices_gets_yes_or_no_and_no_figure(self):
		name = self.product()
		price(self.item, self.retail)
		stock(self.item, self.store)
		for user in (self.editor, self.viewer, self.manager):
			frappe.set_user(user)
			self.assertFalse(frappe.has_permission("Item Price", "read"))
			self.assertFalse(frappe.has_permission("POS Profile", "read"))
			answer = till.read(name)
			self.assertFalse(answer["names"])
			self.assertTrue(answer["rows"][0]["answer"])
			sent = json.dumps(answer, default=str)
			for secret in (str(RATE), str(COUNT), self.counter, self.retail, self.store):
				self.assertNotIn(secret, sent)
			self.assertEqual(answer["rows"][0]["tills"][0]["till"], f"a till of {self.owner}")
		# Somebody who may open the till in ERPNext is told which till, list and warehouse. Still no figure.
		frappe.set_user("Administrator")
		frappe.get_doc("User", self.manager).add_roles("Accounts User")
		frappe.set_user(self.manager)
		answer = till.read(name)
		self.assertTrue(answer["names"])
		at = answer["rows"][0]["tills"][0]
		self.assertEqual(
			(at["till"], at["price_list"], at["warehouse"]), (self.counter, self.retail, self.store)
		)
		sent = json.dumps(answer, default=str)
		self.assertNotIn(str(RATE), sent)
		self.assertNotIn(str(COUNT), sent)

	def test_someone_who_may_set_prices_is_sent_to_the_price_box_of_the_page(self):
		name = self.product()
		line = next(line for line in self.row(name)["missing"] if line["key"] == "price")
		self.assertIn("Whoever looks after prices sets it in ERPNext", line["who"])
		frappe.set_user("Administrator")
		frappe.db.set_single_value("Selling Settings", "selling_price_list", self.retail)
		frappe.get_doc("User", self.manager).add_roles("Sales Master Manager")
		# The till sells at the list the page's price box is for, but this login may not set prices.
		frappe.set_user(self.editor)
		line = next(line for line in self.row(name)["missing"] if line["key"] == "price")
		self.assertIn("Whoever looks after prices sets it in ERPNext", line["who"])
		frappe.set_user(self.manager)
		line = next(line for line in self.row(name)["missing"] if line["key"] == "price")
		self.assertEqual(
			line["who"], "You can set it on this page, under Selling price. The PIM makes no price by itself."
		)
		# A till that sells at another list is not helped by that box.
		frappe.set_user("Administrator")
		frappe.db.set_value("POS Profile", self.counter, "selling_price_list", self.trade)
		frappe.set_user(self.manager)
		line = next(line for line in self.row(name)["missing"] if line["key"] == "price")
		self.assertIn("in ERPNext", line["who"])

	def test_two_tills_nobody_is_told_apart_are_said_once(self):
		pos_profile("Till Counter Two", self.owner, self.back, self.retail)
		name = self.product()
		row = self.row(name)
		self.assertEqual(len(row["tills"]), 2)
		self.assertEqual([line["key"] for line in row["missing"]], ["price", "stock", "barcode"])

	def test_reading_writes_nothing_in_erpnext(self):
		name = self.product()
		price(self.item, self.retail)
		stock(self.item, self.store)

		def state():
			return (
				frappe.db.count("Item Price"),
				frappe.db.count("Bin"),
				frappe.db.count("Stock Ledger Entry"),
				frappe.db.get_value("Item", self.item, "modified"),
				frappe.db.get_value("POS Profile", self.counter, "modified"),
				frappe.db.get_value(PRODUCT, name, "modified"),
				frappe.db.sql("select sum(actual_qty), count(*) from `tabBin`")[0],
				frappe.db.sql("select sum(price_list_rate) from `tabItem Price`")[0][0],
			)

		before = state()
		for user in (self.editor, self.viewer, self.manager):
			frappe.set_user(user)
			till.read(name)
			simple.product(name)
		self.assertEqual(state(), before)

	def test_the_panel_is_for_whoever_may_open_the_product(self):
		name = self.product()
		frappe.set_user(self.viewer)
		self.assertEqual(len(till.read(name)["rows"]), 1)
		frappe.set_user("Guest")
		with self.assertRaises(frappe.PermissionError):
			till.read(name)
