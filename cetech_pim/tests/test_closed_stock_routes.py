# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""ERPNext routes that would give catalogue staff an item's cost or stock (D5).

Found on 18 Nov 2026: as a PIM Editor, `erpnext.stock.utils.get_incoming_rate` answered with an
item's cost, because it asks only whether the caller may pick an Item. The calls here go through
Frappe's own route handling (`frappe.handler.execute_cmd`), as a call from a browser does.
"""

import json

import frappe
from frappe.handler import execute_cmd

from cetech_pim.permissions import CLOSED_STOCK_ROUTES
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import ensure_uom, make_item, make_user

COST = 4321.5


class TestClosedStockRoutes(PIMTestCase):
	def setUp(self):
		super().setUp()
		self.item = make_item("PIM-COST-PROBE", item_name="Cost Probe", stock_uom=ensure_uom("Nos"))
		frappe.db.set_value("Item", self.item.name, "valuation_rate", COST)
		self.company = frappe.db.get_value("Company", {}, "name")
		# The routes only look a warehouse up; a test site may have none.
		self.real_warehouse = frappe.db.get_value(
			"Warehouse", {"is_group": 0, "company": self.company}, "name"
		)
		self.warehouse = self.real_warehouse or "PIM Probe Store"
		self.editor = make_user("cost.editor@example.com", "PIM Editor")
		self.manager = make_user("cost.manager@example.com", "PIM Manager")
		self.stock_user = make_user("cost.stock@example.com", "PIM Editor")
		self.stock_user.add_roles("Stock User")
		frappe.clear_cache()

	def _call(self, user, route, **form):
		frappe.set_user(user.name)
		previous = frappe.local.form_dict
		had_request = hasattr(frappe.local, "request")
		frappe.local.form_dict = frappe._dict(cmd=route, **form)
		if not had_request:
			# The handler reads only the method of the request; a form's call is a POST.
			frappe.local.request = frappe._dict(method="POST")
		try:
			return execute_cmd(route)
		finally:
			frappe.local.form_dict = previous
			if not had_request:
				del frappe.local.request
			frappe.set_user("Administrator")
			frappe.clear_messages()

	def _rate_args(self):
		return json.dumps(
			{
				"item_code": self.item.name,
				"warehouse": self.warehouse,
				"company": self.company,
				"posting_date": frappe.utils.today(),
				"posting_time": "12:00:00",
				"qty": -1,
				"voucher_type": "Delivery Note",
				"voucher_no": "probe",
				"allow_zero_valuation": 1,
			}
		)

	def _warehouse_args(self):
		return json.dumps(
			{
				"item_code": self.item.name,
				"s_warehouse": self.warehouse,
				"warehouse": self.warehouse,
				"company": self.company,
				"posting_date": frappe.utils.today(),
				"posting_time": "12:00:00",
				"qty": 1,
				"transfer_qty": 1,
				"voucher_type": "Stock Entry",
				"voucher_no": "probe",
				"allow_zero_valuation": 1,
			}
		)

	def test_catalogue_staff_are_refused_the_cost_and_told_why(self):
		for user in (self.editor, self.manager):
			for route, form in (
				(CLOSED_STOCK_ROUTES[0], {"args": self._rate_args(), "raise_error_if_no_rate": 0}),
				(CLOSED_STOCK_ROUTES[1], {"args": self._warehouse_args()}),
				(CLOSED_STOCK_ROUTES[2], {"item_code": self.item.name, "warehouse": self.warehouse}),
			):
				with self.assertRaises(frappe.PermissionError, msg=f"{user.name} {route}") as caught:
					self._call(user, route, **form)
				self.assertIn("ask someone who works with stock or accounts", str(caught.exception))

	def test_someone_who_works_with_stock_still_gets_erpnexts_answer(self):
		rate = self._call(
			self.stock_user, CLOSED_STOCK_ROUTES[0], args=self._rate_args(), raise_error_if_no_rate=0
		)
		self.assertEqual(rate, COST)
		details = self._call(self.stock_user, CLOSED_STOCK_ROUTES[1], args=self._warehouse_args())
		self.assertEqual(details["basic_rate"], COST)
		# From ERPNext 16.53.0 this route refuses a warehouse that does not exist. With none named
		# it still answers, with nothing in stock.
		stock = self._call(
			self.stock_user,
			CLOSED_STOCK_ROUTES[2],
			item_code=self.item.name,
			warehouse=self.real_warehouse or "",
		)
		self.assertIn("actual_qty", stock)

	def test_the_guard_is_what_frappe_calls_for_each_route_in_both_api_versions(self):
		for route in CLOSED_STOCK_ROUTES:
			guard = frappe.override_whitelisted_method(route)
			self.assertTrue(guard.startswith("cetech_pim.permissions."), route)
			self.assertIn(frappe.get_attr(guard), frappe.whitelisted, guard)
			# ERPNext still has the route under this name. If an update moves it, this fails and
			# the guard has to follow it.
			self.assertIn(frappe.get_attr(route), frappe.whitelisted, route)
