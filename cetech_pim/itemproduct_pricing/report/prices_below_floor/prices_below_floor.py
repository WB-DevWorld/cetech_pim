# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Prices Below Floor: every selling price that is under the lowest price its policy allows.

Read only. One row per Item and price list whose Item Price is below the Price Floor of that list,
with how far below. Approved lower prices in date are marked, so a lower price someone allowed is told
apart from a mistake. An Item with a price but no floor (no cost or no policy) is listed when
"Show Items With No Lowest Price" is ticked, so missing costs can be found too.
"""

import frappe
from frappe import _
from frappe.utils import flt

from cetech_pim.itemproduct_pricing import engine


def execute(filters=None):
	filters = frappe._dict(filters or {})
	return columns(), rows(filters)


def columns():
	# The name first and the code last; the name opens the Item (prices_below_floor.js).
	return [
		{"fieldname": "item_name", "label": _("Item"), "fieldtype": "Data", "width": 240},
		{
			"fieldname": "price",
			"label": _("Price Now"),
			"fieldtype": "Currency",
			"options": "currency",
			"width": 110,
		},
		{
			"fieldname": "floor_price",
			"label": _("Lowest Price"),
			"fieldtype": "Currency",
			"options": "currency",
			"width": 110,
		},
		{
			"fieldname": "short_by",
			"label": _("Too Low By"),
			"fieldtype": "Currency",
			"options": "currency",
			"width": 110,
		},
		{"fieldname": "note", "label": _("What to Know"), "fieldtype": "Data", "width": 330},
		{
			"fieldname": "price_list",
			"label": _("Price List"),
			"fieldtype": "Link",
			"options": "Price List",
			"width": 200,
		},
		{
			"fieldname": "company",
			"label": _("Owning Business"),
			"fieldtype": "Link",
			"options": "Company",
			"width": 160,
		},
		{"fieldname": "item_code", "label": _("Item Code"), "fieldtype": "Data", "width": 140},
	]


def _prices(filters):
	price_filters = {"selling": 1, "customer": ["is", "not set"]}
	if filters.get("price_list"):
		price_filters["price_list"] = filters.price_list
	if filters.get("item_code"):
		price_filters["item_code"] = filters.item_code
	return frappe.get_all(
		"Item Price",
		filters=price_filters,
		fields=["item_code", "price_list", "price_list_rate", "currency"],
		order_by="item_code asc, price_list asc",
	)


def rows(filters):
	floors = {
		(row.item_code, row.price_list): row
		for row in frappe.get_all(
			engine.FLOOR,
			filters={"price_list": ["is", "set"]},
			fields=["item_code", "price_list", "floor_price", "floor_before_vat", "company"],
		)
	}
	costed = {row.item_code for row in floors.values()}
	out = []
	for price in _prices(filters):
		floor = floors.get((price.item_code, price.price_list))
		if floor:
			if filters.get("company") and floor.company != filters.company:
				continue
			if flt(price.price_list_rate) >= flt(floor.floor_price):
				continue
			# Exceptions are written before VAT, as the checks read them.
			ratio = flt(floor.floor_before_vat) / flt(floor.floor_price) if flt(floor.floor_price) else 1
			allowed = engine.allowed_by_exception(
				price.item_code, price.price_list, flt(price.price_list_rate) * ratio
			)
			out.append(
				dict(
					item_code=price.item_code,
					price_list=price.price_list,
					price=price.price_list_rate,
					currency=price.currency,
					floor_price=floor.floor_price,
					short_by=flt(floor.floor_price) - flt(price.price_list_rate),
					company=floor.company,
					allowed=1 if allowed else 0,
					note=_("Allowed: somebody approved a lower price")
					if allowed
					else _("Too low: raise the price, or ask to sell lower"),
				)
			)
		elif filters.get("show_without_floor") and price.item_code not in costed:
			out.append(
				dict(
					item_code=price.item_code,
					price_list=price.price_list,
					price=price.price_list_rate,
					currency=price.currency,
					note=_("No lowest price: the Item has no cost, or its business has no pricing policy"),
				)
			)
	names = {row["item_code"] for row in out}
	if names:
		item_names = dict(
			frappe.get_all(
				"Item", filters={"name": ["in", list(names)]}, fields=["name", "item_name"], as_list=True
			)
		)
		for row in out:
			row["item_name"] = item_names.get(row["item_code"])
	return out
