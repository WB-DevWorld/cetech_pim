# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Can the till sell it? Read from ERPNext, for the product's page (D73).

Once the general details are done, the shop counter should not have to wait for the words and
pictures of the online shops. But the till sells from ERPNext, and it needs more than a code there:
a stock item that is switched on and may be sold, a selling price on the till's own price list, and
goods in the till's own warehouse. The PIM makes none of the last two (rule 1), so the page says
for each version whether a till can sell it now and, if not, what is missing and who usually does it.

What is read, and nothing is ever written:

- the version's ERPNext Item: there, not switched off, allowed for sales; and whether it has a barcode;
- which companies sell the version: those with a company SKU for it (`services/company_skus.py`);
- the tills of those companies: each POS Profile that is not switched off, with its price list, its
  warehouse and the item groups it is limited to;
- whether an Item Price above nought stands on that price list today, and whether the Bin of that
  warehouse holds any of it.

The answer is yes or no. No price, no cost and no quantity leaves this module, so a catalogue login
learns nothing it may not see (D5). The names of tills, price lists and warehouses are given only to
someone who may open a POS Profile in ERPNext; everyone else reads "a till of" and the company.
"""

import frappe
from frappe import _, _lt
from frappe.utils import cint, flt

from cetech_pim.services import company_skus, details_done
from cetech_pim.services.items import may_make_items
from cetech_pim.services.items import settings as item_settings
from cetech_pim.services.variants import product_variant_dimensions

TILL = "POS Profile"


@frappe.whitelist()
def read(product):
	"""The panel for one product, or None while nobody has pressed General details are done."""
	from cetech_pim.services import simple

	doc = simple._readable(product)
	if not doc.get(details_done.ON):
		return None
	return can_the_till_sell(doc.name, simple._versions(doc.name))


def can_the_till_sell(name, versions):
	"""``{"rows": [one for each version], "none": what to do while there is no version, "names"}``.

	A row: ``{"sku", "label", "code", "answer": True or False, "missing": [{"key", "text", "who"}],
	"tills": [{"till", "company", "price", "stock", "price_list", "warehouse"}]}``. ``stock`` is
	None for goods ERPNext does not count. ``versions`` is what `simple._versions` gives.
	"""
	names = bool(frappe.has_permission(TILL, "read"))
	if not versions:
		return {"rows": [], "none": _no_version(name), "names": names}
	codes = [version["item"] for version in versions if version["item"]]
	items = {
		row.name: row
		for row in frappe.get_all(
			"Item",
			filters={"name": ["in", codes or [""]]},
			fields=["name", "disabled", "is_sales_item", "is_stock_item", "item_group"],
		)
	}
	with_barcode = set(
		frappe.get_all(
			"Item Barcode",
			filters={"parent": ["in", codes or [""]], "parenttype": "Item"},
			pluck="parent",
		)
	)
	sellers = {}
	for row in frappe.get_all(
		company_skus.DOCTYPE,
		filters={"sku": ["in", [version["sku"] for version in versions]], "enabled": 1},
		fields=["sku", "company"],
		order_by="creation asc, name asc",
	):
		sellers.setdefault(row.sku, []).append(row.company)
	tills = _tills({company for companies in sellers.values() for company in companies})
	priced = _priced(codes, {till.price_list for till in tills if till.price_list})
	price_box = _price_box()
	stocked = _stocked(codes, {till.warehouse for till in tills if till.warehouse})
	rows = []
	for version in versions:
		item = items.get(version["item"])
		missing = _item_missing(item)
		mine = sellers.get(version["sku"], [])
		at = [till for till in tills if till.company in mine]
		shown = []
		if item:
			if not mine:
				missing.append(_line("company"))
			elif not at:
				missing.append(_line("till", " · ".join(mine)))
			for till in at:
				label = till.name if names else _("a till of {0}").format(till.company)
				sells = _sells_group(till, item.item_group)
				price = (item.name, till.price_list) in priced
				stock = (item.name, till.warehouse) in stocked if cint(item.is_stock_item) else None
				shown.append(
					{
						"till": label,
						"company": till.company,
						"price": price,
						"stock": stock,
						"can": bool(sells and price and stock is not False),
						"price_list": till.price_list if names else "",
						"warehouse": till.warehouse if names else "",
					}
				)
				if not sells:
					missing.append(_line("group", label))
				if not price:
					here = bool(price_box and till.price_list == price_box)
					missing.append(
						_line(
							"price",
							label,
							who=PRICE_HERE if here else None,
							price_list=till.price_list if names else "",
						)
					)
				if stock is False:
					missing.append(_line("stock", label))
			if version["item"] not in with_barcode:
				missing.append(_line("barcode"))
		rows.append(
			{
				"sku": version["sku"],
				"label": version["label"] or version["item_name"] or version["item"],
				"code": version["code"],
				"answer": bool(
					item
					and not cint(item.disabled)
					and cint(item.is_sales_item)
					and any(till["can"] for till in shown)
				),
				"missing": _once(missing),
				"tills": shown,
			}
		)
	return {"rows": rows, "none": None, "names": names}


# What is missing, in plain words, and who usually does it. The barcode holds nothing up.
LINES = {
	"gone": (
		_lt("Its stock item is no longer in ERPNext."),
		_lt(
			"Whoever looks after stock puts it back, or a PIM Editor chooses another one with Change stock item."
		),
	),
	"off": (
		_lt("Its stock item is switched off in ERPNext."),
		_lt("Whoever looks after stock switches it on again: untick Disabled on the Item."),
	),
	"not_for_sale": (
		_lt("Its stock item is not for sale in ERPNext."),
		_lt("Whoever looks after stock ticks Allow Sales on the Item."),
	),
	"company": (
		_lt("No company sells it yet."),
		_lt("Press General details are done: the business that owns the goods then gets its company SKU."),
	),
	"till": (
		_lt("No till is set up in ERPNext for {0}."),
		_lt(
			"Whoever looks after ERPNext sets up the till. If another company sells it at its till, a PIM Manager adds that company with Add a company that sells this."
		),
	),
	"group": (
		_lt("Goods of its item group are not sold at {0}."),
		_lt("Whoever looks after the till adds the item group to it in ERPNext."),
	),
	"price": (
		_lt("No selling price on the price list of {0}."),
		_lt("Whoever looks after prices sets it in ERPNext. The PIM makes no price by itself."),
	),
	"stock": (
		_lt("No stock at {0}."),
		_lt("Whoever receives the goods books them in, in ERPNext. The PIM never changes stock."),
	),
	"barcode": (
		_lt("No barcode, so the till finds it by its name or its code only."),
		_lt("Whoever looks after stock adds the barcode on the Item in ERPNext."),
	),
}


# For someone who may set prices, where the till sells at the list the page's own price box is for.
PRICE_HERE = _lt("You can set it on this page, under Selling price. The PIM makes no price by itself.")


def _line(key, *names, who=None, **more):
	text, usual = LINES[key]
	return {"key": key, "text": str(text).format(*names), "who": str(who or usual), **more}


def _price_box():
	"""The price list of the Selling price part of the product's page, for someone who may set prices there.

	Read as the pricing module reads it (Selling Settings' list, else Standard Selling). That module
	is not imported here: nothing else of the PIM imports it (D34).
	"""
	if not all(frappe.has_permission("Item Price", right) for right in ("read", "create", "write")):
		return None
	for name in (frappe.db.get_single_value("Selling Settings", "selling_price_list"), "Standard Selling"):
		if name and frappe.db.get_value("Price List", name, "enabled"):
			return name
	return None


def _item_missing(item):
	if not item:
		return [_line("gone")]
	missing = []
	if cint(item.disabled):
		missing.append(_line("off"))
	if not cint(item.is_sales_item):
		missing.append(_line("not_for_sale"))
	return missing


def _once(lines):
	"""Two tills that read the same, as for someone who is not given their names, are said once."""
	seen, kept = set(), []
	for line in lines:
		if line["text"] not in seen:
			seen.add(line["text"])
			kept.append(line)
	return kept


def _no_version(name):
	"""No version means no stock item: why, and who can do something about it."""
	part = details_done.where("versions", bool(product_variant_dimensions(name)))
	if not item_settings().enabled:
		who = _(
			"The PIM does not make stock items on this site. Whoever looks after stock adds it in ERPNext; then choose it on this page, under {0}."
		).format(part)
	elif not may_make_items():
		who = _(
			"Your login may not have the PIM make one. A PIM Manager adds it on this page, or whoever looks after stock adds it in ERPNext and you choose it under {0}."
		).format(part)
	else:
		who = _("Add it on this page, under {0}: the PIM makes the stock item.").format(part)
	return {"key": "no_item", "text": _("No stock item yet."), "who": who}


def _tills(companies):
	"""The tills of these companies that are switched on, each with its price list and warehouse."""
	if not companies:
		return []
	tills = frappe.get_all(
		TILL,
		filters={"disabled": 0, "company": ["in", sorted(companies)]},
		fields=["name", "company", "warehouse", "selling_price_list"],
		order_by="company asc, name asc",
	)
	usual = frappe.db.get_single_value("Selling Settings", "selling_price_list")
	limits = {}
	for row in frappe.get_all(
		"POS Item Group",
		filters={"parent": ["in", [till.name for till in tills] or [""]], "parenttype": TILL},
		fields=["parent", "item_group"],
	):
		limits.setdefault(row.parent, []).append(row.item_group)
	for till in tills:
		# A till without a price list of its own sells at the usual one.
		till.price_list = till.selling_price_list or usual
		till.groups = _with_groups_under(limits.get(till.name, []))
	return tills


def _with_groups_under(groups):
	"""These item groups and every group under them, as ERPNext's till reads its limit. None: no limit."""
	if not groups:
		return None
	found = set(groups)
	for row in frappe.get_all(
		"Item Group", filters={"name": ["in", groups]}, fields=["lft", "rgt"], order_by="lft asc"
	):
		found.update(
			frappe.get_all("Item Group", filters={"lft": [">", row.lft], "rgt": ["<", row.rgt]}, pluck="name")
		)
	return found


def _sells_group(till, item_group):
	return till.groups is None or item_group in till.groups


def _priced(codes, price_lists):
	"""``{(item, price list)}`` with a selling price above nought that counts today, for any customer."""
	if not codes or not price_lists:
		return set()
	today = frappe.utils.today()
	price = frappe.qb.DocType("Item Price")
	rows = (
		frappe.qb.from_(price)
		.select(price.item_code, price.price_list, price.price_list_rate)
		.where(price.item_code.isin(list(codes)))
		.where(price.price_list.isin(sorted(price_lists)))
		.where(price.selling == 1)
		.where(price.valid_from.isnull() | (price.valid_from <= today))
		.where(price.valid_upto.isnull() | (price.valid_upto >= today))
		.where(price.customer.isnull() | (price.customer == ""))
	).run()
	return {(code, price_list) for code, price_list, rate in rows if flt(rate) > 0}


def _stocked(codes, warehouses):
	"""``{(item, warehouse)}`` where the warehouse holds any of it now. How many is not kept."""
	if not codes or not warehouses:
		return set()
	return {
		(row.item_code, row.warehouse)
		for row in frappe.get_all(
			"Bin",
			filters={
				"item_code": ["in", list(codes)],
				"warehouse": ["in", sorted(warehouses)],
				"actual_qty": [">", 0],
			},
			fields=["item_code", "warehouse"],
		)
	}
