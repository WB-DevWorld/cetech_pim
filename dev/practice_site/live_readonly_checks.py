"""Read-only checks on the live site as each of the three pilot logins. Creates and changes nothing."""

import frappe

frappe.init(site="pim.cetechbpa.com")
frappe.connect()
failed = []


def check(label, ok, detail=""):
	print(("ok   " if ok else "FAIL ") + label + (f"  [{detail}]" if detail != "" else ""))
	if not ok:
		failed.append(label)


def can(user, doctype, ptype):
	return bool(frappe.has_permission(doctype, ptype, user=user))


E, R, M = (f"pilot.{x}@cetech-pilot.test" for x in ("editor", "reviewer", "manager"))
for user, role in ((E, "PIM Editor"), (R, "PIM Reviewer"), (M, "PIM Manager")):
	held = sorted(r for r in frappe.get_roles(user) if r.startswith("PIM "))
	check(
		f"{role}: the login is enabled and holds only that PIM role",
		held == [role] and bool(frappe.db.get_value("User", user, "enabled")),
		held,
	)

for doctype in (
	"PIM Product Model",
	"PIM SKU",
	"PIM Sellable Offer",
	"PIM Listing",
	"PIM Localized Content",
	"PIM Media Asset",
	"PIM Product Media",
):
	check(f"Editor can create {doctype}", can(E, doctype, "create"))
for doctype in ("PIM Product Family", "PIM Attribute", "PIM Category", "PIM Sales Surface"):
	check(
		f"Editor cannot create {doctype}, Manager can",
		not can(E, doctype, "create") and can(M, doctype, "create"),
	)
check(
	"Reviewer can read products and listings and create neither",
	can(R, "PIM Product Model", "read")
	and can(R, "PIM Listing", "read")
	and not can(R, "PIM Product Model", "create")
	and not can(R, "PIM Listing", "create"),
)
check(
	"only the Manager can change PIM Settings",
	can(M, "PIM Settings", "write")
	and not can(E, "PIM Settings", "write")
	and not can(R, "PIM Settings", "write"),
)
check(
	"Manager can create a store plan profile, the others cannot",
	can(M, "PIM WooCommerce Publication Profile", "create")
	and not can(E, "PIM WooCommerce Publication Profile", "create"),
)
for user, name in ((E, "Editor"), (R, "Reviewer"), (M, "Manager")):
	frappe.set_user(user)
	check(
		f"{name} cannot read an Item, and sees no Item list",
		not frappe.has_permission("Item", "read", doc="SCREW-BRONZE-4X70")
		and frappe.get_list("Item", fields=["name"], limit=3) == [],
	)
	check(
		f"{name} sees the 12 families and 18 categories",
		len(frappe.get_list("PIM Product Family", limit=50)) == 12
		and len(frappe.get_list("PIM Category", limit=50)) == 18,
	)
frappe.set_user(E)
from cetech_pim.services.sku import item_link_query

check(
	"Editor's Item box offers the loaded Items by code",
	any("TIDLI20668" in str(row) for row in item_link_query("Item", "TIDLI", "name", 0, 10, {})),
)
frappe.set_user("Administrator")
check(
	"no PIM product, SKU, offer or listing exists yet",
	sum(frappe.db.count(d) for d in ("PIM Product Model", "PIM SKU", "PIM Sellable Offer", "PIM Listing"))
	== 0,
)
check(
	"the first item entered will be CT-000001",
	frappe.db.sql("select current from tabSeries where name='CETECH-PIM-SKU-CODE'")[0][0] == 0,
)
check(
	"the review rule is on",
	frappe.db.sql(
		"select value from tabSingles where doctype='PIM Settings' and field='different_person_approval'"
	)[0][0]
	== "1",
)
check(
	"nothing waits to be emailed",
	frappe.db.count("Email Queue", {"status": ["in", ["Not Sent", "Sending"]]}) == 0,
)
frappe.destroy()
print("FAILED: " + "; ".join(failed) if failed else "ALL CHECKS PASSED")
