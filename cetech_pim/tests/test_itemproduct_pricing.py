# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""ItemProduct Pricing (D34): floors from landed cost, warnings, refusals and approvals."""

import ast
import os
from unittest.mock import patch

import frappe
from frappe.utils import add_days, nowdate

from cetech_pim.itemproduct_pricing import engine, purchases, simple_price
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import leaf_item_group, make_item, make_user

APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODULE_ROOT = os.path.join(APP_ROOT, "itemproduct_pricing")


def _company(name="Pricing Test Co", abbr="PRTC"):
	"""A plain company row: a bare test site has no setup wizard, and the engine reads only the name."""
	if frappe.db.exists("Company", name):
		return name
	company = frappe.new_doc("Company")
	company.update(
		{"name": name, "company_name": name, "abbr": abbr, "default_currency": "GHS", "country": "Ghana"}
	)
	company.db_insert()
	return name


def _price_list(name, selling=1):
	if frappe.db.exists("Price List", name):
		return name
	frappe.get_doc(
		{
			"doctype": "Price List",
			"price_list_name": name,
			"currency": "GHS",
			"selling": selling,
			"enabled": 1,
		}
	).insert(ignore_permissions=True)
	return name


def _policy(company, **kwargs):
	doc = frappe.new_doc("Pricing Policy")
	doc.update(
		{
			"company": company,
			"minimum_margin": 10,
			"wholesale_margin": 15,
			"retail_margin": 30,
			**kwargs,
		}
	)
	return doc.insert(ignore_permissions=True)


def _set_mode(mode, refuse_without_floor=0):
	frappe.db.set_single_value("ItemProduct Pricing Settings", "enforcement", mode)
	frappe.db.set_single_value("ItemProduct Pricing Settings", "refuse_without_floor", refuse_without_floor)
	frappe.clear_document_cache("ItemProduct Pricing Settings", "ItemProduct Pricing Settings")


class TestFormula(PIMTestCase):
	def policy(self, **kwargs):
		return frappe._dict(
			{
				"margin_basis": engine.ON_TOP,
				"extra_percent": 0,
				"extra_amount": 0,
				"rounding": "Nearest pesewa",
				**kwargs,
			}
		)

	def test_on_top_of_cost_is_the_default_reading(self):
		self.assertEqual(engine.work_out(100, 30, self.policy()).floor_price, 130.0)

	def test_share_of_the_selling_price(self):
		result = engine.work_out(100, 30, self.policy(margin_basis=engine.SHARE))
		self.assertEqual(result.floor_price, 142.86)
		self.assertIn("142.86", result.working)

	def test_extra_costs_come_before_the_margin(self):
		result = engine.work_out(100, 30, self.policy(extra_percent=2, extra_amount=5))
		# (100 + 2 + 5) * 1.3 = 139.10
		self.assertEqual(result.floor_price, 139.1)
		self.assertIn("2% extra cost", result.working)

	def test_vat_is_added_for_a_list_that_includes_it(self):
		result = engine.work_out(100, 30, self.policy(), vat_rate=20, include_vat=True)
		self.assertEqual(result.floor_price, 156.0)
		self.assertAlmostEqual(result.floor_before_vat, 130.0, places=4)
		self.assertIn("20% VAT, NHIL and GETFund", result.working)

	def test_rounding_goes_up_never_down(self):
		self.assertEqual(engine.work_out(100, 30, self.policy(rounding="5.00")).floor_price, 130.0)
		self.assertEqual(engine.work_out(101, 30, self.policy(rounding="5.00")).floor_price, 135.0)
		self.assertEqual(engine.work_out(101, 30, self.policy(rounding="0.50")).floor_price, 131.5)

	def test_a_share_of_100_percent_is_refused(self):
		with self.assertRaises(frappe.ValidationError):
			engine.work_out(100, 100, self.policy(margin_basis=engine.SHARE))


class _FloorCase(PIMTestCase):
	"""A company, two price lists and \"Do nothing\" for each test; no tests of its own."""

	def setUp(self):
		super().setUp()
		self.company = _company()
		frappe.db.set_single_value("ItemProduct Pricing Settings", "default_company", self.company)
		frappe.clear_document_cache("ItemProduct Pricing Settings", "ItemProduct Pricing Settings")
		self.retail = _price_list("Pricing Test Retail (incl. VAT)")
		self.wholesale = _price_list("Pricing Test Wholesale (before VAT)")
		_set_mode(engine.DO_NOTHING)

	def tearDown(self):
		_set_mode(engine.DO_NOTHING)
		super().tearDown()

	def make_policy(self, **kwargs):
		return _policy(
			self.company,
			price_lists=[
				{"price_list": self.retail, "kind": "Retail", "prices_include_vat": 1},
				{"price_list": self.wholesale, "kind": "Wholesale", "prices_include_vat": 0},
			],
			**kwargs,
		)

	def floors(self, item_code):
		return {
			(row.price_list or "any"): row
			for row in frappe.get_all("Price Floor", filters={"item_code": item_code}, fields=["*"])
		}


class TestFloors(_FloorCase):
	def test_item_fields_and_role_are_set_up(self):
		self.assertTrue(frappe.get_meta("Item").has_field(engine.LANDED_COST))
		self.assertTrue(frappe.db.exists("Role", "Pricing Approver"))

	def test_only_cost_roles_see_the_landed_cost_and_the_floors(self):
		from cetech_pim.itemproduct_pricing import setup

		meta = frappe.get_meta("Item")
		self.assertEqual(meta.get_field(engine.LANDED_COST).permlevel, setup.COST_LEVEL)
		self.assertEqual(meta.get_field("itemproduct_price_floors").permlevel, setup.COST_LEVEL)
		self.make_policy()
		make_item("PRICING-005", itemproduct_landed_cost=100)
		editor = make_user("pricing-item-editor@example.com", "Item Manager")
		frappe.set_user(editor.name)
		self.assertFalse(setup.may_see_cost())
		self.assertNotIn(engine.LANDED_COST, meta.get_permitted_fieldnames(user=editor.name))
		with self.assertRaises(frappe.PermissionError):
			engine.item_floors("PRICING-005")
		frappe.set_user("Administrator")
		approver = make_user("pricing-cost-approver@example.com", "Pricing Approver")
		approver.add_roles("Item Manager")
		frappe.set_user(approver.name)
		self.assertTrue(setup.may_see_cost())
		self.assertTrue(engine.item_floors("PRICING-005")["floors"])

	def test_sales_staff_see_the_floor_but_not_the_cost_behind_it(self):
		from cetech_pim.itemproduct_pricing import setup

		self.make_policy()
		make_item("PRICING-006", itemproduct_landed_cost=100)
		name = frappe.db.get_value("Price Floor", {"item_code": "PRICING-006", "price_list": self.wholesale})
		meta = frappe.get_meta("Price Floor")
		hidden = {field.fieldname for field in meta.fields if field.permlevel == setup.COST_LEVEL}
		self.assertEqual(
			hidden, {"landed_cost", "cost_basis", "extra_cost", "margin", "margin_amount", "working"}
		)
		cost_roles = {row.role for row in meta.permissions if row.permlevel == setup.COST_LEVEL and row.read}
		self.assertEqual(cost_roles, set(setup.COST_ROLES))
		seller = make_user("pricing-seller@example.com", "Sales User")
		frappe.set_user(seller.name)
		floor = frappe.get_doc("Price Floor", name)
		floor.apply_fieldlevel_read_permissions()
		self.assertEqual(floor.floor_price, 115.0)
		for field in hidden:
			self.assertFalse(floor.get(field))
		frappe.set_user("Administrator")
		buyer = make_user("pricing-buyer@example.com", "Purchase Manager")
		frappe.set_user(buyer.name)
		floor = frappe.get_doc("Price Floor", name)
		floor.check_permission("read")
		floor.apply_fieldlevel_read_permissions()
		self.assertEqual(floor.landed_cost, 100.0)

	def test_saving_a_landed_cost_works_out_every_floor(self):
		with patch.object(engine, "vat_rate", return_value=20.0):
			self.make_policy()
			item = make_item("PRICING-001", itemproduct_landed_cost=100)
			floors = self.floors(item.name)
		self.assertEqual(set(floors), {"any", self.retail, self.wholesale})
		self.assertEqual(floors["any"].floor_price, 110.0)
		self.assertEqual(floors[self.wholesale].floor_price, 115.0)
		self.assertEqual(floors[self.retail].floor_price, 156.0)
		self.assertAlmostEqual(floors[self.retail].floor_before_vat, 130.0, places=2)
		self.assertIn("Landed cost 100.00", floors[self.retail].working)

	def test_a_new_cost_changes_the_floors_and_no_cost_takes_them_away(self):
		self.make_policy()
		item = make_item("PRICING-002", itemproduct_landed_cost=100)
		item.itemproduct_landed_cost = 200
		item.save()
		self.assertEqual(self.floors(item.name)[self.wholesale].floor_price, 230.0)
		item.itemproduct_landed_cost = 0
		item.save()
		self.assertEqual(self.floors(item.name), {})

	def test_changing_the_policy_works_the_floors_out_again(self):
		policy = self.make_policy()
		item = make_item("PRICING-003", itemproduct_landed_cost=100)
		policy.margin_basis = engine.SHARE
		policy.save()
		self.assertEqual(self.floors(item.name)[self.wholesale].floor_price, 117.65)

	def test_an_item_group_policy_comes_before_the_general_one(self):
		self.make_policy()
		group = leaf_item_group()
		_policy(self.company, item_group=group, minimum_margin=50, wholesale_margin=50, retail_margin=50)
		item = make_item("PRICING-004", itemproduct_landed_cost=100, item_group=group)
		self.assertEqual(self.floors(item.name)["any"].floor_price, 150.0)

	def test_only_one_policy_in_use_per_company_and_group(self):
		self.make_policy()
		with self.assertRaises(frappe.ValidationError):
			_policy(self.company)

	def test_a_policy_is_shown_by_its_company_and_group_not_its_code(self):
		general = self.make_policy()
		self.assertEqual(general.policy_title, self.company)
		group = leaf_item_group()
		policy = _policy(self.company, item_group=group)
		self.assertEqual(policy.policy_title, f"{self.company}, {group}")
		meta = frappe.get_meta("Pricing Policy")
		self.assertEqual(meta.title_field, "policy_title")
		self.assertTrue(meta.show_title_field_in_link)

	def test_the_set_up_names_policies_made_before_the_name_was_shown(self):
		policy = self.make_policy()
		frappe.db.set_value("Pricing Policy", policy.name, "policy_title", None)
		engine.refresh_policy_titles()
		self.assertEqual(frappe.db.get_value("Pricing Policy", policy.name, "policy_title"), self.company)

	def policy_messages(self, **kwargs):
		frappe.clear_messages()
		self.make_policy(**kwargs)
		return [str(m) for m in frappe.get_message_log() if "covers nothing yet" in str(m)]

	def test_a_policy_for_a_company_that_owns_no_item_says_so(self):
		with patch.object(engine, "covers_no_item", return_value=True):
			self.assertEqual(self.policy_messages(enabled=0), [])
			self.assertEqual(len(self.policy_messages()), 1)

	def test_which_policies_cover_no_item(self):
		policy = frappe._dict(company="Another Co")
		with (
			patch.object(engine.frappe, "get_meta") as meta,
			patch.object(engine.frappe.db, "exists") as exists,
		):
			meta.return_value.has_field.return_value = True
			exists.return_value = None
			self.assertTrue(engine.covers_no_item(policy))
			exists.return_value = "ITEM-1"
			self.assertFalse(engine.covers_no_item(policy))
			# A site without the Owning business field: one policy covers every Item.
			meta.return_value.has_field.return_value = False
			exists.return_value = None
			self.assertFalse(engine.covers_no_item(policy))

	def test_policy_shows_a_worked_example(self):
		policy = self.make_policy(margin_basis=engine.SHARE)
		self.assertIn("142.86", policy.example)

	def test_vat_rate_reads_the_on_net_total_rows_of_the_template(self):
		template = frappe.new_doc("Sales Taxes and Charges Template")
		template.update(
			{"name": "Pricing Test Inclusive", "title": "Pricing Test Inclusive", "company": self.company}
		)
		template.db_insert()
		for idx, rate in enumerate((15, 2.5, 2.5), start=1):
			row = frappe.new_doc("Sales Taxes and Charges")
			row.update(
				{
					"parent": template.name,
					"parenttype": "Sales Taxes and Charges Template",
					"parentfield": "taxes",
					"idx": idx,
					"charge_type": "On Net Total",
					"rate": rate,
					"description": "tax",
				}
			)
			row.db_insert()
		policy = frappe._dict(company=self.company, tax_template=template.name)
		self.assertEqual(engine.vat_rate(policy), 20.0)

	# ---- Checks

	def item_price(self, item_code, price_list, rate):
		return frappe.get_doc(
			{
				"doctype": "Item Price",
				"item_code": item_code,
				"price_list": price_list,
				"price_list_rate": rate,
				"selling": 1,
			}
		)

	def test_do_nothing_checks_nothing(self):
		self.make_policy()
		make_item("PRICING-010", itemproduct_landed_cost=100)
		self.item_price("PRICING-010", self.wholesale, 50).insert()

	def test_warn_lets_the_price_through_with_a_message(self):
		self.make_policy()
		make_item("PRICING-011", itemproduct_landed_cost=100)
		_set_mode(engine.WARN)
		frappe.clear_messages()
		self.item_price("PRICING-011", self.wholesale, 50).insert()
		self.assertTrue(any("below its floor" in str(m) for m in frappe.get_message_log()))

	def test_refuse_stops_a_price_below_the_floor_and_lets_one_at_it(self):
		self.make_policy()
		make_item("PRICING-012", itemproduct_landed_cost=100)
		_set_mode(engine.REFUSE)
		with self.assertRaises(frappe.ValidationError):
			self.item_price("PRICING-012", self.wholesale, 114.99).insert()
		self.item_price("PRICING-012", self.wholesale, 115).insert()

	def test_an_approved_exception_allows_a_lower_price_until_its_date(self):
		self.make_policy()
		make_item("PRICING-013", itemproduct_landed_cost=100)
		exception = frappe.get_doc(
			{
				"doctype": "Price Floor Exception",
				"item_code": "PRICING-013",
				"price_list": self.wholesale,
				"lowest_price": 105,
				"valid_from": nowdate(),
				"valid_until": add_days(nowdate(), 7),
				"reason": "End of line",
			}
		).insert()
		self.assertEqual(exception.floor_at_request, 115.0)
		_set_mode(engine.REFUSE)
		# Saved but not approved: still refused.
		with self.assertRaises(frappe.ValidationError):
			self.item_price("PRICING-013", self.wholesale, 106).insert()
		frappe.get_doc("User", "Administrator").add_roles("Pricing Approver")
		exception.submit()
		self.assertEqual(exception.approved_by, "Administrator")
		self.item_price("PRICING-013", self.wholesale, 106).insert()
		self.assertFalse(engine.allowed_by_exception("PRICING-013", self.wholesale, 104))
		self.assertFalse(
			engine.allowed_by_exception("PRICING-013", self.wholesale, 106, add_days(nowdate(), 8))
		)

	def test_only_a_pricing_approver_approves(self):
		self.make_policy()
		make_item("PRICING-014", itemproduct_landed_cost=100)
		exception = frappe.get_doc(
			{
				"doctype": "Price Floor Exception",
				"item_code": "PRICING-014",
				"lowest_price": 100,
				"valid_from": nowdate(),
				"valid_until": nowdate(),
				"reason": "Test",
			}
		).insert()
		asker = make_user("pricing-asker@example.com", "Sales Manager")
		frappe.set_user(asker.name)
		with self.assertRaises((frappe.ValidationError, frappe.PermissionError)):
			frappe.get_doc("Price Floor Exception", exception.name).submit()
		frappe.set_user("Administrator")
		approver = make_user("pricing-approver@example.com", "Pricing Approver")
		frappe.set_user(approver.name)
		approved = frappe.get_doc("Price Floor Exception", exception.name)
		approved.submit()
		self.assertEqual(approved.approved_by, approver.name)

	def sale(self, rate, **kwargs):
		values = {
			"doctype": "Sales Invoice",
			"selling_price_list": self.retail,
			"posting_date": nowdate(),
			"items": [frappe._dict(idx=1, item_code="PRICING-020", base_net_rate=rate, conversion_factor=1)],
		}
		values.update(kwargs)
		return frappe._dict(values)

	def test_a_sale_is_checked_before_vat_after_discounts(self):
		with patch.object(engine, "vat_rate", return_value=20.0):
			self.make_policy()
			make_item("PRICING-020", itemproduct_landed_cost=100)
		_set_mode(engine.REFUSE)
		# Retail floor 156.00 with VAT is 130.00 before VAT.
		engine.check_sales_document(self.sale(130))
		with self.assertRaises(frappe.ValidationError):
			engine.check_sales_document(self.sale(129.5))

	def test_returns_are_not_checked(self):
		self.make_policy()
		make_item("PRICING-020", itemproduct_landed_cost=100)
		_set_mode(engine.REFUSE)
		engine.check_sales_document(self.sale(1, is_return=1))

	def test_a_price_list_with_no_floor_uses_the_floor_of_any_sale(self):
		self.make_policy()
		make_item("PRICING-020", itemproduct_landed_cost=100)
		_set_mode(engine.REFUSE)
		sale = self.sale(109, selling_price_list=None)
		with self.assertRaises(frappe.ValidationError):
			engine.check_sales_document(sale)
		engine.check_sales_document(self.sale(110, selling_price_list=None))

	def test_an_item_with_no_floor_is_refused_only_when_asked(self):
		make_item("PRICING-020")
		_set_mode(engine.REFUSE)
		engine.check_sales_document(self.sale(1))
		_set_mode(engine.REFUSE, refuse_without_floor=1)
		with self.assertRaises(frappe.ValidationError):
			engine.check_sales_document(self.sale(1))

	def test_use_as_the_price_writes_the_floor_on_the_price_list(self):
		self.make_policy()
		make_item("PRICING-030", itemproduct_landed_cost=100)
		floor = frappe.db.get_value(
			"Price Floor", {"item_code": "PRICING-030", "price_list": self.wholesale}, "name"
		)
		name = engine.use_floor_as_price(floor)
		self.assertEqual(frappe.db.get_value("Item Price", name, "price_list_rate"), 115.0)
		# Again: the same Item Price is changed, not a second one made.
		self.assertEqual(engine.use_floor_as_price(floor), name)


class TestSellingPriceOnTheSimplePage(PIMTestCase):
	"""D36: a price typed on the product's simple page, with the person's own Item Price rights."""

	def setUp(self):
		super().setUp()
		self.item = make_item("SP-PRICE").name
		# A bare test site has no price list.
		name = "Simple Page Prices"
		frappe.get_doc(
			{"doctype": "Price List", "price_list_name": name, "currency": "GHS", "selling": 1, "enabled": 1}
		).insert()
		frappe.db.set_single_value("Selling Settings", "selling_price_list", name)
		self.asked = frappe.as_json([{"item_code": self.item, "label": "Hammer"}])

	def test_who_may_not_read_prices_is_told_nothing_and_changes_nothing(self):
		editor = make_user("sp.price.editor@example.com", "PIM Editor")
		frappe.set_user(editor.name)
		self.assertIsNone(simple_price.selling_prices(self.asked))
		with self.assertRaises(frappe.PermissionError):
			simple_price.set_selling_price(self.item, 45)

	def test_a_price_is_saved_once_and_then_changed(self):
		seller = make_user("sp.price.seller@example.com", "Sales Master Manager")
		frappe.set_user(seller.name)
		self.assertIsNone(simple_price.selling_prices(self.asked)["rows"][0]["price"])
		simple_price.set_selling_price(self.item, "45.50")
		simple_price.set_selling_price(self.item, "47")
		answer = simple_price.selling_prices(self.asked)
		self.assertTrue(answer["may_set"])
		self.assertEqual(answer["rows"][0]["price"], 47)
		self.assertEqual(frappe.db.count("Item Price", {"item_code": self.item, "selling": 1}), 1)
		with self.assertRaises(frappe.ValidationError):
			simple_price.set_selling_price(self.item, 0)

	def test_a_price_is_taken_only_as_plain_figures(self):
		"""The page has understood what was typed (D63); this module never guesses."""
		for price in ("1,5", "12,50", "1,250", "nan", "inf", "1e3", "-5", "", "0"):
			with self.subTest(price=price), self.assertRaises(frappe.ValidationError):
				simple_price.set_selling_price(self.item, price)
		self.assertEqual(simple_price.set_selling_price(self.item, "12.50"), {"price": 12.5})

	def test_two_people_at_one_price(self):
		"""Nobody's price is replaced without a word, and one's own never stops one (D63)."""
		sellers = [
			make_user(f"sp.price.seller{number}@example.com", "Sales Master Manager").name
			for number in range(2)
		]
		frappe.set_user(sellers[0])
		simple_price.set_selling_price(self.item, "45", seen="")
		frappe.set_user(sellers[1])
		answer = simple_price.set_selling_price(self.item, "50", seen="")
		self.assertEqual(answer["price"], 45)
		self.assertTrue(answer["clash"]["by"] and answer["clash"]["when"])
		self.assertEqual(simple_price.set_selling_price(self.item, "50", seen="45"), {"price": 50})
		self.assertEqual(simple_price.set_selling_price(self.item, "55", seen="45"), {"price": 55})

	def test_a_price_that_has_ended_is_not_shown_or_changed(self):
		price_list = simple_price.usual_price_list()
		own = frappe.get_doc(
			{
				"doctype": "Item Price",
				"item_code": self.item,
				"price_list": price_list,
				"price_list_rate": 30,
				"valid_from": "2020-01-01",
				"valid_upto": "2020-02-01",
			}
		).insert()
		self.assertIsNone(simple_price.selling_prices(self.asked)["rows"][0]["price"])
		simple_price.set_selling_price(self.item, 45)
		self.assertEqual(frappe.db.get_value("Item Price", own.name, "price_list_rate"), 30)


def _cost_source(value):
	frappe.db.set_single_value("ItemProduct Pricing Settings", "cost_source", value)
	frappe.clear_document_cache("ItemProduct Pricing Settings", "ItemProduct Pricing Settings")


class TestCostFromPurchases(_FloorCase):
	"""Requirement 6.1: the floors' cost from purchase receipts and landed cost vouchers (23 Dec)."""

	def tearDown(self):
		_cost_source(engine.TYPED_COST)
		super().tearDown()

	def receipt(self, rate, item_code="PRICING-PC1", name="TEST-PR-1", date=None, **kwargs):
		return frappe._dict(
			doctype="Purchase Receipt",
			name=name,
			company=self.company,
			posting_date=date or nowdate(),
			items=[frappe._dict(item_code=item_code, valuation_rate=rate)],
			**kwargs,
		)

	def test_off_by_default_nothing_is_recorded_and_floors_stay(self):
		self.assertEqual(engine.settings().cost_source, engine.TYPED_COST)
		self.make_policy()
		make_item("PRICING-PC1", itemproduct_landed_cost=100)
		before = {k: v.floor_price for k, v in self.floors("PRICING-PC1").items()}
		purchases.receipt_submitted(self.receipt(200))
		self.assertFalse(frappe.db.exists("Purchase Cost", "PRICING-PC1"))
		self.assertEqual({k: v.floor_price for k, v in self.floors("PRICING-PC1").items()}, before)

	def test_a_receipt_sets_the_cost_of_the_floors(self):
		self.make_policy()
		make_item("PRICING-PC1", itemproduct_landed_cost=100)
		_cost_source(engine.PURCHASE_COST)
		purchases.receipt_submitted(self.receipt(200))
		self.assertEqual(frappe.db.get_value("Purchase Cost", "PRICING-PC1", "cost"), 200)
		self.assertEqual(self.floors("PRICING-PC1")[self.wholesale].floor_price, 230.0)
		# The Item's own typed Landed Cost is not written.
		self.assertEqual(frappe.db.get_value("Item", "PRICING-PC1", engine.LANDED_COST), 100)

	def test_an_item_never_bought_uses_its_typed_cost(self):
		self.make_policy()
		_cost_source(engine.PURCHASE_COST)
		make_item("PRICING-PC2", itemproduct_landed_cost=100)
		self.assertEqual(self.floors("PRICING-PC2")[self.wholesale].floor_price, 115.0)

	def test_another_companys_purchase_is_left_alone(self):
		self.make_policy()
		make_item("PRICING-PC1", itemproduct_landed_cost=100)
		_cost_source(engine.PURCHASE_COST)
		other = _company("Pricing Shop Co", "PRSC")
		receipt = self.receipt(300)
		receipt.company = other
		purchases.receipt_submitted(receipt)
		self.assertFalse(frappe.db.exists("Purchase Cost", "PRICING-PC1"))

	def test_an_invoice_that_does_not_update_stock_and_a_return_are_left_alone(self):
		self.make_policy()
		make_item("PRICING-PC1", itemproduct_landed_cost=100)
		_cost_source(engine.PURCHASE_COST)
		invoice = self.receipt(300, name="TEST-PI-1")
		invoice.doctype = "Purchase Invoice"
		purchases.receipt_submitted(invoice)
		purchases.receipt_submitted(self.receipt(300, is_return=1))
		self.assertFalse(frappe.db.exists("Purchase Cost", "PRICING-PC1"))

	def test_an_older_voucher_does_not_replace_a_newer_cost_and_cancel_takes_it_back(self):
		self.make_policy()
		make_item("PRICING-PC1", itemproduct_landed_cost=100)
		_cost_source(engine.PURCHASE_COST)
		purchases.receipt_submitted(self.receipt(200, name="TEST-PR-NEW"))
		purchases.receipt_submitted(self.receipt(150, name="TEST-PR-OLD", date=add_days(nowdate(), -5)))
		self.assertEqual(frappe.db.get_value("Purchase Cost", "PRICING-PC1", "cost"), 200)
		purchases.receipt_cancelled(frappe._dict(doctype="Purchase Receipt", name="TEST-PR-NEW"))
		self.assertFalse(frappe.db.exists("Purchase Cost", "PRICING-PC1"))
		self.assertEqual(self.floors("PRICING-PC1")[self.wholesale].floor_price, 115.0)

	def test_a_landed_cost_voucher_reads_its_receipts_again(self):
		self.make_policy()
		make_item("PRICING-PC1", itemproduct_landed_cost=100)
		_cost_source(engine.PURCHASE_COST)
		receipt = self.receipt(240, docstatus=1)
		voucher = frappe._dict(
			purchase_receipts=[
				frappe._dict(receipt_document_type="Purchase Receipt", receipt_document="TEST-PR-1")
			]
		)
		real_get_doc = frappe.get_doc

		def get_doc(*args, **kwargs):
			if args[:2] == ("Purchase Receipt", "TEST-PR-1"):
				return receipt
			return real_get_doc(*args, **kwargs)

		with patch.object(frappe, "get_doc", side_effect=get_doc):
			purchases.landed_cost_voucher_changed(voucher)
		self.assertEqual(frappe.db.get_value("Purchase Cost", "PRICING-PC1", "cost"), 240)


def _apply_floor(value):
	frappe.db.set_single_value("ItemProduct Pricing Settings", "apply_floor", value)
	frappe.clear_document_cache("ItemProduct Pricing Settings", "ItemProduct Pricing Settings")


class TestFloorAsPrice(_FloorCase):
	"""Requirement 6.5: the floor put on as the price by itself, when the settings ask (23 Dec)."""

	def tearDown(self):
		_apply_floor(engine.SHOW_ONLY)
		super().tearDown()

	def price(self, item_code, price_list):
		return frappe.db.get_value(
			"Item Price", {"item_code": item_code, "price_list": price_list}, "price_list_rate"
		)

	def test_a_site_set_up_before_these_choices_gets_their_starting_values(self):
		from cetech_pim.itemproduct_pricing import setup

		for fieldname in ("cost_source", "apply_floor"):
			frappe.db.set_single_value("ItemProduct Pricing Settings", fieldname, None)
		setup.fill_new_settings()
		self.assertEqual(
			frappe.db.get_single_value("ItemProduct Pricing Settings", "cost_source"), engine.TYPED_COST
		)
		self.assertEqual(
			frappe.db.get_single_value("ItemProduct Pricing Settings", "apply_floor"), engine.SHOW_ONLY
		)

	def test_off_by_default_no_price_is_made(self):
		self.assertEqual(engine.settings().apply_floor, engine.SHOW_ONLY)
		self.make_policy()
		item = make_item("PRICING-AP1", itemproduct_landed_cost=100)
		self.assertIsNone(self.price("PRICING-AP1", self.wholesale))
		# Off, a price below its floor is not changed either, nor is any Item Price written.
		engine.put_price("PRICING-AP1", self.retail, 50)
		modified = frappe.db.get_value(
			"Item Price", {"item_code": "PRICING-AP1", "price_list": self.retail}, "modified"
		)
		engine.refresh_item_floors(item.name)
		item.itemproduct_landed_cost = 120
		item.save()
		self.assertEqual(self.price("PRICING-AP1", self.retail), 50.0)
		self.assertIsNone(self.price("PRICING-AP1", self.wholesale))
		self.assertEqual(
			frappe.db.get_value(
				"Item Price", {"item_code": "PRICING-AP1", "price_list": self.retail}, "modified"
			),
			modified,
		)
		self.assertEqual(frappe.db.count("Item Price", {"item_code": "PRICING-AP1"}), 1)

	def test_a_list_with_no_price_gets_the_floor(self):
		_apply_floor(engine.APPLY_WHERE_NONE)
		self.make_policy()
		make_item("PRICING-AP2", itemproduct_landed_cost=100)
		self.assertEqual(self.price("PRICING-AP2", self.wholesale), 115.0)

	def test_a_price_below_the_floor_is_raised_only_when_asked_and_never_lowered(self):
		self.make_policy()
		item = make_item("PRICING-AP3", itemproduct_landed_cost=100)
		engine.put_price("PRICING-AP3", self.wholesale, 90)
		engine.put_price("PRICING-AP3", self.retail, 500)
		_apply_floor(engine.APPLY_WHERE_NONE)
		engine.refresh_item_floors(item.name)
		self.assertEqual(self.price("PRICING-AP3", self.wholesale), 90.0)
		_apply_floor(engine.APPLY_AND_RAISE)
		engine.refresh_item_floors(item.name)
		self.assertEqual(self.price("PRICING-AP3", self.wholesale), 115.0)
		self.assertEqual(self.price("PRICING-AP3", self.retail), 500.0)


class TestPricesBelowFloorReport(_FloorCase):
	def test_lists_a_price_below_its_floor_and_not_one_at_it(self):
		from cetech_pim.itemproduct_pricing.report.prices_below_floor import prices_below_floor

		self.make_policy()
		make_item("PRICING-RP1", itemproduct_landed_cost=100)
		engine.put_price("PRICING-RP1", self.wholesale, 100)
		engine.put_price("PRICING-RP1", self.retail, 999)
		_columns, rows = prices_below_floor.execute({"item_code": "PRICING-RP1"})
		self.assertEqual([(r["price_list"], r["short_by"]) for r in rows], [(self.wholesale, 15.0)])
		self.assertFalse(rows[0]["allowed"])


class TestModuleStaysApart(PIMTestCase):
	"""D34: the pricing module can move to an app of its own after launch."""

	def imports(self, path):
		with open(path, encoding="utf-8") as handle:
			tree = ast.parse(handle.read())
		names = []
		for node in ast.walk(tree):
			if isinstance(node, ast.Import):
				names += [alias.name for alias in node.names]
			elif isinstance(node, ast.ImportFrom) and node.module:
				names.append(node.module)
		return names

	def python_files(self, root, inside):
		for folder, subfolders, files in os.walk(root):
			subfolders[:] = [s for s in subfolders if s not in ("__pycache__", "node_modules")]
			if (os.path.commonpath([folder, MODULE_ROOT]) == MODULE_ROOT) != inside:
				continue
			for name in files:
				if name.endswith(".py"):
					yield os.path.join(folder, name)

	def test_the_module_imports_nothing_else_of_the_pim(self):
		for path in self.python_files(MODULE_ROOT, inside=True):
			for name in self.imports(path):
				if name.startswith("cetech_pim"):
					self.assertTrue(
						name.startswith("cetech_pim.itemproduct_pricing"), f"{path} imports {name}"
					)

	def test_the_rest_of_the_pim_imports_nothing_of_the_module(self):
		for path in self.python_files(APP_ROOT, inside=False):
			if os.path.basename(path) in (
				"test_itemproduct_pricing.py",
				"test_prices_from_cost.py",
				"test_prices_for_each_country.py",
				"test_country_fees.py",
			):
				continue
			for name in self.imports(path):
				self.assertFalse(name.startswith("cetech_pim.itemproduct_pricing"), f"{path} imports {name}")

	def test_the_module_writes_no_stock_ledger_item_or_pricing_rule(self):
		from cetech_pim.tests.test_safety_boundary import NEVER_WRITTEN, _write_pattern

		allowed = {"Item Price"}
		pattern = _write_pattern(("Item", *[d for d in NEVER_WRITTEN if d not in allowed]))
		found = []
		for path in self.python_files(MODULE_ROOT, inside=True):
			with open(path, encoding="utf-8") as handle:
				found += [f"{path}: {m.group(0)}" for m in pattern.finditer(handle.read())]
		self.assertEqual(found, [])
