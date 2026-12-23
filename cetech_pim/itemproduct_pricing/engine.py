# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""ItemProduct Pricing: price floors from landed cost (decision D34; Frank, 21 Dec 2026).

The administrator sets, per business (company) and optionally per item group, a **Pricing
Policy**: minimum margins (any sale, wholesale, retail), how a margin is counted (added on top of
cost, the default, or a share of the selling price), extra costs, rounding, and the price lists
to work floors out for. Staff enter only an Item's **Landed Cost**. This module then works out a
**Price Floor** for each price list of the policy and one for any sale, and shows them on the
Item with their working.

What it checks, when ItemProduct Pricing Settings says Warn or Refuse:

- an Item Price below the floor of its price list;
- a line of a Quotation, Sales Order, Sales Invoice or POS Invoice whose price before VAT (per
  stock unit, after discounts) is below the floor of the document's price list, or of any sale;

unless a Pricing Approver has submitted a **Price Floor Exception** for that Item (and that price
list, or every list) that is in date and allows the price. Returns, free lines and sales to the
group's own companies (internal customers, ADR-0011) are not checked.

What it writes: Price Floor records (its own), and an Item Price only when a person presses "Use
as the price". Never stock, ledger, Item or Pricing Rule records. The PIM's safety test holds the
rest of the PIM to rule 1 and this module to exactly this (``tests/test_itemproduct_pricing``).

It survives ERPNext upgrades: nothing in ERPNext is changed; it hangs on Frappe document events
(``hooks.py``), keeps its data in its own record types, and adds its Item fields with its own
set-up (``setup.py``), run again on every migrate. It imports nothing from the rest of the PIM, and
the rest of the PIM imports nothing from it, so it can move to an app of its own after launch.
"""

import math

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, nowdate

from cetech_pim.itemproduct_pricing.setup import may_see_cost

SETTINGS = "ItemProduct Pricing Settings"
POLICY = "Pricing Policy"
FLOOR = "Price Floor"
EXCEPTION = "Price Floor Exception"

ON_TOP = "Added on top of cost"
SHARE = "Share of the selling price"

LANDED_COST = "itemproduct_landed_cost"

# Where the cost of the floors comes from (ItemProduct Pricing Settings, 23 Dec 2026, req. 6.1).
TYPED_COST = "Landed Cost typed on the Item"
PURCHASE_COST = "Latest purchase cost, else the typed Landed Cost"
PURCHASE_COST_RECORD = "Purchase Cost"

# Whether a floor is put on as the price by itself (ItemProduct Pricing Settings, req. 6.5).
SHOW_ONLY = "Show the floors only"
APPLY_WHERE_NONE = "Put the floor on as the price where a list has no price"
APPLY_AND_RAISE = "Also raise a price that is below its floor"
OWNER_FIELD = "owning_company"

DO_NOTHING, WARN, REFUSE = "Do nothing", "Warn", "Refuse"

SALES_DOCTYPES = ("Quotation", "Sales Order", "Sales Invoice", "POS Invoice")

ROUNDING_STEPS = {"Nearest pesewa": 0.01, "0.10": 0.10, "0.50": 0.50, "1.00": 1.0, "5.00": 5.0, "10.00": 10.0}


# --------------------------------------------------------------------------------------------
# The formula


def round_up(value, step):
	"""Round up to a multiple of step (to the pesewa at least), never down."""
	step = flt(step) or 0.01
	# A tiny allowance keeps 130.000000001 from going to 130.01.
	return flt(math.ceil(flt(value) / step - 1e-9) * step, 2)


def price_with_margin(base, margin, basis):
	"""The net price that gives `margin` percent on `base`, counted the way `basis` says."""
	margin = flt(margin)
	if basis == SHARE:
		if margin >= 100:
			frappe.throw(_("A margin counted as a share of the selling price must be below 100%."))
		return flt(base) / (1 - margin / 100.0)
	return flt(base) * (1 + margin / 100.0)


def work_out(cost, margin, policy, vat_rate=0.0, include_vat=False):
	"""The floor for one price list: a dict with floor_price, floor_before_vat and the working.

	cost: the landed cost per stock unit. policy: a Pricing Policy (or a dict with its fields).
	"""
	cost = flt(cost)
	extra_percent = flt(policy.get("extra_percent"))
	extra_amount = flt(policy.get("extra_amount"))
	basis = policy.get("margin_basis") or ON_TOP
	step = ROUNDING_STEPS.get(policy.get("rounding") or "Nearest pesewa", 0.01)

	base = cost + cost * extra_percent / 100.0 + extra_amount
	net = price_with_margin(base, margin, basis)
	listed = net * (1 + flt(vat_rate) / 100.0) if include_vat else net
	floor_price = round_up(listed, step)
	floor_before_vat = flt(floor_price / (1 + flt(vat_rate) / 100.0), 6) if include_vat else floor_price

	lines = [_("Landed cost {0}").format(_money(cost))]
	if extra_percent:
		lines.append(
			_("+ {0}% extra cost = {1}").format(
				_pct(extra_percent), _money(cost + cost * extra_percent / 100.0)
			)
		)
	if extra_amount:
		lines.append(_("+ {0} per unit = {1}").format(_money(extra_amount), _money(base)))
	if basis == SHARE:
		lines.append(
			_("{0}% of the selling price is margin: {1} / {2} = {3} before VAT").format(
				_pct(margin), _money(base), flt(1 - flt(margin) / 100.0, 4), _money(net)
			)
		)
	else:
		lines.append(_("+ {0}% margin on top = {1} before VAT").format(_pct(margin), _money(net)))
	if include_vat:
		lines.append(_("+ {0}% VAT, NHIL and GETFund = {1}").format(_pct(vat_rate), _money(listed)))
	if floor_price != flt(listed, 2):
		lines.append(_("rounded up to {0}").format(_money(floor_price)))
	return frappe._dict(
		floor_price=floor_price,
		floor_before_vat=floor_before_vat,
		working="; ".join(lines),
	)


def _money(value):
	return f"{flt(value):,.2f}"


def _pct(value):
	text = f"{flt(value):.2f}".rstrip("0").rstrip(".")
	return text or "0"


# --------------------------------------------------------------------------------------------
# Settings, policies, VAT


def settings():
	if not frappe.db.exists("DocType", SETTINGS):
		return frappe._dict(enforcement=DO_NOTHING)
	values = frappe.get_cached_doc(SETTINGS)
	return frappe._dict(
		enforcement=values.get("enforcement") or DO_NOTHING,
		default_company=values.get("default_company"),
		refuse_without_floor=cint(values.get("refuse_without_floor")),
		cost_source=values.get("cost_source") or TYPED_COST,
		apply_floor=values.get("apply_floor") or SHOW_ONLY,
	)


def item_company(item):
	"""The business whose policy applies: the Item's Owning business, else the settings' company."""
	owner = item.get(OWNER_FIELD) if frappe.get_meta("Item").has_field(OWNER_FIELD) else None
	return owner or settings().default_company or frappe.defaults.get_global_default("company")


def item_cost(item):
	"""The cost the floors are worked out from: the typed Landed Cost, or the latest purchase cost
	when the settings say so and the Item has one."""
	if settings().cost_source == PURCHASE_COST and frappe.db.exists("DocType", PURCHASE_COST_RECORD):
		bought = flt(frappe.db.get_value(PURCHASE_COST_RECORD, item.get("name"), "cost"))
		if bought > 0:
			return bought
	return flt(item.get(LANDED_COST))


def costed_items(filters=None):
	"""Item codes that have a cost: a typed Landed Cost, or a purchase cost when it is used."""
	filters = filters or {}
	items = set(frappe.get_all("Item", filters={**filters, LANDED_COST: [">", 0]}, pluck="name"))
	if settings().cost_source == PURCHASE_COST and frappe.db.exists("DocType", PURCHASE_COST_RECORD):
		bought = frappe.get_all(PURCHASE_COST_RECORD, filters={"cost": [">", 0]}, pluck="item_code")
		if bought:
			items |= set(frappe.get_all("Item", filters={**filters, "name": ["in", bought]}, pluck="name"))
	return sorted(items)


def find_policy(company, item_group):
	"""The policy in use for a company and item group: the nearest group's, else the general one."""
	if not company:
		return None
	policies = frappe.get_all(
		POLICY,
		filters={"company": company, "enabled": 1},
		fields=["name", "item_group"],
	)
	if not policies:
		return None
	general = [row.name for row in policies if not row.item_group]
	by_group = {row.item_group: row.name for row in policies if row.item_group}
	if item_group and by_group:
		bounds = frappe.db.get_value("Item Group", item_group, ["lft", "rgt"], as_dict=True)
		if bounds:
			ancestors = frappe.get_all(
				"Item Group",
				filters={"lft": ["<=", bounds.lft], "rgt": [">=", bounds.rgt]},
				fields=["name"],
				order_by="lft desc",
			)
			for row in ancestors:
				if row.name in by_group:
					return frappe.get_doc(POLICY, by_group[row.name])
	if general:
		return frappe.get_doc(POLICY, sorted(general)[0])
	return None


def vat_rate(policy):
	"""VAT + NHIL + GETFund in percent, from the policy's template or the company's default one."""
	template = policy.get("tax_template")
	if not template:
		template = frappe.db.get_value(
			"Sales Taxes and Charges Template",
			{"company": policy.company, "is_default": 1, "disabled": 0},
			"name",
		)
	if not template or cint(frappe.db.get_value("Sales Taxes and Charges Template", template, "disabled")):
		return 0.0
	rows = frappe.get_all(
		"Sales Taxes and Charges",
		filters={"parenttype": "Sales Taxes and Charges Template", "parent": template},
		fields=["charge_type", "rate"],
	)
	return flt(sum(flt(row.rate) for row in rows if row.charge_type == "On Net Total"), 4)


def validate_policy(doc):
	"""Pricing Policy validate: sensible numbers, one general policy per company, an example."""
	for field in ("minimum_margin", "wholesale_margin", "retail_margin", "extra_percent", "extra_amount"):
		if flt(doc.get(field)) < 0:
			frappe.throw(_("{0} cannot be below zero.").format(_(doc.meta.get_label(field))))
	if doc.margin_basis == SHARE:
		for field in ("minimum_margin", "wholesale_margin", "retail_margin"):
			if flt(doc.get(field)) >= 100:
				frappe.throw(
					_("{0} must be below 100% when a margin is a share of the selling price.").format(
						_(doc.meta.get_label(field))
					)
				)
	if cint(doc.enabled):
		same = frappe.get_all(
			POLICY,
			filters={
				"company": doc.company,
				"item_group": doc.item_group or ["is", "not set"],
				"enabled": 1,
				"name": ["!=", doc.name or ""],
			},
			pluck="name",
		)
		if same:
			frappe.throw(
				_(
					"{0} already has a pricing policy in use for {1}. Change that one, or take it out of use first."
				).format(doc.company, doc.item_group or _("all its item groups"))
			)
	seen = set()
	for row in doc.get("price_lists") or []:
		if row.price_list in seen:
			frappe.throw(_("Price list {0} is named twice.").format(row.price_list))
		seen.add(row.price_list)
	doc.example = example_text(doc)
	doc.policy_title = policy_title(doc)


def policy_title(policy):
	"""The name people see for a policy, whose own name is a code: its company, and its item group."""
	if policy.get("item_group"):
		return _("{0}, {1}").format(policy.get("company"), policy.get("item_group"))
	return policy.get("company")


def refresh_policy_titles():
	"""Give policies made before the title one, and correct it after a company or group was renamed."""
	for row in frappe.get_all(POLICY, fields=["name", "company", "item_group", "policy_title"]):
		title = policy_title(row)
		if row.policy_title != title:
			frappe.db.set_value(POLICY, row.name, "policy_title", title, update_modified=False)


def example_text(policy):
	rate = vat_rate(policy)
	lines = [
		_("Any sale: {0}").format(work_out(100, policy.minimum_margin, policy).working),
		_("Wholesale: {0}").format(work_out(100, policy.wholesale_margin, policy).working),
		_("Retail: {0}").format(work_out(100, policy.retail_margin, policy).working),
	]
	if rate:
		lines.append(
			_("Retail, VAT included: {0}").format(
				work_out(100, policy.retail_margin, policy, rate, True).working
			)
		)
	return "\n".join(lines)


# --------------------------------------------------------------------------------------------
# Floors


def floors_for(item):
	"""The floors an Item should have now: a list of dicts (empty when it has no cost or policy)."""
	cost = item_cost(item)
	if cost <= 0:
		return [], None
	company = item_company(item)
	policy = find_policy(company, item.get("item_group"))
	if not policy:
		return [], None
	rate = vat_rate(policy)
	rows = []
	any_sale = work_out(cost, policy.minimum_margin, policy)
	rows.append(
		dict(
			price_list=None,
			kind="Any sale",
			prices_include_vat=0,
			margin=policy.minimum_margin,
			vat_rate=0,
			**any_sale,
		)
	)
	for line in policy.get("price_lists") or []:
		margin = policy.wholesale_margin if line.kind == "Wholesale" else policy.retail_margin
		include = cint(line.prices_include_vat)
		worked = work_out(cost, margin, policy, rate, include)
		rows.append(
			dict(
				price_list=line.price_list,
				kind=line.kind,
				prices_include_vat=include,
				margin=margin,
				vat_rate=rate if include else 0,
				**worked,
			)
		)
	for row in rows:
		row.update(company=company, pricing_policy=policy.name, landed_cost=cost)
	return rows, policy


def refresh_item_floors(item_code):
	"""Make an Item's Price Floor records match its landed cost and policy. Returns how many it has."""
	item = frappe.get_doc("Item", item_code)
	wanted, _policy = floors_for(item)
	existing = {
		(row.price_list or ""): row.name
		for row in frappe.get_all(FLOOR, filters={"item_code": item_code}, fields=["name", "price_list"])
	}
	kept = set()
	for row in wanted:
		key = row["price_list"] or ""
		kept.add(key)
		if key in existing:
			floor = frappe.get_doc(FLOOR, existing[key])
		else:
			floor = frappe.new_doc(FLOOR)
			floor.item_code = item_code
		floor.update(row)
		floor.flags.ignore_permissions = True
		floor.save()
	for key, name in existing.items():
		if key not in kept:
			frappe.delete_doc(FLOOR, name, ignore_permissions=True, force=True)
	apply_floors_as_prices(item_code)
	return len(wanted)


def item_changed(doc, method=None):
	"""Item on_update: work the floors out again when the cost, group or owner changed."""
	if frappe.flags.in_install or frappe.flags.in_migrate:
		return
	fields = [LANDED_COST, "item_group"]
	if doc.meta.has_field(OWNER_FIELD):
		fields.append(OWNER_FIELD)
	before = doc.get_doc_before_save()
	if before is not None and not any(before.get(field) != doc.get(field) for field in fields):
		return
	if before is None and not flt(doc.get(LANDED_COST)):
		return
	refresh_item_floors(doc.name)


def item_trashed(doc, method=None):
	for name in frappe.get_all(FLOOR, filters={"item_code": doc.name}, pluck="name"):
		frappe.delete_doc(FLOOR, name, ignore_permissions=True, force=True)


def items_of_policy(policy):
	"""Item codes with a landed cost that this policy's company owns (the policy picks per Item)."""
	if frappe.get_meta("Item").has_field(OWNER_FIELD):
		owned = costed_items({OWNER_FIELD: policy.company})
		if policy.company == (settings().default_company or frappe.defaults.get_global_default("company")):
			owned += costed_items({OWNER_FIELD: ["is", "not set"]})
		return owned
	return costed_items()


def covers_no_item(policy):
	"""True when no Item belongs to the policy's company, so that the policy does nothing."""
	if not frappe.get_meta("Item").has_field(OWNER_FIELD):
		return False
	if policy.company == (settings().default_company or frappe.defaults.get_global_default("company")):
		if frappe.db.exists("Item", {OWNER_FIELD: ["is", "not set"]}):
			return False
	return not frappe.db.exists("Item", {OWNER_FIELD: policy.company})


def policy_changed(doc, method=None):
	"""Pricing Policy on_update: work out again the floors of the Items it may cover."""
	if cint(doc.enabled) and covers_no_item(doc):
		frappe.msgprint(
			_(
				"No Item has {0} as its Owning business, so this policy covers nothing yet. A policy follows the business that owns the goods, not the shop that sells them."
			).format(doc.company),
			title=_("This policy covers no Items"),
			indicator="orange",
		)
	items = items_of_policy(doc)
	if len(items) > 200 and not frappe.flags.in_test:
		frappe.enqueue(refresh_many, item_codes=items, queue="long", timeout=3600)
		frappe.msgprint(
			_("The floors of {0} items are being worked out again in the background.").format(len(items))
		)
		return
	refresh_many(items)


def refresh_many(item_codes):
	for code in item_codes:
		refresh_item_floors(code)


@frappe.whitelist()
def recalculate_all():
	"""Settings button: work out every Item's floors again (in the background)."""
	frappe.only_for(("System Manager", "Accounts Manager"))
	items = costed_items()
	frappe.enqueue(refresh_many, item_codes=items, queue="long", timeout=3600)
	return len(items)


@frappe.whitelist()
def item_floors(item_code):
	"""The Item form's table: its floors, and whether the person may use one as the price."""
	frappe.has_permission("Item", "read", item_code, throw=True)
	if not may_see_cost():
		frappe.throw(
			_(
				"Only a Pricing Approver, Accounts Manager or Purchase Manager may see an Item's lowest selling prices."
			),
			frappe.PermissionError,
		)
	rows = frappe.get_all(
		FLOOR,
		filters={"item_code": item_code},
		fields=[
			"name",
			"price_list",
			"kind",
			"floor_price",
			"floor_before_vat",
			"prices_include_vat",
			"working",
			"company",
			"pricing_policy",
		],
		order_by="price_list asc",
	)
	for row in rows:
		row.current_price = (
			frappe.db.get_value(
				"Item Price", {"item_code": item_code, "price_list": row.price_list}, "price_list_rate"
			)
			if row.price_list
			else None
		)
	return {
		"floors": rows,
		"may_set_price": bool(frappe.has_permission("Item Price", "create")),
		"enforcement": settings().enforcement,
	}


@frappe.whitelist()
def use_floor_as_price(floor):
	"""The Item form's "Use as the price": the floor becomes the Item Price of its price list."""
	if not may_see_cost():
		frappe.throw(
			_(
				"Only a Pricing Approver, Accounts Manager or Purchase Manager may use a lowest selling price."
			),
			frappe.PermissionError,
		)
	row = frappe.get_doc(FLOOR, floor)
	if not row.price_list:
		frappe.throw(_("The floor for any sale belongs to no price list, so it cannot be used as a price."))
	price = put_price(row.item_code, row.price_list, row.floor_price)
	return price.name


def _price_name(item_code, price_list):
	return frappe.db.get_value(
		"Item Price",
		{
			"item_code": item_code,
			"price_list": price_list,
			"uom": ["in", ["", None, frappe.db.get_value("Item", item_code, "stock_uom")]],
		},
		"name",
	)


def put_price(item_code, price_list, rate, ignore_permissions=False):
	"""Make rate the Item Price of the price list (changing the one there is, else a new one)."""
	name = _price_name(item_code, price_list)
	if name:
		price = frappe.get_doc("Item Price", name)
		price.price_list_rate = rate
	else:
		price = frappe.new_doc("Item Price")
		price.update({"item_code": item_code, "price_list": price_list, "price_list_rate": rate})
	price.flags.ignore_permissions = ignore_permissions
	price.save()
	return price


def apply_floors_as_prices(item_code):
	"""Requirement 6.5, when the settings ask: put each floor on its price list by itself.

	"Show the floors only" (the start) does nothing. "Where there is no price" makes an Item Price
	at the floor for a list that has none. "Also raise a price below its floor" also lifts a price
	under its floor up to it. A price at or above its floor is never lowered. Returns the lists set.
	"""
	mode = settings().apply_floor
	if mode not in (APPLY_WHERE_NONE, APPLY_AND_RAISE):
		return []
	done = []
	for row in frappe.get_all(
		FLOOR,
		filters={"item_code": item_code, "price_list": ["is", "set"]},
		fields=["price_list", "floor_price"],
	):
		name = _price_name(item_code, row.price_list)
		if name:
			if mode != APPLY_AND_RAISE:
				continue
			if flt(frappe.db.get_value("Item Price", name, "price_list_rate")) >= flt(row.floor_price):
				continue
		put_price(item_code, row.price_list, row.floor_price, ignore_permissions=True)
		done.append(row.price_list)
	return done


# --------------------------------------------------------------------------------------------
# Approvals


def validate_exception(doc):
	if flt(doc.lowest_price) <= 0:
		frappe.throw(_("Lowest Price Allowed must be more than zero."))
	if getdate(doc.valid_until) < getdate(doc.valid_from):
		frappe.throw(_("Until must be on or after From."))
	floor = floor_of(doc.item_code, doc.price_list)
	doc.floor_at_request = floor.floor_before_vat if floor else 0


def approve_exception(doc):
	if "Pricing Approver" not in frappe.get_roles():
		frappe.throw(_("Only a Pricing Approver can approve a lower price. Ask one to submit this."))
	doc.approved_by = frappe.session.user


def allowed_by_exception(item_code, price_list, price_before_vat, day=None):
	"""True when a submitted, in-date exception allows this price for this Item and price list."""
	day = getdate(day or nowdate())
	lists = [price_list, None, ""] if price_list else [None, ""]
	for row in frappe.get_all(
		EXCEPTION,
		filters={
			"item_code": item_code,
			"docstatus": 1,
			"valid_from": ["<=", day],
			"valid_until": [">=", day],
		},
		fields=["price_list", "lowest_price"],
	):
		if (row.price_list or None) in lists and flt(price_before_vat, 2) >= flt(row.lowest_price, 2):
			return True
	return False


# --------------------------------------------------------------------------------------------
# Checks


def floor_of(item_code, price_list=None):
	"""The floor of a price list, falling back to the floor of any sale."""
	if price_list:
		row = frappe.db.get_value(
			FLOOR,
			{"item_code": item_code, "price_list": price_list},
			["floor_price", "floor_before_vat", "prices_include_vat", "price_list"],
			as_dict=True,
		)
		if row:
			return row
	return frappe.db.get_value(
		FLOOR,
		{"item_code": item_code, "price_list": ["is", "not set"]},
		["floor_price", "floor_before_vat", "prices_include_vat", "price_list"],
		as_dict=True,
	)


def _skip():
	return frappe.flags.in_install or frappe.flags.in_migrate or frappe.flags.in_patch


def _report(problems, mode):
	if not problems:
		return
	message = "<br>".join(problems)
	if mode == REFUSE:
		frappe.throw(
			message
			+ "<br>"
			+ _("Use a price at or above the floor, or ask a Pricing Approver for a Price Floor Exception."),
			title=_("Below the price floor"),
		)
	frappe.msgprint(message, title=_("Below the price floor"), indicator="orange")


def check_item_price(doc, method=None):
	"""Item Price validate: a selling price below the floor of its price list."""
	mode = settings().enforcement
	if mode == DO_NOTHING or _skip() or not cint(doc.get("selling")):
		return
	floor = floor_of(doc.item_code, doc.price_list)
	if not floor:
		return
	stock_uom = frappe.db.get_value("Item", doc.item_code, "stock_uom")
	factor = _conversion(doc.item_code, doc.get("uom"), stock_uom)
	price = flt(doc.price_list_rate) / factor
	same_list = floor.price_list == doc.price_list
	limit = floor.floor_price if same_list else floor.floor_before_vat
	if flt(price, 2) >= flt(limit, 2):
		return
	before_vat = (
		floor.floor_before_vat * price / floor.floor_price if (same_list and floor.floor_price) else price
	)
	if allowed_by_exception(doc.item_code, doc.price_list, before_vat):
		return
	_report(
		[
			_("{0} on {1}: {2} is below its floor of {3}.").format(
				doc.item_code, doc.price_list, _money(price), _money(limit)
			)
		],
		mode,
	)


def check_sales_document(doc, method=None):
	"""Quotation, Sales Order, Sales Invoice, POS Invoice validate: lines below their floor."""
	mode = settings().enforcement
	if mode == DO_NOTHING or _skip() or cint(doc.get("is_return")):
		return
	if (
		doc.doctype != "Quotation"
		and doc.get("customer")
		and cint(frappe.db.get_value("Customer", doc.customer, "is_internal_customer"))
	):
		return
	refuse_bare = mode == REFUSE and settings().refuse_without_floor
	price_list = doc.get("selling_price_list")
	day = doc.get("transaction_date") or doc.get("posting_date")
	problems = []
	for line in doc.get("items") or []:
		if cint(line.get("is_free_item")) or not line.get("item_code"):
			continue
		floor = floor_of(line.item_code, price_list)
		if not floor:
			if refuse_bare and cint(frappe.db.get_value("Item", line.item_code, "is_sales_item")):
				problems.append(
					_("Row {0}: {1} has no price floor yet. Enter its landed cost first.").format(
						line.idx, line.item_code
					)
				)
			continue
		factor = flt(line.get("conversion_factor")) or 1.0
		net = flt(line.get("base_net_rate")) or flt(line.get("base_rate"))
		per_unit = net / factor
		if flt(per_unit, 2) >= flt(floor.floor_before_vat, 2):
			continue
		if allowed_by_exception(line.item_code, price_list, per_unit, day):
			continue
		problems.append(
			_("Row {0}: {1} at {2} before VAT is below its floor of {3} before VAT.").format(
				line.idx, line.item_code, _money(per_unit), _money(floor.floor_before_vat)
			)
		)
	_report(problems, mode)


def _conversion(item_code, uom, stock_uom):
	if not uom or uom == stock_uom:
		return 1.0
	factor = frappe.db.get_value(
		"UOM Conversion Detail", {"parent": item_code, "parenttype": "Item", "uom": uom}, "conversion_factor"
	)
	return flt(factor) or 1.0
