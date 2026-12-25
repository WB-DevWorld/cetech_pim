# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The selling price, on the simple product page (D36, on the pricing module's own right, D34).

Frank asked on 22 Dec 2026 why staff go to ERPNext again for a price. The page shows the price of
each of a product's items and saves one a person types. The record stays ERPNext's Item Price, on
the shop's usual selling price list; ERPNext's own rights on Item Price decide who sees and who
changes it, and the floors of this module are checked as on the Item Price form. A person without
those rights is told nothing.
"""

import re

import frappe
from frappe import _
from frappe.utils import cstr, flt, format_datetime, get_fullname

ITEMS_AT_ONCE = 200
PLAIN_FIGURES = re.compile(r"[0-9]{1,12}(\.[0-9]+)?")


def usual_price_list():
	"""The price list new sales start from: Selling Settings', else ERPNext's Standard Selling."""
	for name in (frappe.db.get_single_value("Selling Settings", "selling_price_list"), "Standard Selling"):
		if name and frappe.db.get_value("Price List", name, "enabled"):
			return name
	return None


def _price_record(item_code, price_list):
	"""The price of one stock unit for anyone: not a customer's own, a batch's or an expired one."""
	unit = frappe.db.get_value("Item", item_code, "stock_uom")
	today = frappe.utils.getdate()
	for row in frappe.get_all(
		"Item Price",
		filters={
			"item_code": item_code,
			"price_list": price_list,
			"selling": 1,
			"customer": ["is", "not set"],
			"batch_no": ["is", "not set"],
			"packing_unit": ["in", [0, 1]],
		},
		fields=["name", "price_list_rate", "uom", "valid_from", "valid_upto"],
		order_by="valid_from desc, creation desc",
	):
		if row.uom and row.uom != unit:
			continue
		if (row.valid_from and row.valid_from > today) or (row.valid_upto and row.valid_upto < today):
			continue
		return row
	return None


@frappe.whitelist()
def selling_prices(items):
	"""``items``: ``[{"item_code", "label"}]``. None for someone who may not read prices."""
	price_list = usual_price_list()
	if not price_list or not frappe.has_permission("Item Price", "read"):
		return None
	rows = []
	for item in (frappe.parse_json(items) or [])[:ITEMS_AT_ONCE]:
		code = cstr(item.get("item_code"))
		if not code or not frappe.db.exists("Item", code):
			continue
		record = _price_record(code, price_list)
		rows.append(
			{
				"item_code": code,
				"label": cstr(item.get("label")) or code,
				"price": flt(record.price_list_rate) if record else None,
			}
		)
	return {
		"price_list": price_list,
		"currency": frappe.db.get_value("Price List", price_list, "currency") or "",
		"may_set": bool(frappe.has_permission("Item Price", "create"))
		and bool(frappe.has_permission("Item Price", "write")),
		"rows": rows,
	}


def _typed_price(price):
	"""Plain figures with a point, as the page sends them. Anything else is refused, never guessed at."""
	text = cstr(price).strip()
	if not PLAIN_FIGURES.fullmatch(text):
		frappe.throw(
			_("Write the price in figures with a point and no comma, such as 1250.50."),
			frappe.ValidationError,
		)
	if flt(text) <= 0:
		frappe.throw(_("Write a price above nought."), frappe.ValidationError)
	return flt(text)


@frappe.whitelist(methods=["POST"])
def set_selling_price(item_code, price, seen=None):
	"""Save the price a person typed, as ERPNext's Item Price, under the person's own rights.

	``seen`` is the price the page showed, empty for none. When somebody else has set another price
	since, nothing is saved and the answer's ``clash`` gives that price, who set it and when.
	"""
	price_list = usual_price_list()
	if not price_list:
		frappe.throw(
			_("No selling price list is switched on. Ask whoever looks after prices in ERPNext."),
			frappe.ValidationError,
		)
	rate = _typed_price(price)
	if not item_code or not frappe.db.exists("Item", item_code):
		frappe.throw(_("This stock item does not exist any more. Reload the page."), frappe.ValidationError)
	record = _price_record(item_code, price_list)
	if record:
		doc = frappe.get_doc("Item Price", record.name, for_update=True)
		now = flt(doc.price_list_rate)
		if seen is not None and flt(seen) != now != rate and doc.modified_by != frappe.session.user:
			doc.check_permission("read")
			return {
				"price": now,
				"clash": {
					"by": get_fullname(doc.modified_by),
					"when": format_datetime(doc.modified, "d MMM, HH:mm"),
				},
			}
		doc.price_list_rate = rate
		doc.save()
	else:
		doc = frappe.new_doc("Item Price")
		doc.update({"item_code": item_code, "price_list": price_list, "price_list_rate": rate})
		doc.insert()
	return {"price": flt(doc.price_list_rate)}
