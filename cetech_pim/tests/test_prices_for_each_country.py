# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Lowest prices on lists in another currency, and a lower price with approval (D83)."""

import frappe
from frappe.utils import add_days, flt, getdate, nowdate

from cetech_pim.itemproduct_pricing import catalogue, engine, rates
from cetech_pim.itemproduct_pricing.report.prices_below_floor import prices_below_floor
from cetech_pim.itemproduct_pricing.report.selling_prices_from_cost import selling_prices_from_cost
from cetech_pim.tests.factories import make_item, make_user
from cetech_pim.tests.test_itemproduct_pricing import _policy
from cetech_pim.tests.test_prices_from_cost import _GhanaCase


class TestPricesForEachCountry(_GhanaCase):
	def setUp(self):
		super().setUp()
		frappe.db.delete(rates.EXCHANGE)
		self.dollars = self.price_list("Pricing Test Dollars", "USD")
		self.pounds = self.price_list("Pricing Test Pounds", "GBP")

	def price_list(self, name, currency):
		if not frappe.db.exists("Currency", currency):
			frappe.get_doc({"doctype": "Currency", "currency_name": currency, "enabled": 1}).insert()
		if not frappe.db.exists("Price List", name):
			frappe.get_doc(
				{
					"doctype": "Price List",
					"price_list_name": name,
					"currency": currency,
					"selling": 1,
					"enabled": 1,
				}
			).insert()
		return name

	def rate(self, rate, currency="USD", day=None, selling=1):
		return frappe.get_doc(
			{
				"doctype": rates.EXCHANGE,
				"date": day or nowdate(),
				"from_currency": currency,
				"to_currency": "GHS",
				"exchange_rate": rate,
				"for_selling": selling,
				"for_buying": 1 - selling,
			}
		).insert()

	def abroad(self, lists=None, **kwargs):
		rows = [{"price_list": self.retail, "kind": "Retail", "prices_include_vat": 1}]
		rows += [{"price_list": name, "kind": "Retail"} for name in lists or [self.dollars]]
		return _policy(
			self.company, **{"minimum_margin": 50, "retail_margin": 50, "price_lists": rows, **kwargs}
		)

	def item_price(self, code, price_list, rate):
		return frappe.get_doc(
			{
				"doctype": "Item Price",
				"item_code": code,
				"price_list": price_list,
				"price_list_rate": rate,
				"selling": 1,
			}
		)

	def sale(self, code, rate, price_list):
		line = frappe._dict(idx=1, item_code=code, base_net_rate=rate, conversion_factor=1)
		return frappe._dict(
			doctype="Sales Invoice", selling_price_list=price_list, posting_date=nowdate(), items=[line]
		)

	# ---- The rate

	def test_each_list_gets_its_price_in_its_own_currency(self):
		self.rate(11.93)
		self.rate(16, "GBP")
		self.abroad([self.dollars, self.pounds])
		make_item("AB-1", itemproduct_landed_cost=100)
		floors = self.floors("AB-1")
		# 100 x 1.5 = 150 cedis; in Ghana with 20% tax inside. Abroad rounded up to the cent.
		self.assertEqual(floors[self.retail].floor_price, 180.0)
		self.assertEqual(floors[self.dollars].floor_price, 12.58)
		self.assertEqual(floors[self.pounds].floor_price, 9.38)
		self.assertEqual(floors[self.dollars].floor_before_vat, 150.0794)
		row = frappe.get_doc("Price Floor", {"item_code": "AB-1", "price_list": self.dollars})
		self.assertEqual((row.currency, row.exchange_rate, row.vat_amount), ("USD", 11.93, 0))
		self.assertEqual(getdate(row.rate_date), getdate(nowdate()))
		self.assertIn("1 USD = 11.93 GHS", row.working)

	def test_a_list_in_the_own_currency_is_worked_out_as_before(self):
		for cost in (0.01, 1, 33.33, 99.99, 1000):
			policy = frappe._dict(margin_basis=engine.ON_TOP, rounding="0.50")
			before = engine.work_out(cost, 30, policy, 20, True)
			money = rates.of_list(self.company, self.retail)
			self.assertFalse(money.foreign)
			self.assertEqual(engine.work_out(cost, 30, policy, 20, True, money), before)

	def test_without_a_rate_or_with_ghana_tax_inside_the_policy_is_refused(self):
		with self.assertRaisesRegex(frappe.ValidationError, "Currency Exchange"):
			self.abroad()
		self.rate(11.93, selling=0)
		with self.assertRaisesRegex(frappe.ValidationError, "Currency Exchange"):
			self.abroad()
		self.rate(11.93)
		with self.assertRaisesRegex(frappe.ValidationError, "Untick"):
			_policy(
				self.company,
				price_lists=[{"price_list": self.dollars, "kind": "Retail", "prices_include_vat": 1}],
			)

	def test_a_new_rate_changes_the_lowest_price_and_no_price(self):
		self.rate(10)
		self.abroad()
		make_item("AB-2", itemproduct_landed_cost=100)
		self.item_price("AB-2", self.dollars, 15).insert()
		rate = frappe.get_last_doc(rates.EXCHANGE)
		rate.exchange_rate = 12
		rate.save()
		self.assertEqual(self.floors("AB-2")[self.dollars].floor_price, 12.5)
		self.assertEqual(self.price("AB-2", self.dollars), 15)
		rate.delete()
		self.assertNotIn(self.dollars, self.floors("AB-2"))
		self.assertIn(self.retail, self.floors("AB-2"))

	def test_a_rate_for_a_coming_day_begins_on_that_day(self):
		self.rate(10, day=add_days(nowdate(), -3))
		self.abroad()
		make_item("AB-3", itemproduct_landed_cost=100)
		coming = self.rate(12, day=add_days(nowdate(), 1))
		self.assertEqual(self.floors("AB-3")[self.dollars].floor_price, 15)
		coming.db_set("date", nowdate())
		self.assertEqual(rates.look_again(), 1)
		self.assertEqual(self.floors("AB-3")[self.dollars].floor_price, 12.5)
		self.assertEqual(rates.look_again(), 0)

	def test_where_prices_follow_the_history_names_the_rate(self):
		self.rate(10)
		self.abroad(apply_floor=engine.APPLY_AND_FOLLOW)
		make_item("AB-4", itemproduct_landed_cost=100)
		self.assertEqual(self.price("AB-4", self.dollars), 15)
		line = next(row for row in self.history("AB-4") if row.price_list == self.dollars)
		self.assertIn("1 USD = 10 GHS", line.reason)

	# ---- What people read

	def test_the_reports_keep_the_two_currencies_apart(self):
		self.rate(10)
		policy = self.abroad()
		make_item("AB-5", itemproduct_landed_cost=100)
		self.item_price("AB-5", self.dollars, 14).insert()
		filters = {"price_list": self.dollars, "item_code": "AB-5"}
		row = catalogue.look(filters)[0]
		self.assertEqual((row.worked_out, row.price_now, row.currency), (15, 14, "USD"))
		self.assertEqual((row.landed_cost, row.markup, row.before_tax, row.tax), (100, 50, 150, 0))
		self.assertEqual((row.cost_currency, row.state), ("GHS", catalogue.TOO_LOW))
		options = {c["fieldname"]: c.get("options") for c in selling_prices_from_cost.columns()}
		self.assertEqual((options["worked_out"], options["landed_cost"]), ("currency", "cost_currency"))
		below = prices_below_floor.rows(frappe._dict(filters))[0]
		self.assertEqual((below["currency"], below["floor_price"], below["short_by"]), ("USD", 15, 1))
		self.assertFalse(catalogue._work_one_back("AB-5", self.dollars, 14))
		self.assertEqual(policy.company, row.company)

	# ---- Below the lowest price

	def ask(self, code, price, price_list=None, **kwargs):
		return frappe.get_doc(
			{
				"doctype": engine.EXCEPTION,
				"item_code": code,
				"price_list": price_list,
				"lowest_price": price,
				"valid_from": nowdate(),
				"valid_until": add_days(nowdate(), 7),
				"reason": "End of line",
				**kwargs,
			}
		).insert()

	def test_a_lower_price_in_dollars_needs_approval_and_then_goes(self):
		self.rate(10)
		self.abroad(enforcement=engine.REFUSE)
		make_item("AB-6", itemproduct_landed_cost=100)
		with self.assertRaises(frappe.ValidationError):
			self.item_price("AB-6", self.dollars, 14.99).insert()
		self.item_price("AB-6", self.dollars, 15).insert().delete()
		approver = make_user("abroad-approver@example.com", "Pricing Approver")
		asker = make_user("abroad-asker@example.com", "Sales Manager")
		frappe.set_user(asker.name)
		asked = self.ask("AB-6", 13, self.dollars)
		self.assertEqual((asked.currency, asked.floor_at_request), ("USD", 15))
		with self.assertRaises((frappe.ValidationError, frappe.PermissionError)):
			frappe.get_doc(engine.EXCEPTION, asked.name).submit()
		frappe.set_user(approver.name)
		frappe.get_doc(engine.EXCEPTION, asked.name).submit()
		frappe.set_user("Administrator")
		self.item_price("AB-6", self.dollars, 13).insert()
		# The order is charged in cedis: 13 dollars are 130. No lower, and not on another list.
		engine.check_sales_document(self.sale("AB-6", 130, self.dollars))
		with self.assertRaises(frappe.ValidationError):
			engine.check_sales_document(self.sale("AB-6", 129, self.dollars))
		with self.assertRaises(frappe.ValidationError):
			engine.check_sales_document(self.sale("AB-6", 130, self.retail))
		with self.assertRaises(frappe.ValidationError):
			self.item_price("AB-6", self.retail, 150).insert()

	def test_who_hears_of_it(self):
		self.abroad([self.wholesale])
		make_item("AB-7", itemproduct_landed_cost=100)
		approver = make_user("abroad-approver@example.com", "Pricing Approver")
		asker = make_user("abroad-asker@example.com", "Sales Manager")
		for user in (approver, asker):
			frappe.db.delete("Notification Log", {"for_user": user.name})
		frappe.set_user(asker.name)
		asked = self.ask("AB-7", 120)
		frappe.set_user(approver.name)
		asked = frappe.get_doc(engine.EXCEPTION, asked.name)
		asked.submit()
		frappe.set_user("Administrator")
		for user, words in ((approver, "asks for a lower price"), (asker, "was approved")):
			told = frappe.get_all(
				"Notification Log", {"for_user": user.name, "document_name": asked.name}, pluck="subject"
			)
			self.assertEqual(len(told), 1)
			self.assertIn(words, told[0])

	def test_one_business_refuses_while_the_others_do_nothing(self):
		self.assertEqual(engine.settings().enforcement, engine.DO_NOTHING)
		policy = self.abroad([self.wholesale], enforcement=engine.REFUSE)
		make_item("AB-8", itemproduct_landed_cost=100)
		with self.assertRaises(frappe.ValidationError):
			engine.check_sales_document(self.sale("AB-8", 149, None))
		policy.enforcement = ""
		policy.save()
		engine.check_sales_document(self.sale("AB-8", 149, None))

	def test_dollars_on_a_list_nobody_named_are_not_held_against_cedis(self):
		self.abroad([self.wholesale], enforcement=engine.REFUSE)
		make_item("AB-9", itemproduct_landed_cost=100)
		frappe.clear_messages()
		self.item_price("AB-9", self.dollars, 20).insert()
		self.assertTrue(any("No lowest price is checked" in str(m) for m in frappe.get_message_log()))
		self.assertEqual(flt(self.price("AB-9", self.dollars)), 20)

	def test_a_sale_in_dollars_is_held_against_dollars_whatever_the_rate_does(self):
		rate = self.rate(10)
		self.abroad(enforcement=engine.REFUSE)
		make_item("AB-10", itemproduct_landed_cost=100)
		sale = self.sale("AB-10", 148, self.dollars)
		sale.currency = "USD"
		sale["items"][0].net_rate = 15
		# The order's own rate is 9.87, the floor stands at 10: 15 dollars are 15 dollars.
		engine.check_sales_document(sale)
		sale["items"][0].net_rate = 14.99
		with self.assertRaises(frappe.ValidationError):
			engine.check_sales_document(sale)
		frappe.get_doc("User", "Administrator").add_roles("Pricing Approver")
		self.ask("AB-10", 14, self.dollars).submit()
		rate.exchange_rate = 9.5
		rate.save()
		self.assertEqual(self.floors("AB-10")[self.dollars].floor_price, 15.79)
		sale["items"][0].net_rate = 14
		engine.check_sales_document(sale)

	def test_a_permission_in_dollars_says_nothing_about_cedis_once_the_rate_is_gone(self):
		rate = self.rate(10)
		self.abroad(enforcement=engine.REFUSE)
		make_item("AB-11", itemproduct_landed_cost=100)
		frappe.get_doc("User", "Administrator").add_roles("Pricing Approver")
		self.ask("AB-11", 13, self.dollars).submit()
		self.assertTrue(engine.allowed_by_exception("AB-11", self.dollars, 130))
		rate.delete()
		self.assertFalse(engine.allowed_by_exception("AB-11", self.dollars, 130))
		with self.assertRaisesRegex(frappe.ValidationError, "no rate from USD"):
			self.item_price("AB-11", self.dollars, 20).insert()

	def test_refuse_has_no_hole_for_goods_without_a_cost(self):
		policy = self.abroad([self.wholesale], enforcement=engine.REFUSE)
		make_item("AB-12", is_stock_item=1)
		with self.assertRaisesRegex(frappe.ValidationError, "landed cost first"):
			self.item_price("AB-12", self.retail, 20).insert()
		with self.assertRaisesRegex(frappe.ValidationError, "landed cost first"):
			engine.check_sales_document(self.sale("AB-12", 20, self.retail))
		make_item("AB-13", is_stock_item=0)
		self.item_price("AB-13", self.retail, 20).insert()
		policy.enforcement = ""
		policy.save()
		self.item_price("AB-12", self.retail, 20).insert()

	def test_a_refused_price_leads_to_the_request_filled_in_before_vat(self):
		self.rate(10)
		self.abroad(enforcement=engine.REFUSE)
		make_item("AB-14", itemproduct_landed_cost=100)
		with self.assertRaisesRegex(frappe.ValidationError, r"USD 14\.00.*USD 15\.00"):
			self.item_price("AB-14", self.dollars, 14).insert()
		floor = self.floors("AB-14")[self.retail]
		price = self.item_price("AB-14", self.retail, floor.floor_price / 2)
		with self.assertRaisesRegex(
			frappe.ValidationError, f"lowest_price={frappe.utils.flt(floor.floor_before_vat / 2, 2)}"
		):
			price.insert()
