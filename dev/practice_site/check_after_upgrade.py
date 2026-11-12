"""Checks after `bench migrate` to cetech_pim 0.9.0 on a site that had no PIM data.

    ../env/bin/python check_after_upgrade.py <site> [loaded]

Run from the bench `sites` folder. Reads only. With `loaded`, it also checks what the
setup files should have put there. Prints one line per check; exits 1 if any fails.
"""

import sys

import frappe

SITE = sys.argv[1]
LOADED = len(sys.argv) > 2 and sys.argv[2] == "loaded"
frappe.init(site=SITE)
frappe.connect()
frappe.set_user("Administrator")

import cetech_pim

failed = []


def check(label, ok, detail=""):
	print(("ok   " if ok else "FAIL ") + label + (f"  [{detail}]" if detail != "" else ""))
	if not ok:
		failed.append(label)


def one(sql, values=None):
	rows = frappe.db.sql(sql, values or ())
	return rows[0][0] if rows else None


check("code is 0.9.0", cetech_pim.__version__ == "0.9.0", cetech_pim.__version__)
check(
	"the site records 0.9.0",
	one("select app_version from `tabInstalled Application` where app_name = 'cetech_pim'") == "0.9.0",
)
patches = one("select count(*) from `tabPatch Log` where patch like 'cetech_pim.%%'")
check("all thirteen PIM patches are recorded", patches == 13, patches)
check(
	"the review rule is on",
	one("select value from tabSingles where doctype='PIM Settings' and field='different_person_approval'")
	== "1",
)
check("the code counter exists", one("select count(*) from tabSeries where name='CETECH-PIM-SKU-CODE'") == 1)
cards = frappe.get_all(
	"Workspace Number Card", filters={"parent": "Product Information Management"}, pluck="number_card_name"
)
check("the home page has eight counts", len(cards) == 8, len(cards))
flows = frappe.get_all(
	"Workflow", filters={"name": ["like", "PIM %"]}, fields=["name", "is_active", "override_status"]
)
check(
	"both review workflows are active and use the app's status",
	len(flows) == 2 and all(f.is_active and f.override_status for f in flows),
)
conditions = one(
	"select count(*) from `tabWorkflow Transition` where parent like 'PIM %%' and action in ('Mark Reviewed','Approve') and ifnull(`condition`,'') != ''"
)
check("review and approval carry the different-person condition", conditions == 8, conditions)
perms = frappe.get_all(
	"Custom DocPerm",
	filters={"parent": "Item", "role": ["like", "PIM %"]},
	fields=["role", "read", "select", "report", "print"],
)
check(
	"PIM roles can pick an Item and not read one",
	bool(perms)
	and all(
		int(p.select) == 1 and int(p.read) == 0 and int(p.report) == 0 and int(p.print) == 0 for p in perms
	),
	len(perms),
)
for doctype in ("PIM Attribute", "PIM Product Family", "PIM Category"):
	check(f"{doctype} accepts Data Import", int(frappe.get_meta(doctype).allow_import or 0) == 1)
check(
	"PIM Product Model does not accept Data Import",
	int(frappe.get_meta("PIM Product Model").allow_import or 0) == 0,
)
check("no PIM product exists", frappe.db.count("PIM Product Model") == 0)

# ERPNext's own figures must be exactly what the backup held.
check(
	"stock ledger entries unchanged",
	frappe.db.count("Stock Ledger Entry") == 16,
	frappe.db.count("Stock Ledger Entry"),
)
check("sales invoices unchanged", frappe.db.count("Sales Invoice") == 5, frappe.db.count("Sales Invoice"))
check("item prices unchanged", frappe.db.count("Item Price") == 20, frappe.db.count("Item Price"))
others = dict(
	frappe.db.sql(
		"select app_name, app_version from `tabInstalled Application` where app_name != 'cetech_pim'"
	)
)
expected = {
	"frappe": "16.52.0", "erpnext": "16.51.1", "hrms": "16.51.0", "payments": "0.0.1", "lms": "2.66.0",
	"telephony": "0.0.1", "helpdesk": "1.31.0", "crm": "1.88.0", "insights": "3.15.0", "lending": "16.6.2",
	"raven": "3.1.0",
}  # fmt: skip
check(
	"the other eleven apps are at the versions they were",
	others == expected,
	"" if others == expected else others,
)

if LOADED:
	counts = {
		"Item": 70, "Brand": 12, "Item Group": 20, "UOM": 244, "PIM Attribute Group": 3, "PIM Attribute": 15,
		"PIM Attribute Option": 13, "PIM Product Family": 12, "PIM Family Attribute": 29, "PIM Category": 18,
	}  # fmt: skip
	for doctype, wanted in counts.items():
		have = frappe.db.count(doctype)
		check(f"{doctype}: {wanted} after loading", have == wanted, have)
	check(
		"the ten demo Items are still there", frappe.db.count("Item", {"item_group": "Demo Item Group"}) == 10
	)
	check("no price was added", frappe.db.count("Item Price") == 20)
	check("no stock was added", frappe.db.count("Stock Ledger Entry") == 16)
	check(
		"loaded Items carry no cost",
		one(
			"select count(*) from tabItem where item_group != 'Demo Item Group' and (valuation_rate != 0 or standard_rate != 0)"
		)
		== 0,
	)
else:
	check("the ten demo Items are there", frappe.db.count("Item") == 10, frappe.db.count("Item"))

frappe.destroy()
print("FAILED: " + "; ".join(failed) if failed else "ALL CHECKS PASSED")
sys.exit(1 if failed else 0)
