# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Prices that follow the landed cost (D71): cost + 30% + 20% tax, the whole way from cost to price."""

from unittest.mock import patch

import frappe
from frappe.utils import add_days, flt, nowdate

from cetech_pim.itemproduct_pricing import catalogue, costs, engine
from cetech_pim.tests.factories import make_item, make_user
from cetech_pim.tests.test_itemproduct_pricing import _FloorCase

SETTINGS = "ItemProduct Pricing Settings"


def _setting(field, value):
	frappe.db.set_single_value(SETTINGS, field, value)
	frappe.clear_document_cache(SETTINGS, SETTINGS)


def _tax_template(company, rate=20.0, title="Pricing Test Tax"):
	"""A sales tax template as rows only: a bare test company has no chart of accounts."""
	doc = frappe.new_doc("Sales Taxes and Charges Template")
	doc.update({"name": f"{title} {rate}", "title": title, "company": company, "is_default": 1})
	doc.db_insert()
	parts = (("VAT", rate * 0.75), ("NHIL", rate * 0.125), ("GETFund", rate * 0.125))
	for idx, (account, part) in enumerate(parts, start=1):
		row = frappe.new_doc("Sales Taxes and Charges")
		row.update(
			{
				"parent": doc.name,
				"parenttype": "Sales Taxes and Charges Template",
				"parentfield": "taxes",
				"idx": idx,
				"charge_type": "On Net Total",
				"account_head": f"Output {account} - PRTC",
				"description": account,
				"rate": part,
			}
		)
		row.db_insert()
	return frappe.get_doc("Sales Taxes and Charges Template", doc.name)


class _GhanaCase(_FloorCase):
	def setUp(self):
		super().setUp()
		self.tax = _tax_template(self.company)
		_setting("apply_floor", engine.SHOW_ONLY)
		_setting("use_estimates", 0)

	def tearDown(self):
		_setting("apply_floor", engine.SHOW_ONLY)
		_setting("use_estimates", 0)
		super().tearDown()

	def ghana(self, **kwargs):
		return self.make_policy(minimum_margin=0, wholesale_margin=30, **{"retail_margin": 30, **kwargs})

	def price(self, code, price_list=None):
		row = engine.price_record(code, price_list or self.retail)
		return flt(row.price_list_rate) if row else None

	def cost(self, code, **kwargs):
		return frappe.get_doc({"doctype": costs.RECORD, "item_code": code, **kwargs}).insert()

	def history(self, code, kind="Price"):
		return frappe.get_all(
			"Price History",
			filters={"item_code": code, "kind": kind},
			fields=["old_value", "new_value", "price_list", "reason", "changed_by"],
			order_by="creation asc",
		)


class TestTheStandardRule(_GhanaCase):
	def test_a_cost_of_1000_sells_at_1560_and_shows_every_part(self):
		self.ghana()
		make_item("GH-1", itemproduct_landed_cost=1000)
		floor = self.floors("GH-1")[self.retail]
		self.assertEqual(floor.floor_price, 1560.0)
		self.assertEqual(
			(floor.landed_cost, floor.margin_amount, floor.floor_before_vat, floor.vat_amount),
			(1000.0, 300.0, 1300.0, 260.0),
		)
		self.assertEqual((floor.margin, floor.vat_rate), (30.0, 20.0))

	def test_the_parts_add_up_to_the_price_when_it_is_rounded(self):
		self.ghana(rounding="1.00", extra_percent=2)
		make_item("GH-2", itemproduct_landed_cost=33.33)
		floor = self.floors("GH-2")[self.retail]
		total = floor.landed_cost + floor.extra_cost + floor.margin_amount + floor.vat_amount
		self.assertAlmostEqual(total, floor.floor_price, places=3)
		self.assertEqual(floor.floor_price, 54.0)

	def test_markup_and_tax_are_settings_not_code(self):
		policy = self.ghana()
		make_item("GH-3", itemproduct_landed_cost=100)
		policy.retail_margin = 40
		policy.save()
		self.assertEqual(self.floors("GH-3")[self.retail].floor_price, 168.0)
		frappe.db.set_value(
			"Sales Taxes and Charges",
			{"parent": self.tax.name, "account_head": "Output VAT - PRTC"},
			"rate",
			20,
		)
		engine.tax_template_changed(frappe.get_doc("Sales Taxes and Charges Template", self.tax.name))
		self.assertEqual(self.floors("GH-3")[self.retail].floor_price, 175.0)

	def test_exempt_goods_get_no_tax(self):
		self.ghana()
		item = make_item("GH-4", itemproduct_landed_cost=100)
		template = frappe.new_doc("Item Tax Template")
		template.update({"name": "Pricing Test Exempt", "title": "Exempt", "company": self.company})
		template.db_insert()
		for idx, account in enumerate(("VAT", "NHIL", "GETFund"), start=1):
			row = frappe.new_doc("Item Tax Template Detail")
			row.update(
				{
					"parent": template.name,
					"parenttype": "Item Tax Template",
					"parentfield": "taxes",
					"idx": idx,
					"tax_type": f"Output {account} - PRTC",
					"tax_rate": 0,
				}
			)
			row.db_insert()
		tax = frappe.new_doc("Item Tax")
		tax.update(
			{
				"parent": item.name,
				"parenttype": "Item",
				"parentfield": "taxes",
				"idx": 1,
				"item_tax_template": template.name,
			}
		)
		tax.db_insert()
		_setting("apply_floor", engine.APPLY_AND_FOLLOW)
		engine.refresh_item_floors(item.name)
		self.assertEqual(self.floors("GH-4")[self.retail].floor_price, 130.0)
		self.assertEqual(self.price("GH-4"), 130.0)

	def test_a_list_in_another_currency_is_refused(self):
		frappe.db.set_value("Price List", self.retail, "currency", "USD")
		with self.assertRaises(frappe.ValidationError):
			self.ghana()


class TestLandedCost(_GhanaCase):
	def test_the_parts_are_added_up_and_vat_claimed_back_is_not_in_it(self):
		self.ghana()
		make_item("GH-5")
		doc = self.cost(
			"GH-5",
			purchase_price=50,
			purchase_currency="USD",
			exchange_rate=12,
			freight=100,
			duty=200,
			clearing=60,
			local_transport=40,
			recoverable_tax=180,
		)
		self.assertEqual(doc.landed_cost, 1000.0)
		self.assertEqual(self.floors("GH-5")[self.retail].floor_price, 1560.0)
		doc.freight = 200
		doc.save()
		self.assertEqual(self.floors("GH-5")[self.retail].floor_price, 1716.0)
		doc.delete()
		self.assertEqual(self.floors("GH-5"), {})

	def test_what_is_refused(self):
		make_item("GH-6")
		for wrong in (
			{},
			{"total_typed": 10, "freight": 5},
			{"purchase_price": 5, "purchase_currency": "USD"},
			{"total_typed": -5},
		):
			with self.assertRaises(frappe.ValidationError):
				self.cost("GH-6", **wrong)

	def test_an_estimate_sets_no_price_unless_the_settings_say_so(self):
		self.ghana(apply_floor=engine.APPLY_AND_FOLLOW)
		make_item("GH-7")
		doc = self.cost("GH-7", total_typed=100, cost_basis=costs.ESTIMATE)
		self.assertEqual(self.floors("GH-7"), {})
		self.assertIsNone(self.price("GH-7"))
		_setting("use_estimates", 1)
		doc.save()
		self.assertEqual(self.price("GH-7"), 156.0)

	def test_deleting_an_item_takes_its_costs_along_and_keeps_the_history(self):
		self.ghana(apply_floor=engine.APPLY_AND_FOLLOW)
		item = make_item("GH-8")
		self.cost("GH-8", total_typed=100)
		frappe.delete_doc("Item Price", engine.price_record("GH-8", self.retail).name)
		frappe.delete_doc("Item Price", engine.price_record("GH-8", self.wholesale).name)
		item.reload()
		item.delete()
		self.assertFalse(frappe.db.exists(costs.RECORD, {"item_code": "GH-8"}))
		self.assertFalse(frappe.db.exists("Price Floor", {"item_code": "GH-8"}))
		self.assertTrue(self.history("GH-8"))


class TestPricesFollowTheCost(_GhanaCase):
	def test_the_price_follows_up_and_down_and_each_change_is_kept(self):
		self.ghana(apply_floor=engine.APPLY_AND_FOLLOW)
		item = make_item("GH-10", itemproduct_landed_cost=100)
		self.assertEqual(self.price("GH-10"), 156.0)
		for cost, price in ((200, 312.0), (50, 78.0)):
			item.itemproduct_landed_cost = cost
			item.save()
			self.assertEqual(self.price("GH-10"), price)
		changes = [row for row in self.history("GH-10") if row.price_list == self.retail]
		self.assertEqual([(r.old_value, r.new_value) for r in changes], [(0, 156), (156, 312), (312, 78)])
		self.assertIn("Worked out", changes[0].reason)
		self.assertEqual(
			[(r.old_value, r.new_value) for r in self.history("GH-10", "Landed cost")],
			[(0, 100), (100, 200), (200, 50)],
		)

	def test_one_policy_can_follow_while_the_settings_only_show(self):
		self.assertEqual(engine.settings().apply_floor, engine.SHOW_ONLY)
		self.ghana(apply_floor=engine.APPLY_AND_FOLLOW)
		make_item("GH-11", itemproduct_landed_cost=100)
		self.assertEqual(self.price("GH-11"), 156.0)

	def test_a_kept_price_and_a_disabled_item_are_left_alone(self):
		self.ghana(apply_floor=engine.APPLY_AND_FOLLOW)
		make_item("GH-12", itemproduct_keep_price=1)
		engine.put_price("GH-12", self.retail, 99)
		make_item("GH-13", disabled=1)
		self.cost("GH-12", total_typed=100)
		self.cost("GH-13", total_typed=100)
		self.assertEqual(self.price("GH-12"), 99.0)
		self.assertIsNone(self.price("GH-13"))

	def test_no_price_is_set_by_itself_when_the_tax_rate_is_missing(self):
		self.ghana(apply_floor=engine.APPLY_AND_FOLLOW)
		item = make_item("GH-14", itemproduct_landed_cost=100)
		frappe.db.set_value("Sales Taxes and Charges Template", self.tax.name, "disabled", 1)
		engine.refresh_item_floors(item.name)
		self.assertEqual(self.price("GH-14"), 156.0)
		row = self.look("GH-14")
		self.assertEqual(row.state, catalogue.NO_TAX)

	def look(self, code):
		return catalogue.look({"price_list": self.retail, "item_code": code})[0]

	def test_a_customers_own_price_is_not_taken_for_the_price(self):
		self.ghana()
		make_item("GH-15", itemproduct_landed_cost=100)
		customer = frappe.new_doc("Customer")
		customer.update({"name": "Pricing Test Customer", "customer_name": "Pricing Test Customer"})
		customer.db_insert()
		own = frappe.get_doc(
			{
				"doctype": "Item Price",
				"item_code": "GH-15",
				"price_list": self.retail,
				"customer": customer.name,
				"price_list_rate": 140,
			}
		).insert()
		engine.put_price("GH-15", self.retail, 156)
		self.assertEqual(frappe.db.get_value("Item Price", own.name, "price_list_rate"), 140)

	def test_one_item_that_fails_does_not_stop_the_others(self):
		self.ghana()
		make_item("GH-16")
		frappe.db.set_value("Item", "GH-16", engine.LANDED_COST, 100)
		self.assertEqual(engine.refresh_many(["GH-NOT-THERE", "GH-16"]), ["GH-NOT-THERE"])
		self.assertEqual(self.floors("GH-16")[self.retail].floor_price, 156.0)

	def test_a_history_line_cannot_be_changed(self):
		self.ghana(apply_floor=engine.APPLY_AND_FOLLOW)
		make_item("GH-17", itemproduct_landed_cost=100)
		line = frappe.get_last_doc("Price History", {"item_code": "GH-17"})
		line.new_value = 1
		with self.assertRaises(frappe.ValidationError):
			line.save(ignore_permissions=True)


class TestTheWholeCatalogue(_GhanaCase):
	def states(self, *codes):
		rows = {row.item_code: row for row in catalogue.look({"price_list": self.retail})}
		return [rows[code].state if code in rows else None for code in codes]

	def catalogue(self):
		self.ghana()
		make_item("GH-20", itemproduct_landed_cost=100)
		make_item("GH-21", itemproduct_landed_cost=100)
		make_item("GH-22", itemproduct_landed_cost=100)
		make_item("GH-23", itemproduct_landed_cost=100)
		make_item("GH-24")
		make_item("GH-25")
		for code, price in (("GH-21", 100), ("GH-22", 200), ("GH-23", 156), ("GH-24", 78)):
			engine.put_price(code, self.retail, price)

	def test_every_item_says_what_stands_in_the_way(self):
		self.catalogue()
		self.assertEqual(
			self.states("GH-20", "GH-21", "GH-22", "GH-23", "GH-24", "GH-25"),
			[
				catalogue.NO_PRICE,
				catalogue.TOO_LOW,
				catalogue.TOO_HIGH,
				catalogue.RIGHT,
				catalogue.NO_COST,
				catalogue.NO_COST,
			],
		)

	def test_a_cost_nobody_has_worked_out_yet_is_not_called_a_missing_policy(self):
		self.ghana()
		make_item("GH-40")
		self.cost("GH-40", total_typed=100, cost_basis=costs.ESTIMATE)
		self.assertEqual(self.states("GH-40"), [catalogue.ESTIMATE_ONLY])
		_setting("use_estimates", 1)
		self.assertEqual(self.states("GH-40"), [catalogue.NOT_WORKED_OUT])
		engine.refresh_item_floors("GH-40")
		self.assertEqual(self.states("GH-40"), [catalogue.NO_PRICE])

	def test_without_a_policy_for_the_list_it_is_a_missing_policy(self):
		make_item("GH-41", itemproduct_landed_cost=100)
		self.assertEqual(self.states("GH-41"), [catalogue.NO_POLICY])

	def test_ticking_that_estimates_count_works_the_items_out(self):
		self.ghana()
		make_item("GH-42")
		self.cost("GH-42", total_typed=100, cost_basis=costs.ESTIMATE)
		make_item("GH-43", itemproduct_landed_cost=100)
		chosen = frappe.get_doc(SETTINGS)
		with patch.object(engine, "_in_background") as later:
			chosen.save()
			later.assert_not_called()
			chosen.use_estimates = 1
			chosen.save()
		codes = later.call_args.args[0]
		self.assertIn("GH-42", codes)
		self.assertIn("GH-43", codes)
		# Unticked again: the Item that had floors only from its estimate is worked out too, to lose them.
		engine.refresh_many(["GH-42"])
		self.assertTrue(self.floors("GH-42"))
		with patch.object(engine, "_in_background") as later:
			chosen.use_estimates = 0
			chosen.save()
		self.assertIn("GH-42", later.call_args.args[0])
		engine.refresh_many(["GH-42"])
		self.assertEqual(self.floors("GH-42"), {})

	def test_the_press_puts_the_prices_on_and_makes_none_up(self):
		self.catalogue()
		make_item("GH-26", itemproduct_landed_cost=100, itemproduct_keep_price=1)
		codes = ["GH-20", "GH-21", "GH-22", "GH-23", "GH-24", "GH-25", "GH-26"]
		answer = catalogue.put_prices(frappe.as_json(codes), self.retail)
		self.assertEqual(answer, {"changed": 3, "same": 1, "left": 3, "failed": 0})
		self.assertEqual([self.price(code) for code in codes], [156.0, 156.0, 156.0, 156.0, 78.0, None, None])

	def test_a_cost_worked_back_gives_the_same_price_and_is_marked(self):
		self.catalogue()
		answer = catalogue.work_costs_back(["GH-24", "GH-25", "GH-23"], self.retail)
		self.assertEqual(answer, {"made": 1, "left": 2})
		record = frappe.get_doc(costs.RECORD, {"item_code": "GH-24"})
		self.assertEqual((record.cost_basis, flt(record.landed_cost, 4)), (costs.WORKED_BACK, 50.0))
		# It is no real cost, so it still counts as missing, and no price moved.
		self.assertEqual(self.states("GH-24"), [catalogue.ESTIMATE_ONLY])
		self.assertEqual(self.price("GH-24"), 78.0)
		self.assertEqual(catalogue.work_costs_back(["GH-24"], self.retail), {"made": 0, "left": 1})

	def test_working_back_and_forth_comes_to_the_same_price_for_every_pesewa(self):
		policy = self.ghana(extra_percent=2, extra_amount=1)
		for pesewas in range(200, 20000, 7):
			price = pesewas / 100
			cost = costs.cost_behind(price, 30, policy, 20, True)
			self.assertEqual(engine.work_out(cost, 30, policy, 20, True).floor_price, price)

	def test_who_may_not_see_costs_sees_and_presses_nothing(self):
		self.catalogue()
		make_user("prices.sales@example.test", "Sales Manager")
		frappe.set_user("prices.sales@example.test")
		try:
			for call in (
				lambda: catalogue.look({"price_list": self.retail}),
				lambda: catalogue.put_prices(["GH-20"], self.retail),
				lambda: catalogue.work_costs_back(["GH-24"], self.retail),
			):
				with self.assertRaises(frappe.PermissionError):
					call()
			self.assertFalse(frappe.has_permission("Price History", "read"))
			self.assertFalse(frappe.has_permission(costs.RECORD, "read"))
		finally:
			frappe.set_user("Administrator")

	def test_the_report_counts_the_states(self):
		from cetech_pim.itemproduct_pricing.report.selling_prices_from_cost import selling_prices_from_cost

		self.catalogue()
		columns, rows, _message, _chart, summary = selling_prices_from_cost.execute(
			{"price_list": self.retail, "state": catalogue.TOO_LOW}
		)
		self.assertEqual([row.item_code for row in rows], ["GH-21"])
		self.assertEqual([(row["label"], row["value"]) for row in summary], [(catalogue.TOO_LOW, 1)])
		self.assertEqual(rows[0].difference, 56.0)
		self.assertTrue({column["fieldname"] for column in columns} >= {"tax", "markup", "landed_cost"})

	def test_a_price_that_starts_later_is_not_the_price_now(self):
		self.catalogue()
		frappe.get_doc(
			{
				"doctype": "Item Price",
				"item_code": "GH-20",
				"price_list": self.retail,
				"price_list_rate": 156,
				"valid_from": add_days(nowdate(), 5),
			}
		).insert()
		self.assertEqual(self.states("GH-20"), [catalogue.NO_PRICE])
