# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Prices for Each Country: for one business, each product and each country it sells to (D83, D84).

Read only. The countries are those written on the price lists of its Pricing Policy (ERPNext's Price List,
Applicable for Countries). Each row has the lowest price and the price now, in that country's money, and the
three fees, in the money of the business, and says what is still missing before it can be sold there.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate

from cetech_pim.itemproduct_pricing import catalogue, engine, fees


def execute(filters=None):
	return columns(), rows(frappe._dict(filters or {}))


def columns():
	def money(fieldname, label, currency, width=110):
		return {
			"fieldname": fieldname,
			"label": label,
			"fieldtype": "Currency",
			"options": currency,
			"width": width,
		}

	return [
		{"fieldname": "item_name", "label": _("Item"), "fieldtype": "Data", "width": 230},
		{"fieldname": "country", "label": _("Country"), "fieldtype": "Data", "width": 130},
		{"fieldname": "missing", "label": _("What to Do"), "fieldtype": "Data", "width": 260},
		{"fieldname": "currency", "label": _("Currency"), "fieldtype": "Data", "width": 90},
		money("lowest", _("Lowest Price"), "currency"),
		money("price", _("Price Now"), "currency"),
		money("delivery", _("Delivery and Shipping"), "fee_currency", 150),
		money("further_piece", _("Each Further Piece"), "fee_currency", 140),
		money("import_duty", _("Import Duty"), "fee_currency"),
		money("customs_fee", _("Customs Fee"), "fee_currency"),
		{"fieldname": "price_list", "label": _("Price List"), "fieldtype": "Data", "width": 180},
		{"fieldname": "item_code", "label": _("Item Code"), "fieldtype": "Data", "width": 130},
	]


def _lists_of(company):
	"""``[(country, price list)]`` of the retail lists of this business's general policy that name countries."""
	policy = engine.find_policy(company, None)
	lists = [row.price_list for row in policy.price_lists if row.kind == "Retail"] if policy else []
	return [
		(row.country, row.parent)
		for row in frappe.get_all(
			"Price List Country",
			filters={"parenttype": "Price List", "parent": ["in", lists or [""]]},
			fields=["parent", "country"],
			order_by="country asc",
		)
	]


def _items_of(company, where):
	"""The Items this business owns; those without an owner belong to the business of the settings."""
	fields = ["name", "item_name"]
	has_owner = frappe.get_meta("Item").has_field(engine.OWNER_FIELD)
	if has_owner:
		fields.append(engine.OWNER_FIELD)
	company_of_none = engine.settings().default_company or frappe.defaults.get_global_default("company")
	return [
		item
		for item in frappe.get_all("Item", filters=where, fields=fields, order_by="item_name asc, name asc")
		if (item.get(engine.OWNER_FIELD) or company_of_none) == company
	]


def _duty_may_be_old(fee, changed):
	"""Duty is an amount that a person worked out from the price, so a price changed since asks for a look."""
	return bool(changed and fee.checked_on and changed > getdate(fee.checked_on))


def rows(filters):
	if not filters.get("company"):
		return []
	places = [
		(country, name)
		for country, name in _lists_of(filters.company)
		if filters.get("country") in (None, "", country)
	]
	if not places:
		frappe.msgprint(
			_(
				"No price list of {0} says for which country it is. Name the lists in its Pricing Policy, and the country on each Price List, under Applicable for Countries."
			).format(filters.company),
			alert=True,
		)
		return []
	home = frappe.get_cached_value("Company", filters.company, "country")
	where = {"has_variants": 0, "is_sales_item": 1, "disabled": 0}
	if filters.get("item_code"):
		where["name"] = filters.item_code
	items = _items_of(filters.company, where)
	lists = {name for _country, name in places}
	prices = {name: catalogue._prices(name) for name in lists}
	currencies = {name: frappe.db.get_value("Price List", name, "currency") for name in lists}
	floors = {
		(row.item_code, row.price_list): row.floor_price
		for row in frappe.get_all(
			engine.FLOOR,
			filters={"price_list": ["in", list(lists)], "company": filters.company},
			fields=["item_code", "price_list", "floor_price"],
		)
	}
	changed = {
		(row.item_code, row.price_list): getdate(row.changed)
		for row in frappe.get_all(
			"Item Price",
			filters={"price_list": ["in", list(lists)], "selling": 1},
			fields=["item_code", "price_list", {"MAX": "modified", "as": "changed"}],
			group_by="item_code, price_list",
		)
	}
	sheet = fees.table_of([item.name for item in items])
	own_money = engine.company_currency(filters.company)
	out = []
	for item in items:
		for country, name in places:
			lowest = floors.get((item.name, name))
			price = prices[name].get(item.name)
			fee = sheet.get((item.name, country))
			missing = []
			if lowest is None:
				missing.append(_("write its cost"))
			if not price:
				missing.append(_("write its price"))
			elif lowest and flt(price) < flt(lowest):
				missing.append(_("price below the lowest"))
			if not fee and country != home:
				missing.append(_("write its fees"))
			elif fee and flt(fee.import_duty) and _duty_may_be_old(fee, changed.get((item.name, name))):
				missing.append(_("check its import duty again, the price changed"))
			if cint(filters.get("only_missing")) and not missing:
				continue
			out.append(
				frappe._dict(
					item_code=item.name,
					item_name=item.item_name,
					country=country,
					price_list=name,
					currency=currencies[name],
					fee_currency=own_money,
					lowest=lowest,
					price=price,
					missing=", ".join(missing).capitalize() or _("Nothing"),
					**{field: fee.get(field) if fee else None for field in (*fees.AMOUNTS, "further_piece")},
				)
			)
	return out
