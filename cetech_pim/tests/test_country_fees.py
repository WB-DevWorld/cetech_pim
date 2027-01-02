# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Delivery, import duty and customs fee for each product and country (D84)."""

import frappe
from frappe.utils import nowdate

from cetech_pim.itemproduct_pricing import engine, fees, rates
from cetech_pim.itemproduct_pricing.report.prices_for_each_country import prices_for_each_country
from cetech_pim.tests.factories import make_item
from cetech_pim.tests.test_itemproduct_pricing import _policy
from cetech_pim.tests.test_prices_from_cost import _GhanaCase


class TestCountryFees(_GhanaCase):
	def setUp(self):
		super().setUp()
		for country in ("Ghana", "Canada", "Australia"):
			if not frappe.db.exists("Country", country):
				frappe.get_doc({"doctype": "Country", "country_name": country}).insert()

	def fee(self, item, country="Canada", **kwargs):
		values = {"delivery": 300, "import_duty": 80, "customs_fee": 20, **kwargs}
		return frappe.get_doc(
			{"doctype": fees.RECORD, "item_code": item, "country": country, **values}
		).insert()

	def test_the_three_amounts_stay_apart_in_the_money_of_the_business(self):
		make_item("FE-1", itemproduct_landed_cost=100)
		self.fee("FE-1", further_piece=50)
		row = fees.fee_for("FE-1", "Canada")
		self.assertEqual(
			(row.delivery, row.further_piece, row.import_duty, row.customs_fee, row.currency),
			(300, 50, 80, 20, "GHS"),
		)
		self.assertIsNone(fees.fee_for("FE-1", "Australia"))

	def test_what_is_refused(self):
		make_item("FE-2")
		self.fee("FE-2")
		with self.assertRaises(frappe.DuplicateEntryError):
			self.fee("FE-2")
		for country, wrong in (
			("Ghana", {}),
			("Australia", {"import_duty": None}),
			("Australia", {"customs_fee": 0}),
			("Australia", {"delivery": -1}),
			("Australia", {"further_piece": 301}),
		):
			with self.assertRaises(frappe.ValidationError):
				self.fee("FE-2", country, **wrong)
		self.fee("FE-2", "Australia", import_duty=0, zero_is_right=1)

	def test_a_size_uses_its_own_row_else_the_product_s(self):
		for code in ("FE-3", "FE-3-S", "FE-3-L"):
			make_item(code)
		for code in ("FE-3-S", "FE-3-L"):
			frappe.db.set_value("Item", code, "variant_of", "FE-3")
		self.fee("FE-3")
		self.fee("FE-3-L", delivery=500)
		table = fees.table_of(["FE-3-S", "FE-3-L"])
		self.assertEqual(table[("FE-3-S", "Canada")].delivery, 300)
		self.assertEqual(table[("FE-3-L", "Canada")].delivery, 500)

	def test_fees_change_no_lowest_price(self):
		self.ghana()
		make_item("FE-4", itemproduct_landed_cost=100)
		before = {name: row.floor_price for name, row in self.floors("FE-4").items()}
		self.fee("FE-4")
		engine.refresh_item_floors("FE-4")
		self.assertEqual({name: row.floor_price for name, row in self.floors("FE-4").items()}, before)

	def test_the_report_says_what_is_missing_for_each_country(self):
		name = "Pricing Test Canada"
		if not frappe.db.exists("Currency", "CAD"):
			frappe.get_doc({"doctype": "Currency", "currency_name": "CAD", "enabled": 1}).insert()
		if not frappe.db.exists("Price List", name):
			frappe.get_doc(
				{
					"doctype": "Price List",
					"price_list_name": name,
					"currency": "CAD",
					"selling": 1,
					"enabled": 1,
					"countries": [{"country": "Canada"}],
				}
			).insert()
		frappe.db.delete(rates.EXCHANGE)
		frappe.get_doc(
			{
				"doctype": rates.EXCHANGE,
				"date": nowdate(),
				"from_currency": "CAD",
				"to_currency": "GHS",
				"exchange_rate": 8,
				"for_selling": 1,
			}
		).insert()
		_policy(self.company, retail_margin=50, price_lists=[{"price_list": name, "kind": "Retail"}])
		item = make_item("FE-5")
		filters = frappe._dict(company=self.company, item_code="FE-5")
		row = prices_for_each_country.rows(filters)[0]
		self.assertEqual(row.missing, "Write its cost, write its price, write its fees")
		item.reload()
		item.itemproduct_landed_cost = 100
		item.save()
		self.fee("FE-5")
		frappe.get_doc(
			{"doctype": "Item Price", "item_code": "FE-5", "price_list": name, "price_list_rate": 20}
		).insert()
		row = prices_for_each_country.rows(filters)[0]
		self.assertEqual((row.lowest, row.price, row.currency), (18.75, 20, "CAD"))
		self.assertEqual(
			(row.delivery, row.import_duty, row.customs_fee, row.fee_currency), (300, 80, 20, "GHS")
		)
		self.assertEqual(row.missing, "Nothing")
		self.assertEqual(prices_for_each_country.rows(frappe._dict(filters, only_missing=1)), [])

		# The duty was worked out from an older price: somebody looks at it again and saves.
		sheet = frappe.get_doc("Item Country Fee", {"item_code": "FE-5", "country": "Canada"})
		sheet.db_set("checked_on", frappe.utils.add_days(nowdate(), -3))
		row = prices_for_each_country.rows(filters)[0]
		self.assertEqual(row.missing, "Check its import duty again, the price changed")
		sheet.reload()
		sheet.checked_on = nowdate()
		sheet.save()
		self.assertEqual(prices_for_each_country.rows(filters)[0].missing, "Nothing")
