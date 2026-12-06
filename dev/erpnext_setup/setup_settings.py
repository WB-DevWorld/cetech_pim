"""ERPNext set-up for CETECH Ghana that needs no answer from Frank (Lane 2, step 12.2).

Run from the bench's `sites` folder, as plain Python (never with bench console):

	../env/bin/python /path/to/setup_settings.py <site> [options]

Without --apply it only reads, and says for each setting what it is now and what it would become.
Nothing is written. With --apply it writes, in one go: if any step fails, nothing is kept.
Running it again changes nothing the second time.

Options:
	--apply                  write the changes (default: dry run, reading only)
	--include-held           also apply the steps marked "held" (they wait for Frank, go-live or each
	                         person's phone; a dry run always shows what they would change)
	--group A,C              only the steps of these groups (the groups of the 78-question sheet)
	--only A2,C4             only these steps
	--purchase-approver <login>   the login that approves purchase orders above GHS 5,000 (question 49);
	                         without it that step is skipped
	--list                   list the steps and stop (no site needed)

Each line reads: [step | question or plan item] what is looked at: what was found -> what happens.
Nothing here prints a password, a key, an account number or a customer's details; numbers of five
digits or more in a name are shown as "...".

The README beside this file gives, for each step: the question number, what it sets, the default and
how to undo it.
"""

import re
import sys
from collections import Counter
from dataclasses import dataclass

COMPANY = "CETECH Ghana"
POS_PROFILE = "Nmai Dzorn Branch"
WALK_IN = "Walk in"
SHARED_COST_CENTRE = "Shared Operations"
CARD_MODE = "Credit Card"  # production calls its card mode "Credit Card" (read on the copy, 4 Dec 2026)
TILL_MODES = ("Cash", "Mobile Money", CARD_MODE)  # B10's default: Cash, Mobile Money, Card
EXCLUSIVE = "Exclusive - Ghana Standard Sales 2026"  # production's two sales tax templates (titles)
INCLUSIVE = "Inclusive - Ghana Standard Sales 2026"
ZERO_RATED = "Zero-rated - Ghana Sales 2026"
EXEMPT = "Exempt - Ghana Sales 2026"
# The three output tax accounts production already has, and the rates in force from 1 Jan 2026
# (VAT 15%, NHIL 2.5%, GETFund 2.5%, all on the VAT-exclusive value: the plan, "Ghana rules rechecked").
OUTPUT_TAXES = (("Output VAT Payable", 15.0), ("Output NHIL Payable", 2.5), ("Output GETFund Payable", 2.5))
WHT_FROM, WHT_TO = "2026-01-01", "2027-12-31"
# Income-tax withholding when CETECH pays (plan item 14 and "Ghana rules rechecked"): name, rate,
# cumulative threshold in GHS a year, the payable account it posts to.
WHT_CATEGORIES = (
	("WHT Goods 3%", 3.0, 2000.0, "WHT Payable - Goods"),
	("WHT Works 5%", 5.0, 2000.0, "WHT Payable - Works"),
	("WHT Services 7.5%", 7.5, 2000.0, "WHT Payable - Services"),
	("WHT Services by individuals 7.5%", 7.5, 0.0, "WHT Payable - Services"),
	("WHT Rent residential 8%", 8.0, 0.0, "WHT Payable - Other"),
	("WHT Rent commercial 15%", 15.0, 0.0, "WHT Payable - Other"),
	("WHT Commission to agents 10%", 10.0, 0.0, "WHT Payable - Other"),
	("WHT Directors fees 20%", 20.0, 0.0, "WHT Payable - Other"),
)
TWO_FACTOR_ROLES = ("System Manager", "Accounts Manager", "Sales Manager")
# The general wholesale selling list (B3) carries the name of its customer group, B2B Users, as each
# wholesale group's list does; "Wholesale" stays only as the heading of the customer group tree (plan of
# 5 Dec 2026, section 7, "Names"). The store app's go-live set-up (dev/go_live/ghana_setup.py) makes and
# expects the same list. Up to 6 Dec 2026 this script called it "Wholesale".
GENERAL_LIST = "B2B Users"
EARLIER_LIST = "Wholesale"
# Frank's answer 43 (5 Dec 2026): Delivery Income has ERPNext's Account Type "Chargeable", so that ERPNext
# offers it when a delivery charge is added by hand to a Sales Order's taxes and charges.
DELIVERY_INCOME = "Delivery Income"
CHARGEABLE = "Chargeable"

CHANGED, WOULD, RIGHT, HELD, SKIPPED, NOTE = (
	"changed",
	"would change",
	"already right",
	"held",
	"skipped",
	"note",
)


def say(*parts):
	print(" ".join(str(p) for p in parts), flush=True)


def show(value):
	"""A value as printed: empty shown as (empty), long digit runs (account numbers) hidden."""
	if value is None or value == "":
		return "(empty)"
	if isinstance(value, float) and value.is_integer():
		value = int(value)
	return re.sub(r"\d{5,}", "...", str(value))


def same(a, b):
	if a in (None, "") and b in (None, ""):
		return True
	try:
		return float(a) == float(b)
	except (TypeError, ValueError):
		return str(a) == str(b)


@dataclass
class Step:
	code: str
	ref: str
	title: str
	held: str
	fn: object


STEPS = []


def step(code, ref, title, held=""):
	def deco(fn):
		STEPS.append(Step(code, ref, title, held, fn))
		return fn

	return deco


class Run:
	def __init__(self, apply, include_held, approver):
		self.apply = apply
		self.include_held = include_held
		self.approver = approver
		self.counts = Counter()
		self.step = None
		self.mode_accounts_to_come = set()  # modes of payment a step in this run gives an account to
		self.accounts_to_come = set()  # accounts a dry run would make
		self.abbr = None

	def writes(self):
		return self.apply and (not self.step.held or self.include_held)

	def line(self, text, status, why=""):
		st = self.step
		if status in (CHANGED, WOULD) and st.held and not self.writes():
			status = HELD
			why = f"would change; {st.held}"
		elif status == WOULD and self.apply:
			status = CHANGED
		self.counts[status] += 1
		say(f"[{st.code} | {st.ref}] {text}: {status}" + (f" ({why})" if why else ""))

	def change(self, text, why=""):
		self.line(text, CHANGED if self.writes() else WOULD, why)

	def full(self, name):
		return f"{name} - {self.abbr}"


# ---------------------------------------------------------------- helpers


def set_fields(run, doctype, name, wanted, label):
	"""Set fields on one record (name None: a single). Prints one line a field."""
	import frappe

	doc = frappe.get_single(doctype) if name is None else frappe.get_doc(doctype, name)
	todo = {}
	for field, want in wanted.items():
		have = doc.get(field)
		words = doc.meta.get_label(field) or field
		if same(have, want):
			run.line(f"{label}, {words}: {show(have)}", RIGHT)
		else:
			todo[field] = want
			run.change(f"{label}, {words}: {show(have)} -> {show(want)}")
	if todo and run.writes():
		doc.update(todo)
		doc.save()
	return doc


def group_account(run, *candidates):
	"""The first account group found. A candidate is ("field", company field) for the group holding
	that company default, or ("group", account name) for a group of that name."""
	import frappe

	for kind, value in candidates:
		if kind == "field":
			acct = frappe.get_cached_value("Company", COMPANY, value)
			parent = acct and frappe.db.get_value("Account", acct, "parent_account")
			if parent:
				return parent
		else:
			parent = frappe.db.get_value(
				"Account", {"company": COMPANY, "is_group": 1, "account_name": value}, "name"
			)
			if parent:
				return parent
	return None


def ensure_account(run, account_name, parents, account_type="", set_type=False):
	"""Make a ledger account under the first parent group found. Returns its name (made, found, or
	to be made in a dry run), or None when there is nowhere to put it.

	With set_type, an account that exists also gets account_type when its Account Type is empty; one
	with another type is left as it is, in a held line for a person."""
	import frappe

	found = frappe.db.get_value(
		"Account",
		{"company": COMPANY, "account_name": account_name, "is_group": 0},
		["name", "parent_account", "disabled", "account_type"],
		as_dict=True,
	)
	if found:
		if found.disabled:
			run.line(f"account {show(found.name)}", SKIPPED, "it exists but is disabled; left for a person")
			return None
		where = f"account {show(found.name)} (under {show(found.parent_account)})"
		if not set_type:
			run.line(where, RIGHT)
		elif found.account_type == account_type:
			run.line(f"{where}, Account Type: {account_type}", RIGHT)
		elif not found.account_type:
			run.change(f"{where}, Account Type: (empty) -> {account_type}")
			if run.writes():
				doc = frappe.get_doc("Account", found.name)
				doc.account_type = account_type
				doc.save()
		else:
			run.line(
				f"{where}, Account Type: {show(found.account_type)}",
				HELD,
				f"the set-up wants {account_type}; another type is set, so it is left as it is for a person "
				"to change on the account, if Frank agrees",
			)
		return found.name
	parent = group_account(run, *parents)
	if not parent:
		run.line(f"account {account_name}", SKIPPED, "no parent group found in the chart; nothing made")
		return None
	name = run.full(account_name)
	run.change(
		f"account {name}: missing -> made under {show(parent)}"
		+ (f", type {account_type}" if account_type else "")
	)
	run.accounts_to_come.add(name)
	if run.writes():
		doc = frappe.get_doc(
			{
				"doctype": "Account",
				"account_name": account_name,
				"parent_account": parent,
				"company": COMPANY,
				"is_group": 0,
				"account_type": account_type,
			}
		).insert()
		name = doc.name
	return name


def exists(doctype, name):
	import frappe

	return bool(name) and bool(frappe.db.exists(doctype, name))


def ensure_tax_rows(run, doc, child_field, wanted, label, account_field, rate_field, extra=None):
	"""Make a tax table hold one row per wanted account with the wanted rate. Rows for other accounts
	are reported and left. Returns True when something changed."""
	extra = extra or {}
	rows = {r.get(account_field): r for r in doc.get(child_field)}
	changed = False
	for account, rate in wanted:
		row = rows.get(account)
		if row is None:
			run.change(f"{label}: row {show(account)} {show(rate)}%: missing -> added")
			doc.append(child_field, {account_field: account, rate_field: rate, **extra})
			changed = True
			continue
		diffs = [
			(f, row.get(f), v) for f, v in ({rate_field: rate} | extra).items() if not same(row.get(f), v)
		]
		if diffs:
			for f, have, want in diffs:
				run.change(f"{label}: row {show(account)}, {f}: {show(have)} -> {show(want)}")
				row.set(f, want)
			changed = True
		else:
			run.line(f"{label}: row {show(account)} {show(rate)}%", RIGHT)
	for account in rows:
		if account not in dict(wanted):
			run.line(f"{label}: row {show(account)}", NOTE, "a row this script does not know; left as it is")
	return changed


def output_tax_accounts(run):
	"""The three output tax accounts, or None (with a line saying which is missing)."""
	accounts = []
	for name, rate in OUTPUT_TAXES:
		full = run.full(name)
		if not exists("Account", full):
			run.line(f"account {full}", SKIPPED, "the output tax account is missing; nothing made here")
			return None
		accounts.append((full, rate))
	return accounts


def pos_profile(run):
	if not exists("POS Profile", POS_PROFILE):
		run.line(f"till profile {POS_PROFILE}", SKIPPED, "not on this site")
		return None
	return POS_PROFILE


# ---------------------------------------------------------------- A. Registration and GRA (tax)


@step("A1", "Q4, Q5", "No withholding-VAT category and no exemption certificate (reading only)")
def a1_withholding_defaults(run):
	import frappe

	certs = frappe.db.count("Lower Deduction Certificate")
	run.line(
		f"exemption certificates on file (Q5 default: none): {certs}",
		RIGHT if not certs else NOTE,
		"" if not certs else "left as they are, for a person",
	)
	seven = frappe.get_all("Tax Withholding Rate", filters={"tax_withholding_rate": 7}, pluck="parent")
	run.line(
		f"withholding categories at 7% (withholding VAT; Q4 default: CETECH not named an agent): {len(set(seven))}",
		RIGHT if not seven else NOTE,
		"" if not seven else "left as they are, for a person",
	)


@step("A2", "item 12", 'Item tax template "Ghana Tax": VAT 15%, NHIL 2.5%, GETFund 2.5%')
def a2_item_tax_standard(run):
	import frappe

	accounts = output_tax_accounts(run)
	name = frappe.db.get_value("Item Tax Template", {"title": "Ghana Tax", "company": COMPANY})
	if not accounts:
		return
	if not name:
		run.line('item tax template "Ghana Tax"', SKIPPED, "not on this site")
		return
	doc = frappe.get_doc("Item Tax Template", name)
	if ensure_tax_rows(run, doc, "taxes", accounts, f"item tax template {name}", "tax_type", "tax_rate"):
		if run.writes():
			doc.save()


@step("A3", "item 12", "Item tax templates for zero-rated and exempt goods (made, used by no item)")
def a3_item_tax_zero_exempt(run):
	import frappe

	accounts = output_tax_accounts(run)
	if not accounts:
		return
	for title, extra in (
		("Ghana Zero-rated", {"not_applicable": 0}),
		("Ghana Exempt", {"not_applicable": 1}),
	):
		wanted = [(a, 0.0) for a, _ in accounts]
		name = frappe.db.get_value("Item Tax Template", {"title": title, "company": COMPANY})
		if name:
			doc = frappe.get_doc("Item Tax Template", name)
			if ensure_tax_rows(
				run, doc, "taxes", wanted, f"item tax template {name}", "tax_type", "tax_rate", extra
			):
				if run.writes():
					doc.save()
			continue
		run.change(
			f"item tax template {run.full(title)}: missing -> made with the three taxes at 0%"
			+ (", marked not applicable" if extra["not_applicable"] else "")
		)
		if run.writes():
			frappe.get_doc(
				{
					"doctype": "Item Tax Template",
					"title": title,
					"company": COMPANY,
					"taxes": [{"tax_type": a, "tax_rate": 0.0, **extra} for a, _ in accounts],
				}
			).insert()


@step("A4", "item 13, Q20", "Tax categories: Standard, Export, Exempt or relief")
def a4_tax_categories(run):
	import frappe

	for title in ("Standard", "Export", "Exempt or relief"):
		if exists("Tax Category", title):
			run.line(f"tax category {title}", RIGHT)
			continue
		run.change(f"tax category {title}: missing -> made")
		if run.writes():
			frappe.get_doc({"doctype": "Tax Category", "title": title}).insert()


@step("A5", "item 13, Q20", "Sales tax templates for exports (0%) and exempt or relief sales (no tax)")
def a5_sales_templates_zero_exempt(run):
	import frappe

	accounts = output_tax_accounts(run)
	if not accounts:
		return
	for title, category, rows in (
		(ZERO_RATED, "Export", [(a, 0.0) for a, _ in accounts]),
		(EXEMPT, "Exempt or relief", []),
	):
		name = run.full(title)
		if exists("Sales Taxes and Charges Template", name):
			doc = frappe.get_doc("Sales Taxes and Charges Template", name)
			changed = (
				ensure_tax_rows(
					run,
					doc,
					"taxes",
					rows,
					f"sales tax template {name}",
					"account_head",
					"rate",
					{"charge_type": "On Net Total"},
				)
				if rows
				else False
			)
			if not rows:
				run.line(
					f"sales tax template {name}: {len(doc.taxes)} tax rows (wanted none)",
					RIGHT if not doc.taxes else NOTE,
				)
			if not same(doc.tax_category, category):
				run.change(f"sales tax template {name}, tax category: {show(doc.tax_category)} -> {category}")
				doc.tax_category = category
				changed = True
			if changed and run.writes():
				doc.save()
			continue
		run.change(
			f"sales tax template {name}: missing -> made, tax category {category}, "
			+ (f"{len(rows)} tax rows at 0%" if rows else "no tax rows")
			+ ", not the default"
		)
		if run.writes():
			frappe.get_doc(
				{
					"doctype": "Sales Taxes and Charges Template",
					"title": title,
					"company": COMPANY,
					"tax_category": category if exists("Tax Category", category) else None,
					"is_default": 0,
					"taxes": [
						{
							"charge_type": "On Net Total",
							"account_head": a,
							"rate": r,
							"description": a.rsplit(" - ", 1)[0],
						}
						for a, r in rows
					],
				}
			).insert()


@step("A6", "item 13, Q20", "Tax rules: a customer marked Export or Exempt gets the matching template")
def a6_tax_rules(run):
	import frappe

	for category, title in (("Export", ZERO_RATED), ("Exempt or relief", EXEMPT)):
		template = run.full(title)
		found = frappe.db.get_value(
			"Tax Rule",
			{"tax_type": "Sales", "tax_category": category, "company": COMPANY},
			["name", "sales_tax_template"],
			as_dict=True,
		)
		if found:
			run.line(
				f"tax rule for {category}: template {show(found.sales_tax_template)}",
				RIGHT if found.sales_tax_template == template else NOTE,
				"" if found.sales_tax_template == template else "points elsewhere; left as it is",
			)
			continue
		run.change(f"tax rule for {category}: missing -> made, template {template}")
		if run.writes():
			frappe.get_doc(
				{
					"doctype": "Tax Rule",
					"tax_type": "Sales",
					"tax_category": category,
					"sales_tax_template": template,
					"company": COMPANY,
					"priority": 1,
					"use_for_shopping_cart": 0,
				}
			).insert()


@step("A7", "item 14", "Income-tax withholding when CETECH pays: four payable accounts, eight categories")
def a7_withholding_categories(run):
	import frappe

	accounts = {}
	for payable in sorted({c[3] for c in WHT_CATEGORIES}):
		accounts[payable] = ensure_account(run, payable, [("group", "Duties and Taxes")], "Tax")
	for name, rate, threshold, payable in WHT_CATEGORIES:
		account = accounts.get(payable)
		if not account:
			run.line(f"withholding category {name}", SKIPPED, f"no account {payable}")
			continue
		if exists("Tax Withholding Category", name):
			doc = frappe.get_doc("Tax Withholding Category", name)
			rates = [
				(r.tax_withholding_rate, r.cumulative_threshold, str(r.from_date), str(r.to_date))
				for r in doc.rates
			]
			accts = [(a.company, a.account) for a in doc.accounts]
			ok = (rate, threshold, WHT_FROM, WHT_TO) in [
				(float(a), float(b or 0), c, d) for a, b, c, d in rates
			]
			ok = ok and (COMPANY, account) in accts and not doc.tax_on_excess_amount
			run.line(
				f"withholding category {name}",
				RIGHT if ok else NOTE,
				"" if ok else "differs from the plan; left as it is",
			)
			continue
		run.change(
			f"withholding category {name}: missing -> made, {show(rate)}% on the net total"
			+ (
				f", once a supplier passes GHS {threshold:,.0f} in a year (tax on the whole sum)"
				if threshold
				else ", no threshold"
			)
			+ f", posts to {account}, assigned to no supplier"
		)
		if run.writes():
			frappe.get_doc(
				{
					"doctype": "Tax Withholding Category",
					"name": name,  # named by hand (Prompt) in ERPNext 16
					"category_name": name,
					"tax_deduction_basis": "Net Total",
					"tax_on_excess_amount": 0,
					"rates": [
						{
							"tax_withholding_rate": rate,
							"single_threshold": 0,
							"cumulative_threshold": threshold,
							"from_date": WHT_FROM,
							"to_date": WHT_TO,
						}
					],
					"accounts": [{"company": COMPANY, "account": account}],
				}
			).insert()


# ---------------------------------------------------------------- B. Selling and prices


@step("B1", "Q12, item 15", "Desk sales get the tax-added template by default")
def b1_exclusive_default(run):
	name = run.full(EXCLUSIVE)
	if not exists("Sales Taxes and Charges Template", name):
		run.line(f"sales tax template {name}", SKIPPED, "not on this site")
		return
	set_fields(run, "Sales Taxes and Charges Template", name, {"is_default": 1}, f"sales tax template {name}")


@step(
	"B2",
	"Q11, item 19",
	"The till charges tax inside its shelf prices",
	held="waits for Frank's answer to question 11",
)
def b2_till_inclusive(run):
	name = run.full(INCLUSIVE)
	if not pos_profile(run):
		return
	if not exists("Sales Taxes and Charges Template", name):
		run.line(f"sales tax template {name}", SKIPPED, "not on this site")
		return
	set_fields(run, "POS Profile", POS_PROFILE, {"taxes_and_charges": name}, f"till profile {POS_PROFILE}")


@step("B3", "Q13, plan 7.1", f'The general wholesale selling price list "{GENERAL_LIST}" (no prices in it)')
def b3_wholesale_list(run):
	import frappe

	currency = frappe.get_cached_value("Company", COMPANY, "default_currency")
	if exists("Price List", GENERAL_LIST):
		set_fields(
			run,
			"Price List",
			GENERAL_LIST,
			{"selling": 1, "enabled": 1, "currency": currency},
			f"price list {GENERAL_LIST}",
		)
	else:
		run.change(f"price list {GENERAL_LIST}: missing -> made, for selling, in {currency}, with no prices")
		if run.writes():
			frappe.get_doc(
				{
					"doctype": "Price List",
					"price_list_name": GENERAL_LIST,
					"selling": 1,
					"buying": 0,
					"currency": currency,
					"enabled": 1,
				}
			).insert()
	# The list made under its earlier name is never renamed or removed here: it may hold prices.
	earlier = frappe.db.get_value("Price List", EARLIER_LIST, ["name", "enabled"], as_dict=True)
	if earlier:
		prices = frappe.db.count("Item Price", {"price_list": earlier.name})
		run.line(
			f"price list {show(earlier.name)}, the earlier name of the general wholesale list "
			f"({'on' if earlier.enabled else 'off'}, {prices} price{'' if prices == 1 else 's'} in it)",
			HELD,
			f"left as it is: not renamed, not removed. Ask Frank whether its prices move to {GENERAL_LIST} "
			"and whether it is then switched off",
		)


@step("B4", "item 25", 'Customer "Walk in" is an Individual and the till\'s default customer')
def b4_walk_in(run):
	if not exists("Customer", WALK_IN):
		run.line(f"customer {WALK_IN}", SKIPPED, "not on this site")
		return
	set_fields(run, "Customer", WALK_IN, {"customer_group": "Individual"}, f"customer {WALK_IN}")
	if pos_profile(run):
		set_fields(run, "POS Profile", POS_PROFILE, {"customer": WALK_IN}, f"till profile {POS_PROFILE}")


@step("B5", "item 26", "New customers are filed as Individual, in Ghana")
def b5_selling_defaults(run):
	set_fields(
		run,
		"Selling Settings",
		None,
		{"customer_group": "Individual", "territory": "Ghana"},
		"Selling Settings",
	)


@step("B6", "item 27", "A sale or purchase never writes a price into a price list by itself")
def b6_no_auto_price(run):
	set_fields(run, "Stock Settings", None, {"auto_insert_price_list_rate_if_missing": 0}, "Stock Settings")


@step("B7", "item 35", "Credit notes (returns) are numbered in their own series, ACC-SRET-year-")
def b7_credit_note_series(run):
	import frappe

	prefix = "ACC-SRET-.YYYY.-"
	found = frappe.get_all(
		"Document Naming Rule",
		filters={"document_type": "Sales Invoice", "prefix": prefix},
		fields=["name", "disabled"],
	)
	if found:
		run.line(
			f"naming rule for Sales Invoice returns, prefix {prefix}",
			RIGHT if not found[0].disabled else NOTE,
			"" if not found[0].disabled else "it exists but is disabled; left as it is",
		)
		return
	run.change(
		f"naming rule for Sales Invoice returns: missing -> made, prefix {prefix}, 5 digits; other invoices keep ACC-SINV-"
	)
	if run.writes():
		frappe.get_doc(
			{
				"doctype": "Document Naming Rule",
				"document_type": "Sales Invoice",
				"prefix": prefix,
				"prefix_digits": 5,
				"priority": 1,
				"conditions": [{"field": "is_return", "condition": "=", "value": "1"}],
			}
		).insert()


@step("B8", "Q17 (cashier part)", "Cashiers cannot change a price or give a discount at the till")
def b8_till_no_discount(run):
	if pos_profile(run):
		set_fields(
			run,
			"POS Profile",
			POS_PROFILE,
			{"allow_rate_change": 0, "allow_discount_change": 0},
			f"till profile {POS_PROFILE}",
		)


@step(
	"B9",
	"Q18, item 16, answer 43",
	f"Income accounts: {DELIVERY_INCOME} (Account Type {CHARGEABLE}), Sales Zero-rated, Sales Exempt",
)
def b9_income_accounts(run):
	parents = [("field", "default_income_account"), ("group", "Direct Income")]
	ensure_account(run, DELIVERY_INCOME, parents, CHARGEABLE, set_type=True)
	for name in ("Sales Zero-rated", "Sales Exempt"):
		ensure_account(run, name, parents)


# ---------------------------------------------------------------- C. Payments


@step("C1", "Q21, Q23, Q24, Q25, Q27, item 16", "Holding, cash, charges and tax-credit accounts")
def c1_payment_accounts(run):
	cash = [("field", "default_cash_account"), ("group", "Cash In Hand")]
	bank = [("group", "Bank Accounts")]
	indirect = [("field", "write_off_account"), ("group", "Indirect Expenses")]
	tax_assets = [("group", "Tax Assets")]
	duties = [("group", "Duties and Taxes")]
	for name, parents, kind in (
		("Card Settlement Clearing", bank, "Bank"),
		("Paystack Clearing", bank, "Bank"),
		("Till Cash", cash, "Cash"),
		("Cash in Transit", cash, "Cash"),
		("Petty Cash", cash, "Cash"),
		("Gateway Charges", indirect, ""),
		("Cash Over/Short", indirect, ""),
		("Withholding Tax Credits", tax_assets, ""),
		("Withholding VAT Credit", tax_assets, ""),
		("CIT Payable", duties, ""),
		("GSL Payable", duties, ""),
	):
		ensure_account(run, name, parents, kind)


@step("C2", "Q21, item 17", "Card payments go to the Card Settlement Clearing account")
def c2_card_account(run):
	import frappe

	if not exists("Mode of Payment", CARD_MODE):
		run.line(f"way to pay {CARD_MODE}", SKIPPED, "not on this site")
		return
	clearing = run.full("Card Settlement Clearing")
	if not exists("Account", clearing) and clearing not in run.accounts_to_come:
		run.line(f"way to pay {CARD_MODE}", SKIPPED, f"the account {clearing} is not made yet (step C1)")
		return
	doc = frappe.get_doc("Mode of Payment", CARD_MODE)
	row = next((r for r in doc.accounts if r.company == COMPANY), None)
	if row and row.default_account == clearing:
		run.line(f"way to pay {CARD_MODE}, account: {clearing}", RIGHT)
		run.mode_accounts_to_come.add(CARD_MODE)
		return
	if row and row.default_account:
		run.line(
			f"way to pay {CARD_MODE}, account: {show(row.default_account)}",
			NOTE,
			"points elsewhere; left as it is",
		)
		return
	run.change(f"way to pay {CARD_MODE}, account: (empty) -> {clearing}")
	run.mode_accounts_to_come.add(CARD_MODE)
	if run.writes():
		if row:
			row.default_account = clearing
		else:
			doc.append("accounts", {"company": COMPANY, "default_account": clearing})
		doc.save()


def mode_in_use(mode):
	import frappe

	return (
		frappe.db.count("Sales Invoice Payment", {"mode_of_payment": mode})
		+ frappe.db.count("Payment Entry", {"mode_of_payment": mode})
		+ frappe.db.count("POS Payment Method", {"mode_of_payment": mode})
	)


@step("C3", "item 17", "Ways to pay that have no account and were never used are switched off")
def c3_unused_modes(run):
	import frappe

	for mode in frappe.get_all("Mode of Payment", filters={"enabled": 1}, pluck="name", order_by="name"):
		if mode in TILL_MODES:
			continue
		has_account = frappe.db.exists(
			"Mode of Payment Account", {"parent": mode, "company": COMPANY, "default_account": ["is", "set"]}
		)
		used = mode_in_use(mode)
		if has_account or used:
			run.line(
				f"way to pay {mode}: kept",
				RIGHT,
				"it has an account" if has_account else f"used {used} times",
			)
			continue
		run.change(f"way to pay {mode}: on -> off", "no account, never used")
		if run.writes():
			doc = frappe.get_doc("Mode of Payment", mode)
			doc.enabled = 0
			doc.save()


@step(
	"C4",
	"item 20, B10, Q28 (part)",
	"The till takes Cash, Mobile Money and Card; refunds go back the same way",
)
def c4_till_payments(run):
	import frappe

	if not pos_profile(run):
		return
	doc = frappe.get_doc("POS Profile", POS_PROFILE)
	rows = {r.mode_of_payment: r for r in doc.payments}
	changed = False
	for mode in TILL_MODES:
		if not exists("Mode of Payment", mode):
			run.line(
				f"till profile {POS_PROFILE}, way to pay {mode}",
				SKIPPED,
				"this way to pay is not on the site",
			)
			continue
		has_account = (
			frappe.db.exists(
				"Mode of Payment Account",
				{"parent": mode, "company": COMPANY, "default_account": ["is", "set"]},
			)
			or mode in run.mode_accounts_to_come
		)
		row = rows.get(mode)
		if row is None:
			if not has_account:
				run.line(
					f"till profile {POS_PROFILE}, way to pay {mode}",
					SKIPPED,
					"it has no account for the company",
				)
				continue
			run.change(f"till profile {POS_PROFILE}, way to pay {mode}: missing -> added, refunds allowed")
			doc.append("payments", {"mode_of_payment": mode, "default": 0, "allow_in_returns": 1})
			changed = True
		elif not row.allow_in_returns:
			run.change(f"till profile {POS_PROFILE}, way to pay {mode}, refunds allowed: no -> yes")
			row.allow_in_returns = 1
			changed = True
		else:
			run.line(f"till profile {POS_PROFILE}, way to pay {mode}, refunds allowed", RIGHT)
	default = [r.mode_of_payment for r in doc.payments if r.default]
	run.line(
		f"till profile {POS_PROFILE}, default way to pay: {', '.join(default) or '(none)'}",
		RIGHT if default else NOTE,
	)
	if changed and run.writes():
		doc.save()


# ---------------------------------------------------------------- E. Stock and buying


@step("E1", "Q47", "Import cost accounts: duty, freight, clearing, inland transport")
def e1_import_costs(run):
	for name in ("Import Duty", "Freight Inwards", "Clearing Charges", "Inland Transport"):
		ensure_account(
			run,
			name,
			[("field", "default_expense_account"), ("group", "Stock Expenses")],
			"Expenses Included In Valuation",
		)


@step("E2", "Q50, item 21", "Small change at the till: up to GHS 0.50, to Write Off, on Shared Operations")
def e2_till_write_off(run):
	import frappe

	if not pos_profile(run):
		return
	account = frappe.get_cached_value("Company", COMPANY, "write_off_account") or run.full("Write Off")
	centre = run.full(SHARED_COST_CENTRE)
	if not exists("Account", account) or not exists("Cost Center", centre):
		run.line(
			f"till profile {POS_PROFILE}, write-off",
			SKIPPED,
			f"{show(account)} or {centre} is not on this site",
		)
		return
	set_fields(
		run,
		"POS Profile",
		POS_PROFILE,
		{"write_off_account": account, "write_off_cost_center": centre, "write_off_limit": 0.5},
		f"till profile {POS_PROFILE}",
	)


@step(
	"E3",
	"Q55, item 30",
	"A supplier bill needs a purchase order and a receipt first",
	held="waits for Frank's answer to question 55",
)
def e3_po_pr_required(run):
	set_fields(run, "Buying Settings", None, {"po_required": "Yes", "pr_required": "Yes"}, "Buying Settings")


@step("E4", "Q49", "Purchase orders above GHS 5,000 are submitted only by the approver")
def e4_purchase_approval(run):
	import frappe

	found = frappe.get_all(
		"Authorization Rule",
		filters={
			"transaction": "Purchase Order",
			"based_on": "Grand Total",
			"company": COMPANY,
			"docstatus": ["<", 2],
		},
		fields=["name", "value", "approving_user", "approving_role"],
	)
	if found:
		r = found[0]
		ok = same(r.value, 5000) and (not run.approver or r.approving_user == run.approver)
		run.line(
			f"approval rule for purchase orders: above GHS {show(r.value)}",
			RIGHT if ok else NOTE,
			"" if ok else "differs; left as it is",
		)
		return
	if not run.approver:
		run.line(
			"approval rule for purchase orders above GHS 5,000",
			SKIPPED,
			"give --purchase-approver <login> (Frank's)",
		)
		return
	if not exists("User", run.approver):
		run.line(
			"approval rule for purchase orders above GHS 5,000", SKIPPED, "that login is not on this site"
		)
		return
	run.change("approval rule for purchase orders: missing -> above GHS 5,000 only the approver may submit")
	if run.writes():
		frappe.get_doc(
			{
				"doctype": "Authorization Rule",
				"transaction": "Purchase Order",
				"based_on": "Grand Total",
				"company": COMPANY,
				"value": 5000,
				"approving_user": run.approver,
			}
		).insert()


# ---------------------------------------------------------------- F. People and access


@step("F1", "Q53", "Full administrators: counted only (reading only)")
def f1_admins(run):
	import frappe

	count = frappe.db.sql(
		"""select count(distinct u.name) from `tabUser` u
		join `tabHas Role` r on r.parent = u.name and r.parenttype = 'User'
		where r.role = 'System Manager' and u.enabled = 1 and u.name not in ('Administrator', 'Guest')"""
	)[0][0]
	run.line(
		f"logins with full administrator rights (System Manager), besides Administrator: {count}",
		NOTE,
		"the default keeps two, Frank and one service account; nothing is removed until those two logins are named",
	)


@step(
	"F2",
	"item 6",
	"Two-step sign-in for administrators, Accounts Managers and Sales Managers",
	held="needs outgoing email first (item 34, Q56): the set-up link for the app is sent by email",
)
def f2_two_factor(run):
	import frappe

	set_fields(
		run,
		"System Settings",
		None,
		{"enable_two_factor_auth": 1, "two_factor_method": "OTP App", "otp_issuer_name": "CETECH ERPNext"},
		"System Settings",
	)
	for role in TWO_FACTOR_ROLES:
		if exists("Role", role):
			set_fields(run, "Role", role, {"two_factor_auth": 1}, f"role {role}")
		else:
			run.line(f"role {role}", SKIPPED, "not on this site")
	if frappe.db.get_single_value("System Settings", "bypass_2fa_for_retricted_ip_users"):
		run.line("System Settings: two-step sign-in is skipped for logins tied to an address", NOTE)


# ---------------------------------------------------------------- G. Books and periods


@step("G1", "item 2", "Early-payment discounts are booked to a Sales Discounts account, not to Cash")
def g1_discount_account(run):
	account = ensure_account(
		run, "Sales Discounts", [("field", "default_income_account"), ("group", "Direct Income")]
	)
	if account:
		set_fields(run, "Company", COMPANY, {"default_discount_account": account}, f"company {COMPANY}")


@step("G2", "Q66, item 3", "Foreign currencies USD and CNY, and an account for unrealised exchange gains")
def g2_currency(run):
	for currency in ("USD", "CNY"):
		if exists("Currency", currency):
			set_fields(run, "Currency", currency, {"enabled": 1}, f"currency {currency}")
		else:
			run.line(f"currency {currency}", SKIPPED, "not on this site")
	account = ensure_account(
		run,
		"Unrealised Exchange Gain/Loss",
		[("field", "exchange_gain_loss_account"), ("group", "Indirect Expenses")],
	)
	if account:
		set_fields(
			run, "Company", COMPANY, {"unrealized_exchange_gain_loss_account": account}, f"company {COMPANY}"
		)


@step("G3", "item 8", "The same supplier bill number cannot be entered twice")
def g3_supplier_bill_unique(run):
	set_fields(run, "Accounts Settings", None, {"check_supplier_invoice_uniqueness": 1}, "Accounts Settings")


@step(
	"G4",
	"item 9",
	"Immutable ledger: a cancelled entry is reversed on the day of cancelling",
	held="on at go-live, after the opening entries",
)
def g4_immutable_ledger(run):
	set_fields(run, "Accounts Settings", None, {"enable_immutable_ledger": 1}, "Accounts Settings")


# ---------------------------------------------------------------- H. Technical


@step("H1", "item 4", "Time zone: Africa/Accra (same clock as UTC, so no time moves)")
def h1_time_zone(run):
	set_fields(run, "System Settings", None, {"time_zone": "Africa/Accra"}, "System Settings")


# ---------------------------------------------------------------- running


def selected(args):
	groups = set(args.get("--group", "").upper().split(",")) - {""}
	only = set(args.get("--only", "").upper().split(",")) - {""}
	out = []
	for st in STEPS:
		if only and st.code not in only:
			continue
		if groups and st.code[0] not in groups:
			continue
		out.append(st)
	return out


def parse(argv):
	flags, args, rest = set(), {}, []
	it = iter(argv)
	for a in it:
		if a in ("--apply", "--include-held", "--list"):
			flags.add(a)
		elif a in ("--group", "--only", "--purchase-approver"):
			args[a] = next(it, "")
		elif a.startswith("--"):
			raise SystemExit(f"unknown option {a}\n{__doc__}")
		else:
			rest.append(a)
	return flags, args, rest


def main():
	flags, args, rest = parse(sys.argv[1:])
	if "--list" in flags:
		for st in STEPS:
			say(f"{st.code}  {st.ref:<34} {st.title}" + (f"  [held: {st.held}]" if st.held else ""))
		return
	if len(rest) != 1:
		raise SystemExit(__doc__)
	import frappe

	site = rest[0]
	steps = selected(args)
	if not steps:
		raise SystemExit("no step matches --group / --only")
	frappe.init(site=site, sites_path=".")
	frappe.connect()
	frappe.set_user("Administrator")
	run = Run("--apply" in flags, "--include-held" in flags, args.get("--purchase-approver"))
	try:
		if not frappe.db.exists("Company", COMPANY):
			raise SystemExit(f"FAILED: no company {COMPANY} on {site}; nothing done")
		run.abbr = frappe.get_cached_value("Company", COMPANY, "abbr")
		versions = {a: frappe.get_attr(f"{a}.__version__") for a in ("frappe", "erpnext")}
		mode = "APPLY" if run.apply else "DRY RUN (reading only)"
		if run.apply and not run.include_held:
			mode += ", held steps not applied"
		say(
			f"site {site}, company {COMPANY} ({run.abbr}), Frappe {versions['frappe']}, ERPNext {versions['erpnext']}: {mode}"
		)
		for st in steps:
			run.step = st
			try:
				st.fn(run)
			except Exception as e:
				frappe.db.rollback()
				say(f"FAILED at [{st.code} | {st.ref}] {st.title}: {type(e).__name__}: {show(str(e))[:300]}")
				say("Nothing from this run was kept.")
				raise SystemExit(1) from None
		c = run.counts
		done = c[CHANGED] if run.apply else c[WOULD]
		say(
			("Applied: " if run.apply else "Dry run: ")
			+ f"{done} {'changes made' if run.apply else 'changes would be made'}, {c[RIGHT]} already right, "
			+ f"{c[HELD]} held, {c[SKIPPED]} skipped, {c[NOTE]} notes."
		)
		if run.apply:
			frappe.db.commit()
			say("Written." if done else "Nothing needed writing.")
		else:
			frappe.db.rollback()
			say("Nothing was written.")
	finally:
		frappe.destroy()


if __name__ == "__main__":
	main()
