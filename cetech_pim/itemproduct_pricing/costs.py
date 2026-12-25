# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""What an Item costs: its landed cost part by part, and where the cost in use comes from (D71).

One place answers "what does this Item cost, and how do we know?" (``cost_of``). In this order:

1. the latest purchase (Purchase Cost), when ItemProduct Pricing Settings takes the cost from there;
2. the Item Landed Cost record, when it is a real cost;
3. the Landed Cost typed on the Item;
4. an Item Landed Cost that is an estimate or was worked back from the price, only when the settings
   say that estimates count too.

A missing cost stays missing: nothing here makes one up without saying so on the record.
"""

import math

import frappe
from frappe import _
from frappe.utils import cint, flt, nowdate

from cetech_pim.itemproduct_pricing import engine

RECORD = "Item Landed Cost"

REAL = "Real cost"
ESTIMATE = "Estimate"
WORKED_BACK = "Worked back from the price"
BOUGHT = "Latest purchase"
TYPED = "Typed on the Item"

PARTS = ("freight", "insurance", "duty", "clearing", "local_transport", "other_cost")


def validate_cost(doc):
	"""Item Landed Cost validate: add the parts up, or take the typed total; never both."""
	item = frappe.db.get_value("Item", doc.item_code, ["name", "has_variants"], as_dict=True)
	if item and cint(item.has_variants):
		frappe.throw(_("{0} has versions. Give each version its own landed cost.").format(doc.item_code))
	doc.company = engine.item_company(frappe.get_cached_doc("Item", doc.item_code))
	doc.company_currency = engine.company_currency(doc.company)
	for field in ("purchase_price", "exchange_rate", "total_typed", "recoverable_tax", *PARTS):
		if flt(doc.get(field)) < 0:
			frappe.throw(_("{0} cannot be below zero.").format(_(doc.meta.get_label(field))))
	paid = flt(doc.purchase_price)
	if paid and doc.purchase_currency and doc.purchase_currency != doc.company_currency:
		if flt(doc.exchange_rate) <= 0:
			frappe.throw(
				_("Write the exchange rate: how much {0} one {1} cost.").format(
					doc.company_currency, doc.purchase_currency
				)
			)
		paid *= flt(doc.exchange_rate)
	added_up = paid + sum(flt(doc.get(field)) for field in PARTS)
	typed = flt(doc.total_typed)
	if added_up and typed:
		frappe.throw(
			_(
				"Fill in either the parts or Total Landed Cost, not both: the parts already add up to {0}."
			).format(engine._money(added_up))
		)
	doc.landed_cost = flt(added_up or typed, 6)
	if doc.landed_cost <= 0:
		frappe.throw(_("Write what the Item costs: the parts, or only the total."))


def cost_changed(doc):
	"""Item Landed Cost saved or deleted: work the Item's prices out again."""
	if engine.item_is_going(doc.item_code) or not frappe.db.exists("Item", doc.item_code):
		return
	engine.refresh_item_floors(doc.item_code)


def cost_of(item):
	"""``cost`` per stock unit and its ``basis`` for an Item; cost 0 and no basis when none is known."""
	chosen = engine.settings()
	code = item.get("name")
	if chosen.cost_source == engine.PURCHASE_COST:
		bought = flt(frappe.db.get_value(engine.PURCHASE_COST_RECORD, {"item_code": code}, "cost"))
		if bought > 0:
			return frappe._dict(cost=bought, basis=BOUGHT)
	record = frappe.db.get_value(RECORD, {"item_code": code}, ["landed_cost", "cost_basis"], as_dict=True)
	return _choose(record, flt(item.get(engine.LANDED_COST)), chosen.use_estimates)


def _choose(record, typed, use_estimates):
	if record and record.cost_basis == REAL and flt(record.landed_cost) > 0:
		return frappe._dict(cost=flt(record.landed_cost), basis=REAL)
	if flt(typed) > 0:
		return frappe._dict(cost=flt(typed), basis=TYPED)
	if record and use_estimates and flt(record.landed_cost) > 0:
		return frappe._dict(cost=flt(record.landed_cost), basis=record.cost_basis)
	return frappe._dict(cost=0.0, basis=None)


def codes_with_cost():
	"""Item codes for which ``cost_of`` finds a cost, typed ones left out (those are on the Item)."""
	chosen = engine.settings()
	filters = {"landed_cost": [">", 0]}
	if not chosen.use_estimates:
		filters["cost_basis"] = REAL
	codes = set(frappe.get_all(RECORD, filters=filters, pluck="item_code"))
	if chosen.cost_source == engine.PURCHASE_COST:
		codes |= set(
			frappe.get_all(engine.PURCHASE_COST_RECORD, filters={"cost": [">", 0]}, pluck="item_code")
		)
	return codes


def cost_behind(price, margin, policy, rate=0.0, include_vat=False):
	"""The landed cost that gives ``price`` under this policy: the formula backwards."""
	net = flt(price) / (1 + flt(rate) / 100.0) if include_vat else flt(price)
	if (policy.get("margin_basis") or engine.ON_TOP) == engine.SHARE:
		base = net * (1 - flt(margin) / 100.0)
	else:
		base = net / (1 + flt(margin) / 100.0)
	cost = (base - flt(policy.get("extra_amount"))) / (1 + flt(policy.get("extra_percent")) / 100.0)
	# Rounded down, so that working the price out again never lands a pesewa above it.
	return max(math.floor(cost * 1e6) / 1e6, 0.0)


def save_worked_back(item_code, cost, price_list, price):
	"""Keep a worked-back cost for an Item that has no cost record. True when it was made."""
	if frappe.db.exists(RECORD, {"item_code": item_code}):
		return False
	doc = frappe.new_doc(RECORD)
	doc.update(
		{
			"item_code": item_code,
			"cost_basis": WORKED_BACK,
			"total_typed": cost,
			"cost_date": nowdate(),
			"source_note": _(
				"Worked back from the price of {0} on {1}. Replace it with the real cost."
			).format(engine._money(price), price_list),
		}
	)
	doc.insert()
	return True
