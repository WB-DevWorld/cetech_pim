# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Price lists in another currency than the business that owns the goods (D83).

A shop that sells to several countries has a price list for each, in that country's money, while the cost
stands in the currency of the business. The rate between them is ERPNext's own **Currency Exchange**, which a
person enters: from the list's currency to the business's, For Selling, the newest up to today. It is the one
that the store app sends to shops as well, so that two rates never exist. Nothing is asked of a rate service,
and no rate is made up: without one, such a list has no lowest price.

A new rate works the lowest prices out again. It moves a price only where the policy says that prices follow.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt, formatdate, getdate, nowdate

EXCHANGE = "Currency Exchange"


def newest(currency, home):
	"""ERPNext's newest selling rate up to today: ``exchange_rate`` and ``date``, or None."""
	found = frappe.get_all(
		EXCHANGE,
		filters={
			"from_currency": currency,
			"to_currency": home,
			"for_selling": 1,
			"date": ["<=", nowdate()],
			"exchange_rate": [">", 0],
		},
		fields=["exchange_rate", "date"],
		order_by="date desc, modified desc",
		limit=1,
	)
	return found[0] if found else None


def of_list(company, price_list):
	"""The list's currency, whether it is another than the business's, and then its rate and that rate's day."""
	from cetech_pim.itemproduct_pricing import engine

	home = engine.company_currency(company)
	currency = frappe.db.get_value("Price List", price_list, "currency") or home
	money = frappe._dict(
		currency=currency, home=home, foreign=bool(home and currency != home), rate=1.0, date=None
	)
	if money.foreign:
		found = newest(currency, home)
		money.rate = flt(found.exchange_rate) if found else 0.0
		money.date = found.date if found else None
	return money


def in_words(money):
	return _("1 {0} = {1} {2} of {3}").format(
		money.currency, _figure(money.rate), money.home, formatdate(money.date, "d MMM yyyy")
	)


def in_words_of_floor(floor):
	from cetech_pim.itemproduct_pricing import engine

	return in_words(
		frappe._dict(
			currency=floor.currency,
			rate=floor.exchange_rate,
			home=engine.company_currency(floor.company),
			date=floor.rate_date,
		)
	)


def _figure(rate):
	return f"{flt(rate, 6):.6f}".rstrip("0").rstrip(".")


def rate_changed(doc, method=None):
	"""Currency Exchange saved or deleted: look at the lists in that currency, once this is kept."""
	if frappe.flags.in_install or frappe.flags.in_migrate or not cint(doc.get("for_selling")):
		return
	if not _lists_in(doc.from_currency):
		return
	if frappe.flags.in_test:
		return look_again()
	frappe.enqueue(
		"cetech_pim.itemproduct_pricing.rates.look_again",
		queue="long",
		timeout=3600,
		save_as_you_go=True,
		enqueue_after_commit=True,
		job_id="itemproduct-pricing-rates",
		deduplicate=True,
	)


def _lists_in(currency):
	return frappe.get_all("Price List", filters={"currency": currency, "selling": 1}, pluck="name")


def look_again(save_as_you_go=False):
	"""Work out again the Items of each policy whose lists stand at another rate than today's. Returns how many.

	Also daily: a rate entered for a coming day begins on that day, without anybody saving anything.
	"""
	from cetech_pim.itemproduct_pricing import engine

	items = set()
	for name in frappe.get_all(engine.POLICY, filters={"enabled": 1}, pluck="name"):
		policy = frappe.get_doc(engine.POLICY, name)
		for line in policy.get("price_lists") or []:
			money = of_list(policy.company, line.price_list)
			if not money.foreign:
				continue
			stands = {
				(flt(row.exchange_rate, 9), getdate(row.rate_date) if row.rate_date else None)
				for row in frappe.get_all(
					engine.FLOOR,
					filters={"pricing_policy": name, "price_list": line.price_list},
					fields=["exchange_rate", "rate_date"],
				)
			}
			wanted = {(flt(money.rate, 9), getdate(money.date))} if money.rate else set()
			if stands != wanted:
				items.update(engine.items_of_policy(policy))
				break
	engine.refresh_many(sorted(items), save_as_you_go=save_as_you_go)
	return len(items)


def look_again_daily():
	"""Scheduler, daily."""
	look_again(save_as_you_go=True)
