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

What it writes: its own records (Price Floor, Purchase Cost, Item Landed Cost, Price History), and an
Item Price when a person presses a button for it, or by itself where the settings or a policy say so
(``apply_floors_as_prices``; off to start). Never stock, ledger, Item or Pricing Rule records. The PIM's safety test holds the
rest of the PIM to rule 1 and this module to exactly this (``tests/test_itemproduct_pricing``).

It survives ERPNext upgrades: nothing in ERPNext is changed; it hangs on Frappe document events
(``hooks.py``), keeps its data in its own record types, and adds its Item fields with its own
set-up (``setup.py``), run again on every migrate. It imports nothing from the rest of the PIM, and
the rest of the PIM imports nothing from it, so it can move to an app of its own after launch.
"""

import math
from urllib.parse import urlencode

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, nowdate

from cetech_pim.itemproduct_pricing import history, rates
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
APPLY_AND_FOLLOW = "Keep the price at the worked-out price, up and down"
# Ticked on an Item whose price a person decided: no price of it is ever set by itself.
KEEP_PRICE = "itemproduct_keep_price"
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


def work_out(cost, margin, policy, vat_rate=0.0, include_vat=False, money=None):
	"""The floor for one price list: a dict with floor_price, floor_before_vat and the working.

	cost: the landed cost per stock unit. policy: a Pricing Policy (or a dict with its fields).
	money: for a list in another currency than the business's (D83), ``rates.of_list``: its currency and
	rate. floor_price is then in the list's currency and everything else stays in the business's, in which
	documents are checked.
	"""
	cost = flt(cost)
	extra_percent = flt(policy.get("extra_percent"))
	extra_amount = flt(policy.get("extra_amount"))
	basis = policy.get("margin_basis") or ON_TOP
	step = ROUNDING_STEPS.get(policy.get("rounding") or "Nearest pesewa", 0.01)

	base = cost + cost * extra_percent / 100.0 + extra_amount
	net = price_with_margin(base, margin, basis)
	listed = net * (1 + flt(vat_rate) / 100.0) if include_vat else net
	if money and money.foreign:
		# No tax of the business's own country stands in such a list (check_currency), and its rounding
		# steps are amounts of the business's currency: the cent, rounded up.
		floor_price = round_up(listed / money.rate, 0.01)
		floor_before_vat = flt(floor_price * money.rate, 6)
	else:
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
	if money and money.foreign:
		lines.append(
			_("at {0} = {1} {2}, rounded up").format(
				rates.in_words(money), money.currency, _money(floor_price)
			)
		)
	elif floor_price != flt(listed, 2):
		lines.append(_("rounded up to {0}").format(_money(floor_price)))
	return frappe._dict(
		floor_price=floor_price,
		floor_before_vat=floor_before_vat,
		# The parts of the price: cost + extra cost + markup + tax is the price, to the pesewa.
		extra_cost=flt(base - cost, 6),
		margin_amount=flt(floor_before_vat - base, 6),
		vat_amount=0.0 if money and money.foreign else flt(floor_price - floor_before_vat, 6),
		working="; ".join(lines),
	)


def _money(value, currency=None):
	"""The amount, with the code of a currency abroad before it: $ alone says three of them."""
	return f"{currency} {flt(value):,.2f}" if currency else f"{flt(value):,.2f}"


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
		use_estimates=cint(values.get("use_estimates")),
	)


def company_currency(company):
	return (company and frappe.get_cached_value("Company", company, "default_currency")) or (
		frappe.db.get_default("currency")
	)


def item_is_going(item_code):
	"""True while the Item is being deleted, so that its costs' own deletion works nothing out."""
	return frappe.flags.itemproduct_item_going == item_code


def item_company(item):
	"""The business whose policy applies: the Item's Owning business, else the settings' company."""
	owner = item.get(OWNER_FIELD) if frappe.get_meta("Item").has_field(OWNER_FIELD) else None
	return owner or settings().default_company or frappe.defaults.get_global_default("company")


def costed_items(filters=None):
	"""Item codes that have a cost in use (costs.cost_of)."""
	from cetech_pim.itemproduct_pricing import costs

	filters = filters or {}
	items = set(frappe.get_all("Item", filters={**filters, LANDED_COST: [">", 0]}, pluck="name"))
	known = costs.codes_with_cost()
	if known:
		items |= known & set(frappe.get_all("Item", filters=filters, pluck="name"))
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


def _policy_tax_template(policy):
	template = policy.get("tax_template") or frappe.db.get_value(
		"Sales Taxes and Charges Template",
		{"company": policy.company, "is_default": 1, "disabled": 0},
		"name",
	)
	if not template or cint(frappe.db.get_value("Sales Taxes and Charges Template", template, "disabled")):
		return None
	return template


def vat_rate(policy):
	"""VAT + NHIL + GETFund in percent, from the policy's template or the company's default one."""
	template = _policy_tax_template(policy)
	if not template:
		return 0.0
	return flt(sum(_tax_rows(template).values()), 4)


def _tax_rows(template):
	"""{account: rate} of a sales tax template's rows on the net total."""
	rates = {}
	for row in frappe.get_all(
		"Sales Taxes and Charges",
		filters={"parenttype": "Sales Taxes and Charges Template", "parent": template},
		fields=["charge_type", "rate", "account_head"],
	):
		if row.charge_type == "On Net Total":
			rates[row.account_head] = flt(rates.get(row.account_head)) + flt(row.rate)
	return rates


def _item_tax_template(item, company):
	"""The Item Tax Template ERPNext gives a sale of this Item: its own, else its nearest group's."""
	places = [("Item", item.get("name"))]
	group = item.get("item_group")
	while group:
		places.append(("Item Group", group))
		group = frappe.get_cached_value("Item Group", group, "parent_item_group")
	today = getdate(nowdate())
	for parenttype, parent in places:
		rows = [
			row
			for row in frappe.get_all(
				"Item Tax",
				filters={"parenttype": parenttype, "parent": parent},
				fields=["item_tax_template", "tax_category", "valid_from", "maximum_net_rate"],
				order_by="valid_from desc, idx asc",
			)
			if not row.tax_category
			and not flt(row.maximum_net_rate)
			and (not row.valid_from or getdate(row.valid_from) <= today)
		]
		for row in rows:
			template = frappe.get_cached_value(
				"Item Tax Template", row.item_tax_template, ["name", "company", "disabled"], as_dict=True
			)
			if template and template.company == company and not cint(template.disabled):
				return template.name
	return None


def item_vat_rate(item, policy):
	"""The tax rate in this Item's price: the policy's, except for goods taxed differently.

	Goods that are exempt or at another rate carry an Item Tax Template in ERPNext, on the Item or its
	item group. Its rates take the place of the sales template's, account by account, as on an invoice.
	Returns the rate, and whether the goods have a tax treatment of their own.
	"""
	usual = vat_rate(policy)
	own = _item_tax_template(item, policy.get("company"))
	if not own:
		return usual, False
	template = _policy_tax_template(policy)
	if not template:
		return usual, False
	rates = _tax_rows(template)
	for row in frappe.get_all(
		"Item Tax Template Detail",
		filters={"parent": own},
		fields=["tax_type", "tax_rate", "not_applicable"],
	):
		if row.tax_type in rates:
			rates[row.tax_type] = 0.0 if cint(row.not_applicable) else flt(row.tax_rate)
	return flt(sum(rates.values()), 4), True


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
		check_currency(doc.company, row.price_list, cint(row.prices_include_vat))
	if cint(doc.enabled) and any(cint(row.prices_include_vat) for row in doc.get("price_lists") or []):
		if not vat_rate(doc):
			frappe.msgprint(
				_(
					"No tax rate was found for {0}, so the prices are worked out without tax. Choose a Tax Template for VAT, or leave it so if this business charges none."
				).format(doc.company),
				title=_("No tax in the prices"),
				indicator="orange",
			)
	doc.example = example_text(doc)
	doc.policy_title = policy_title(doc)


def check_currency(company, price_list, include_vat=False):
	"""A list in another currency needs ERPNext's rate for it, and holds no tax of this business's country."""
	money = rates.of_list(company, price_list)
	if not money.foreign:
		return
	if include_vat:
		frappe.throw(
			_(
				"{0} is in {1}, so the tax of {2} does not belong in its prices. Untick Prices Include VAT for it."
			).format(price_list, money.currency, company)
		)
	if not money.rate:
		frappe.throw(
			_(
				"The prices of {0} are in {1}, but the costs of {2} are in {3}, and ERPNext has no rate for them. Add one under Currency Exchange first: from {1} to {3}, with For Selling ticked."
			).format(price_list, money.currency, company, money.home)
		)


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
	from cetech_pim.itemproduct_pricing import costs

	known = costs.cost_of(item)
	cost = known.cost
	if cost <= 0 or cint(item.get("has_variants")):
		return [], None
	company = item_company(item)
	policy = find_policy(company, item.get("item_group"))
	if not policy:
		return [], None
	rate, _own_tax = item_vat_rate(item, policy)
	rows = []
	home = company_currency(company)
	any_sale = work_out(cost, policy.minimum_margin, policy)
	rows.append(
		dict(
			price_list=None,
			kind="Any sale",
			prices_include_vat=0,
			margin=policy.minimum_margin,
			vat_rate=0,
			currency=home,
			exchange_rate=0,
			rate_date=None,
			**any_sale,
		)
	)
	for line in policy.get("price_lists") or []:
		margin = policy.wholesale_margin if line.kind == "Wholesale" else policy.retail_margin
		include = cint(line.prices_include_vat)
		money = rates.of_list(company, line.price_list)
		if money.foreign and (not money.rate or include):
			# Its rate was taken away, or the list got another currency: no floor is better than a wrong one.
			continue
		worked = work_out(cost, margin, policy, rate, include, money)
		rows.append(
			dict(
				price_list=line.price_list,
				kind=line.kind,
				prices_include_vat=include,
				margin=margin,
				vat_rate=rate if include else 0,
				currency=money.currency,
				exchange_rate=money.rate if money.foreign else 0,
				rate_date=money.date,
				**worked,
			)
		)
	for row in rows:
		row.update(company=company, pricing_policy=policy.name, landed_cost=cost, cost_basis=known.basis)
	return rows, policy


def refresh_item_floors(item_code):
	"""Make an Item's Price Floor records match its landed cost and policy. Returns how many it has."""
	item = frappe.get_doc("Item", item_code)
	wanted, policy = floors_for(item)
	have = frappe.get_all(
		FLOOR, filters={"item_code": item_code}, fields=["name", "price_list", "landed_cost"]
	)
	existing = {(row.price_list or ""): row.name for row in have}
	history.write(
		history.COST,
		item_code,
		have[0].landed_cost if have else 0,
		wanted[0]["landed_cost"] if wanted else 0,
		currency=company_currency(item_company(item)),
		uom=item.stock_uom,
		reason=_("Cost used: {0}").format(_(wanted[0]["cost_basis"]))
		if wanted
		else _("No cost in use any more"),
	)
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
	if policy:
		apply_floors_as_prices(item, policy)
	return len(wanted)


def item_changed(doc, method=None):
	"""Item on_update: work the floors out again when the cost, group or owner changed."""
	if frappe.flags.in_install or frappe.flags.in_migrate:
		return
	fields = [LANDED_COST, "item_group", KEEP_PRICE]
	if doc.meta.has_field(OWNER_FIELD):
		fields.append(OWNER_FIELD)
	before = doc.get_doc_before_save()
	if before is None and not flt(doc.get(LANDED_COST)):
		return
	if before is not None:
		same_tax = _taxes_of(before) == _taxes_of(doc)
		if same_tax and not any(before.get(field) != doc.get(field) for field in fields):
			return
	refresh_item_floors(doc.name)


def _taxes_of(item):
	return [(row.item_tax_template, str(row.valid_from or "")) for row in item.get("taxes") or []]


def item_trashed(doc, method=None):
	"""Item on_trash: its floors and costs go with it; its price history stays."""
	frappe.flags.itemproduct_item_going = doc.name
	try:
		for doctype in ("Item Landed Cost", PURCHASE_COST_RECORD):
			for name in frappe.get_all(doctype, filters={"item_code": doc.name}, pluck="name"):
				frappe.delete_doc(doctype, name, ignore_permissions=True, force=True)
	finally:
		frappe.flags.itemproduct_item_going = None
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
		_in_background(items)
		frappe.msgprint(
			_("The floors of {0} items are being worked out again in the background.").format(len(items))
		)
		return
	refresh_many(items)


def _in_background(items):
	# After the commit: a worker that started at once would read the policy as it was before.
	frappe.enqueue(
		refresh_many,
		item_codes=items,
		save_as_you_go=True,
		queue="long",
		timeout=3600,
		enqueue_after_commit=True,
	)


def refresh_many(item_codes, save_as_you_go=False):
	"""Work many Items out. One that fails is left as it was and written to the Error Log.

	save_as_you_go: commit every 100 Items, for the background job, so that a long run neither holds
	its locks to the end nor loses everything when it is stopped. Returns the Items that failed.
	"""
	failed = []
	for number, code in enumerate(item_codes, start=1):
		frappe.db.savepoint("itemproduct_item")
		messages = len(frappe.local.message_log)
		try:
			refresh_item_floors(code)
		except frappe.QueryDeadlockError:
			raise  # The database has undone every savepoint with it. The background job is started again by Frappe.
		except Exception:
			frappe.db.rollback(save_point="itemproduct_item")
			del frappe.local.message_log[messages:]
			frappe.log_error(title=f"ItemProduct Pricing: {code} was not worked out")
			failed.append(code)
		if save_as_you_go and number % 100 == 0:
			frappe.db.commit()
	return failed


def tax_template_changed(doc, method=None):
	"""Sales Taxes and Charges Template on_update: a new rate, or another default, changes the prices."""
	if frappe.flags.in_install or frappe.flags.in_migrate:
		return
	before = doc.get_doc_before_save()

	def read(template):
		return (
			cint(template.get("is_default")),
			cint(template.get("disabled")),
			[(row.charge_type, row.account_head, flt(row.rate)) for row in template.get("taxes") or []],
		)

	if before is not None and read(before) == read(doc):
		return
	for row in frappe.get_all(
		POLICY, filters={"company": doc.company, "enabled": 1}, fields=["name", "tax_template"]
	):
		if row.tax_template in (None, "", doc.name):
			policy = frappe.get_doc(POLICY, row.name)
			policy.db_set("example", example_text(policy), update_modified=False)
			policy_changed(policy)


def settings_changed(doc):
	"""Settings on_update: another choice of which cost counts changes which Items have a price.

	Every Item that has a cost now, or had floors before, is worked out again in the background, so
	that nobody has to know that a button must be pressed after the tick.
	"""
	if frappe.flags.in_install or frappe.flags.in_migrate or frappe.flags.in_patch:
		return 0
	before = doc.get_doc_before_save()
	if before is None or all(
		(before.get(name) or "") == (doc.get(name) or "") for name in ("use_estimates", "cost_source")
	):
		return 0
	frappe.clear_document_cache(SETTINGS, SETTINGS)
	items = sorted(set(costed_items()) | set(frappe.get_all(FLOOR, pluck="item_code")))
	if items:
		_in_background(items)
		frappe.msgprint(
			_("{0} items are being worked out again in the background.").format(len(items)),
			alert=True,
		)
	return len(items)


@frappe.whitelist()
def recalculate_all():
	"""Settings button: work out every Item's floors again (in the background)."""
	frappe.only_for(("System Manager", "Accounts Manager"))
	items = costed_items()
	_in_background(items)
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
			"landed_cost",
			"cost_basis",
			"extra_cost",
			"margin",
			"margin_amount",
			"vat_rate",
			"vat_amount",
			"currency",
			"exchange_rate",
			"rate_date",
		],
		order_by="price_list asc",
	)
	for row in rows:
		now = price_record(item_code, row.price_list) if row.price_list else None
		row.current_price = now.price_list_rate if now else None
	return {
		"floors": rows,
		"may_set_price": bool(frappe.has_permission("Item Price", "create")),
		"enforcement": mode_of(rows[0]) if rows else settings().enforcement,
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
	with history.because(_("A person pressed Use as the price")):
		price = put_price(row.item_code, row.price_list, row.floor_price)
	return price.name


def price_record(item_code, price_list):
	"""The price of one stock unit for anyone: not a customer's own, a batch's or an expired one."""
	unit = frappe.db.get_value("Item", item_code, "stock_uom")
	today = getdate(nowdate())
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


def put_price(item_code, price_list, rate, ignore_permissions=False):
	"""Make rate the Item Price of the price list (changing the one there is, else a new one)."""
	record = price_record(item_code, price_list)
	if record:
		price = frappe.get_doc("Item Price", record.name)
		price.price_list_rate = rate
	else:
		price = frappe.new_doc("Item Price")
		price.update({"item_code": item_code, "price_list": price_list, "price_list_rate": rate})
	price.flags.ignore_permissions = ignore_permissions
	price.save()
	return price


def apply_floors_as_prices(item, policy):
	"""Requirement 6.5, when the policy or the settings ask: put each worked-out price on its list.

	"Show the floors only" (the start) does nothing. "Where a list has no price" makes an Item Price
	for a list that has none. "Also raise" also lifts a price under its floor up to it. "Keep the price
	at the worked-out price" makes the price follow, up and down (D71).

	Left alone in every case: a disabled Item; an Item whose price a person keeps (KEEP_PRICE); a cost
	that was itself worked back from the price; and a list with tax in its prices when no tax rate is
	found, because a missing tax template would lower every price. Returns the lists set.
	"""
	from cetech_pim.itemproduct_pricing import costs

	mode = policy.get("apply_floor") or settings().apply_floor
	if mode not in (APPLY_WHERE_NONE, APPLY_AND_RAISE, APPLY_AND_FOLLOW):
		return []
	if cint(item.get("disabled")) or cint(item.get(KEEP_PRICE)):
		return []
	done = []
	for row in frappe.get_all(
		FLOOR,
		filters={"item_code": item.name, "price_list": ["is", "set"]},
		fields=[
			"price_list",
			"floor_price",
			"prices_include_vat",
			"vat_rate",
			"cost_basis",
			"company",
			"currency",
			"exchange_rate",
			"rate_date",
		],
	):
		if row.cost_basis == costs.WORKED_BACK:
			continue
		if not cint(frappe.db.get_value("Price List", row.price_list, "enabled")):
			continue
		if cint(row.prices_include_vat) and not flt(row.vat_rate) and not item_vat_rate(item, policy)[1]:
			continue
		record = price_record(item.name, row.price_list)
		if record:
			now, wanted = flt(record.price_list_rate, 2), flt(row.floor_price, 2)
			if mode == APPLY_WHERE_NONE or now == wanted or (now > wanted and mode != APPLY_AND_FOLLOW):
				continue
		why = _("Worked out from the landed cost, the markup and the tax")
		if row.exchange_rate:
			why = _("Worked out from the landed cost and the markup, at {0}").format(
				rates.in_words_of_floor(row)
			)
		with history.because(why):
			put_price(item.name, row.price_list, row.floor_price, ignore_permissions=True)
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
	# A lower price for one list is written in that list's currency, one for every list in the business's.
	company = floor.company if floor else item_company(frappe.get_cached_doc("Item", doc.item_code))
	money = rates.of_list(company, doc.price_list) if doc.price_list else None
	doc.currency = money.currency if money else company_currency(company)
	if money and money.foreign and not money.rate:
		frappe.throw(
			_("ERPNext has no rate from {0} to {1}. Add one under Currency Exchange first.").format(
				money.currency, money.home
			)
		)
	doc.floor_at_request = 0
	if floor:
		doc.floor_at_request = flt(floor.floor_before_vat / (money.rate if money else 1), 2)


def approve_exception(doc):
	if "Pricing Approver" not in frappe.get_roles():
		frappe.throw(_("Only a Pricing Approver can approve a lower price. Ask one to submit this."))
	doc.approved_by = frappe.session.user


def tell_about_exception(doc, approved=False):
	"""A lower price was asked for: the Pricing Approvers hear of it. It was approved: whoever asked does."""
	from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification

	if approved:
		people = [doc.owner]
		subject = _("A lower price for {0} was approved. You may save the price now.").format(doc.item_code)
	else:
		people = frappe.get_all(
			"Has Role", filters={"role": "Pricing Approver", "parenttype": "User"}, pluck="parent"
		)
		subject = _("{0} asks for a lower price for {1}. Please approve it or not.").format(
			frappe.utils.get_fullname(doc.owner), doc.item_code
		)
	people = frappe.get_all(
		"User",
		filters={"name": ["in", list({*people, ""} - {frappe.session.user})], "enabled": 1},
		pluck="name",
	)
	if people:
		enqueue_create_notification(
			people,
			{
				"type": "Alert",
				"document_type": doc.doctype,
				"document_name": doc.name,
				"subject": subject,
				"from_user": frappe.session.user,
			},
		)


def allowed_by_exception(item_code, price_list, price_before_vat, day=None, listed=None):
	"""True when a submitted, in-date exception allows this price for this Item and price list.

	price_before_vat is in the currency of the business, as documents are checked. listed: the same price in
	the currency of a list abroad, when it is known in it: then no rate comes between it and the permission.
	"""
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
		if (row.price_list or None) not in lists:
			continue
		price, lowest = flt(price_before_vat), flt(row.lowest_price)
		if row.price_list:
			floor = floor_of(item_code, row.price_list)
			if floor and floor.price_list and flt(floor.exchange_rate):
				if listed is None:
					lowest *= flt(floor.exchange_rate)
				else:
					price = flt(listed)
			elif floor and rates.of_list(floor.company, row.price_list).foreign:
				# Written in another currency, and there is no rate any more: it says nothing about cedis.
				continue
		if flt(price, 2) >= flt(lowest, 2):
			return True
	return False


# --------------------------------------------------------------------------------------------
# Checks


FLOOR_FIELDS = (
	"floor_price",
	"floor_before_vat",
	"prices_include_vat",
	"price_list",
	"company",
	"pricing_policy",
	"exchange_rate",
	"currency",
)


def mode_of(floor):
	"""What happens below this floor: as its policy says, else as the settings say (D83)."""
	own = floor.pricing_policy and frappe.get_cached_value(POLICY, floor.pricing_policy, "enforcement")
	return own or settings().enforcement


def _refused_without_floor(item_code):
	"""True for stocked goods whose own business refuses prices below the lowest: without one, nobody can tell."""
	item = frappe.get_cached_doc("Item", item_code)
	if not cint(item.is_stock_item) or cint(item.has_variants):
		return False
	policy = find_policy(item_company(item), item.item_group)
	return bool(policy) and policy.get("enforcement") == REFUSE


def nothing_is_checked():
	"""True while neither the settings nor any policy in use asks for a check: then no record is read."""
	return settings().enforcement == DO_NOTHING and not frappe.db.exists(
		POLICY, {"enabled": 1, "enforcement": ["in", [WARN, REFUSE]]}
	)


def floor_of(item_code, price_list=None):
	"""The floor of a price list, falling back to the floor of any sale."""
	if price_list:
		row = frappe.db.get_value(
			FLOOR,
			{"item_code": item_code, "price_list": price_list},
			FLOOR_FIELDS,
			as_dict=True,
		)
		if row:
			return row
	return frappe.db.get_value(
		FLOOR,
		{"item_code": item_code, "price_list": ["is", "not set"]},
		FLOOR_FIELDS,
		as_dict=True,
	)


def _skip():
	return frappe.flags.in_install or frappe.flags.in_migrate or frappe.flags.in_patch


def _report(problems, mode, ask=None):
	"""ask: the address where a lower price is asked for, already filled in."""
	if not problems:
		return
	message = "<br>".join(problems)
	if mode == REFUSE:
		frappe.throw(
			message
			+ "<br>"
			+ _("Use a price at or above the floor, or ask a Pricing Approver for a Price Floor Exception.")
			+ (
				f'<br><br><a class="btn btn-default btn-sm" href="{ask}">{_("Ask for this price")}</a>'
				if ask
				else ""
			),
			title=_("Below the price floor"),
		)
	frappe.msgprint(message, title=_("Below the price floor"), indicator="orange")


def _asking_for(doc, price):
	"""The request for a lower price, filled in. price is before VAT, as the request asks for it."""
	if not frappe.has_permission("Price Floor Exception", "create"):
		return None
	asked = {"item_code": doc.item_code, "price_list": doc.price_list, "lowest_price": flt(price, 2)}
	return "/desk/price-floor-exception/new?" + urlencode(asked)


def check_item_price(doc, method=None):
	"""Item Price validate: a selling price below the floor of its price list."""
	if _skip() or not cint(doc.get("selling")) or nothing_is_checked():
		return
	floor = floor_of(doc.item_code, doc.price_list)
	if not floor:
		if _refused_without_floor(doc.item_code):
			frappe.throw(
				_("{0} has no lowest price yet. Write its landed cost first, then its price.").format(
					doc.item_code
				),
				title=_("No lowest price"),
			)
		return
	mode = mode_of(floor)
	if mode == DO_NOTHING:
		return
	stock_uom = frappe.db.get_value("Item", doc.item_code, "stock_uom")
	factor = _conversion(doc.item_code, doc.get("uom"), stock_uom)
	price = flt(doc.price_list_rate) / factor
	same_list = floor.price_list == doc.price_list
	if not same_list:
		money = rates.of_list(floor.company, doc.price_list)
		if money.foreign:
			# The floor of any sale is in the business's currency: dollars are not held against cedis.
			policy = find_policy(floor.company, frappe.get_cached_value("Item", doc.item_code, "item_group"))
			named = policy and any(row.price_list == doc.price_list for row in policy.price_lists)
			if named and not money.rate:
				words = _(
					"{0} cannot be checked against its lowest price: ERPNext has no rate from {1} to {2}. Add one under Currency Exchange."
				).format(doc.price_list, money.currency, money.home)
				if mode == REFUSE:
					frappe.throw(words, title=_("No exchange rate"))
				frappe.msgprint(words, alert=True)
				return
			frappe.msgprint(
				_(
					"No lowest price is checked on {0}: it is in another currency, and the pricing policy of {1} does not name it."
				).format(doc.price_list, floor.company),
				alert=True,
			)
			return
	limit = floor.floor_price if same_list else floor.floor_before_vat
	if flt(price, 2) >= flt(limit, 2):
		return
	before_vat = (
		floor.floor_before_vat * price / floor.floor_price if (same_list and floor.floor_price) else price
	)
	listed = price if same_list and flt(floor.exchange_rate) else None
	if allowed_by_exception(doc.item_code, doc.price_list, before_vat, listed=listed):
		return
	_report(
		[
			_("{0} on {1}: {2} is below its floor of {3}.").format(
				doc.item_code,
				doc.price_list,
				_money(price, None if listed is None else floor.currency),
				_money(limit, None if listed is None else floor.currency),
			)
		],
		mode,
		_asking_for(doc, before_vat if listed is None else listed) if same_list else None,
	)


def check_sales_document(doc, method=None):
	"""Quotation, Sales Order, Sales Invoice, POS Invoice validate: lines below their floor."""
	if _skip() or cint(doc.get("is_return")) or nothing_is_checked():
		return
	if (
		doc.doctype != "Quotation"
		and doc.get("customer")
		and cint(frappe.db.get_value("Customer", doc.customer, "is_internal_customer"))
	):
		return
	refuse_bare = settings().enforcement == REFUSE and settings().refuse_without_floor
	price_list = doc.get("selling_price_list")
	day = doc.get("transaction_date") or doc.get("posting_date")
	problems = {REFUSE: [], WARN: []}
	for line in doc.get("items") or []:
		if cint(line.get("is_free_item")) or not line.get("item_code"):
			continue
		floor = floor_of(line.item_code, price_list)
		if not floor:
			if refuse_bare and cint(frappe.db.get_value("Item", line.item_code, "is_sales_item")):
				problems[REFUSE].append(
					_("Row {0}: {1} has no price floor yet. Enter its landed cost first.").format(
						line.idx, line.item_code
					)
				)
			elif _refused_without_floor(line.item_code):
				problems[REFUSE].append(
					_("Row {0}: {1} has no lowest price yet. Write its landed cost first.").format(
						line.idx, line.item_code
					)
				)
			continue
		mode = mode_of(floor)
		if mode == DO_NOTHING:
			continue
		factor = flt(line.get("conversion_factor")) or 1.0
		net = flt(line.get("base_net_rate")) or flt(line.get("base_rate"))
		per_unit, limit, listed = net / factor, floor.floor_before_vat, None
		if floor.price_list and flt(floor.exchange_rate) and doc.get("currency") == floor.currency:
			# The sale is in the list's own currency: a rate that moved since does not come between them.
			listed = (flt(line.get("net_rate")) or flt(line.get("rate"))) / factor
			limit = floor.floor_price
		if flt(per_unit if listed is None else listed, 2) >= flt(limit, 2):
			continue
		if allowed_by_exception(line.item_code, price_list, per_unit, day, listed):
			continue
		problems[mode].append(
			_("Row {0}: {1} at {2} before VAT is below its floor of {3} before VAT.").format(
				line.idx,
				line.item_code,
				_money(per_unit) if listed is None else _money(listed, floor.currency),
				_money(limit) if listed is None else _money(limit, floor.currency),
			)
		)
	_report(problems[WARN], WARN)
	_report(problems[REFUSE], REFUSE)


def _conversion(item_code, uom, stock_uom):
	if not uom or uom == stock_uom:
		return 1.0
	factor = frappe.db.get_value(
		"UOM Conversion Detail", {"parent": item_code, "parenttype": "Item", "uom": uom}, "conversion_factor"
	)
	return flt(factor) or 1.0
