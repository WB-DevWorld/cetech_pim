"""Laptop only: make a fresh ERPNext site look like production in the parts setup_settings.py touches.

Run from the bench's `sites` folder, after the set-up wizard (company CETECH Ghana, abbreviation CETECH,
GHS, Ghana):

	../env/bin/python /path/to/laptop_fixture.py <site>.localhost

What production held when its copy was read on 4 Dec 2026, rebuilt here with made-up names where
production's carry numbers: the three output tax accounts and the two sales tax templates (neither the
default), the item tax template with VAT only, the shop cost centres, a bank and a Mobile Money account
(no numbers), the ways to pay Mobile Money and Bank Transfer, the customer "Walk in" with no group, the
till profile "Nmai Dzorn Branch" (Cash only, write-off to Cost of Goods Sold on Hardware Shop, limit 1),
discounts booked to Cash, and price writing on.

It refuses any site whose name does not end in ".localhost", and any site that holds a sales invoice
or a ledger entry. Running it twice changes nothing the second time.
"""

import sys

import frappe

COMPANY = "CETECH Ghana"


def say(*parts):
	print(" ".join(str(p) for p in parts), flush=True)


def account(name, parent, account_type="", tax_rate=0):
	full = f"{name} - CETECH"
	if not frappe.db.exists("Account", full):
		frappe.get_doc(
			{
				"doctype": "Account",
				"account_name": name,
				"parent_account": f"{parent} - CETECH",
				"company": COMPANY,
				"account_type": account_type,
				"tax_rate": tax_rate,
			}
		).insert()
		say("account made:", full)
	return full


def cost_centre(name, parent, is_group=0):
	full = f"{name} - CETECH"
	if not frappe.db.exists("Cost Center", full):
		frappe.get_doc(
			{
				"doctype": "Cost Center",
				"cost_center_name": name,
				"parent_cost_center": parent,
				"company": COMPANY,
				"is_group": is_group,
			}
		).insert()
		say("cost centre made:", full)
	return full


def mode(name, kind, acct):
	if not frappe.db.exists("Mode of Payment", name):
		frappe.get_doc(
			{
				"doctype": "Mode of Payment",
				"mode_of_payment": name,
				"type": kind,
				"enabled": 1,
				"accounts": [{"company": COMPANY, "default_account": acct}],
			}
		).insert()
		say("way to pay made:", name)


def main():
	site = sys.argv[1]
	if not site.endswith(".localhost"):
		raise SystemExit("FAILED: laptop sites only (name ending in .localhost)")
	frappe.init(site=site, sites_path=".")
	frappe.connect()
	frappe.set_user("Administrator")
	try:
		if not frappe.db.exists("Company", COMPANY):
			raise SystemExit(f"FAILED: run the set-up wizard first (company {COMPANY})")
		if frappe.db.count("Sales Invoice") or frappe.db.count("GL Entry"):
			raise SystemExit(
				"FAILED: this site holds invoices or ledger entries; a fixture is for a fresh site"
			)

		vat = account("Output VAT Payable", "Duties and Taxes", "Tax", 15)
		nhil = account("Output NHIL Payable", "Duties and Taxes", "Tax", 2.5)
		getfund = account("Output GETFund Payable", "Duties and Taxes", "Tax", 2.5)
		momo = account("MTN Mobile Money", "Bank Accounts", "Bank")
		bank = account("Access Bank", "Bank Accounts", "Bank")

		itt = frappe.get_doc("Item Tax Template", "Ghana Tax - CETECH")
		if [(r.tax_type, r.tax_rate) for r in itt.taxes] != [(vat, 15.0)]:
			itt.set("taxes", [{"tax_type": vat, "tax_rate": 15.0}])
			itt.save()
			say("item tax template Ghana Tax: VAT only, on", vat)
		if frappe.db.exists("Sales Taxes and Charges Template", "Ghana Tax - CETECH"):
			frappe.delete_doc("Sales Taxes and Charges Template", "Ghana Tax - CETECH")
			say("the wizard's sales tax template removed (production has none of that name)")
		for title, inclusive in (
			("Inclusive - Ghana Standard Sales 2026", 1),
			("Exclusive - Ghana Standard Sales 2026", 0),
		):
			if not frappe.db.exists("Sales Taxes and Charges Template", f"{title} - CETECH"):
				frappe.get_doc(
					{
						"doctype": "Sales Taxes and Charges Template",
						"title": title,
						"company": COMPANY,
						"is_default": 0,
						"taxes": [
							{
								"charge_type": "On Net Total",
								"account_head": a,
								"rate": r,
								"included_in_print_rate": inclusive,
								"description": d,
							}
							for a, r, d in ((vat, 15, "VAT"), (nhil, 2.5, "NHIL"), (getfund, 2.5, "GETFund"))
						],
					}
				).insert()
				say("sales tax template made:", title)

		top = frappe.db.get_value(
			"Cost Center", {"company": COMPANY, "is_group": 1, "parent_cost_center": ""}
		)
		top = top or "CETECH Ghana - CETECH"
		shops = cost_centre("All Nmai Dzorn Shops", top, 1)
		for name in ("Hardware Shop", "Paint Shop", "WC Shop", "Machine Shop", "Shared Operations"):
			cost_centre(name, shops)

		company = frappe.get_doc("Company", COMPANY)
		wanted = {
			"default_discount_account": "Cash - CETECH",
			"cost_center": "Shared Operations - CETECH",
			"round_off_cost_center": "Shared Operations - CETECH",
		}
		if any(company.get(k) != v for k, v in wanted.items()):
			company.update(wanted)
			company.save()
			say("company: discounts to Cash, cost centre Shared Operations (as production)")

		mode("Mobile Money", "Phone", momo)
		mode("Bank Transfer", "Bank", bank)

		if not frappe.db.exists("Customer", "Walk in"):
			c = frappe.get_doc(
				{"doctype": "Customer", "customer_name": "Walk in", "customer_type": "Individual"}
			)
			c.flags.ignore_mandatory = True
			c.insert()
			frappe.db.set_value("Customer", "Walk in", {"customer_group": None, "territory": None})
			say("customer made: Walk in (no group, no territory)")

		if not frappe.db.exists("POS Profile", "Nmai Dzorn Branch"):
			frappe.get_doc(
				{
					"doctype": "POS Profile",
					"__newname": "Nmai Dzorn Branch",
					"name": "Nmai Dzorn Branch",
					"company": COMPANY,
					"currency": "GHS",
					"warehouse": "Stores - CETECH",
					"selling_price_list": "Standard Selling",
					"write_off_account": "Cost of Goods Sold - CETECH",
					"write_off_cost_center": "Hardware Shop - CETECH",
					"write_off_limit": 1,
					"payments": [{"mode_of_payment": "Cash", "default": 1, "allow_in_returns": 1}],
				}
			).insert()
			say("till profile made: Nmai Dzorn Branch (Cash only)")

		for single, field, value in (
			("Stock Settings", "auto_insert_price_list_rate_if_missing", 1),
			("Selling Settings", "customer_group", ""),
			("Selling Settings", "territory", ""),
		):
			if (frappe.db.get_single_value(single, field) or "") != value:
				frappe.db.set_single_value(single, field, value)
				say(f"{single}: {field} set as production has it")
		frappe.db.commit()
		say("fixture ready")
	finally:
		frappe.destroy()


if __name__ == "__main__":
	main()
