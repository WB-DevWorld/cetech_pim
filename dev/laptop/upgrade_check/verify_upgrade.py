"""After `bench migrate` on the site seeded at 0.8.2: is everything where 0.9.0 says it should be?

Run from the bench `sites` folder with the current code mounted. Prints one line per check
and exits 1 if any fails. Laptop only.
"""

import re
import sys

import frappe

SITE = "upgrade082.localhost"
frappe.init(site=SITE)
frappe.connect()
frappe.set_user("Administrator")

from frappe.model.workflow import apply_workflow, get_transitions

import cetech_pim
from cetech_pim.publication.snapshots import latest_snapshot, snapshot_is_current

failed = []


def check(label, ok, detail=""):
	print(("ok   " if ok else "FAIL ") + label + (f"  [{detail}]" if detail else ""))
	if not ok:
		failed.append(label)


print("app version on disk:", cetech_pim.__version__)

skus = frappe.get_all(
	"PIM SKU", fields=["name", "sku_code", "item_code", "creation"], order_by="creation asc"
)
codes = [row.sku_code for row in skus]
check("every SKU has a code, oldest first", codes == [f"CT-{n:06d}" for n in range(1, len(skus) + 1)], codes)
# From 0.13 a pack takes a code from the same counter, so the highest code may be on an offer.
given = [*codes, *frappe.get_all("PIM Sellable Offer", pluck="store_sku")]
highest = max(int(code[3:]) for code in given if code and re.match(r"^CT-\d{6}$", code))
check(
	"the code counter stands at the highest code given to an item or a pack",
	frappe.db.sql("select current from tabSeries where name = 'CETECH-PIM-SKU-CODE'")[0][0] == highest,
	highest,
)
check(
	"one enabled SKU per Item is stored for the database rule",
	frappe.db.count("PIM SKU", {"active_item_key": ["is", "set"]}) == len(skus),
)

offers = {
	row.name: row
	for row in frappe.get_all(
		"PIM Sellable Offer", fields=["name", "store_sku", "store_sku_locked", "quantity", "sku"]
	)
}
small = frappe.db.get_value("PIM SKU", {"item_code": "UP-PUMP-S"}, "sku_code")
check(
	"the single unit carries the item's code",
	offers["up-pump-s-each"].store_sku == small,
	offers["up-pump-s-each"].store_sku,
)
box_code = offers["up-pump-s-box"].store_sku or ""
check(
	"the box of 50 has a plain code of its own",
	bool(re.match(r"^CT-\d{6}$", box_code)) and box_code != small,
	box_code,
)
check(
	"offers with an approved listing are fixed",
	all(int(row.store_sku_locked) == 1 for row in offers.values()),
)

listings = frappe.get_all(
	"PIM Listing",
	fields=[
		"name",
		"listing_title",
		"variant_label",
		"editorial_state",
		"approval_current",
		"product_approval_current",
	],
	order_by="name",
)
check(
	"listings have titles",
	all(row.listing_title for row in listings),
	[row.listing_title for row in listings],
)
check(
	"listings carry the variant", sorted(row.variant_label for row in listings) == ["Large", "Small", "Small"]
)
check(
	"listings stay approved and current",
	all(
		row.editorial_state == "Approved" and row.approval_current and row.product_approval_current
		for row in listings
	),
)
check(
	"snapshots made at 0.8.2 are out of date and must be prepared again",
	all(not snapshot_is_current(latest_snapshot(row.name)) for row in listings),
)

check(
	"the review rule is stored as on",
	frappe.db.sql(
		"select value from tabSingles where doctype='PIM Settings' and field='different_person_approval'"
	)[0][0]
	== "1",
)
frappe.set_user("up.reviewer@example.com")
valve = frappe.get_doc("PIM Product Model", "up_valve")
check(
	"a record sent for review before the upgrade can be reviewed",
	"Mark Reviewed" in [row["action"] for row in get_transitions(valve)],
)
apply_workflow(valve, "Mark Reviewed")
frappe.set_user("Administrator")
check(
	"and is reviewed", frappe.db.get_value("PIM Product Model", "up_valve", "editorial_state") == "Reviewed"
)

cards = frappe.get_all(
	"Workspace Number Card",
	filters={"parent": "Product Information Management"},
	pluck="number_card_name",
	order_by="idx",
)
check(
	"the home page has the two new counts",
	"Products Waiting for Approval" in cards and "Listings Waiting for Approval" in cards,
	len(cards),
)

item_perms = frappe.get_all(
	"Custom DocPerm",
	filters={"parent": "Item", "role": "PIM Editor"},
	fields=["read", "select", "report", "print"],
)
check(
	"catalogue staff can pick an Item and not read one",
	bool(item_perms) and all(int(p.select) == 1 and int(p.read) == 0 for p in item_perms),
	item_perms,
)

paint = frappe.db.get_value(
	"PIM Product Model", "up_paint", ["base_publication_readiness", "completeness_score"], as_dict=True
)
print("note: up_paint (variant dimension answered on the product at 0.8.2) is now:", dict(paint))

check(
	"no stock or price was written",
	frappe.db.count("Stock Ledger Entry") == 0 and frappe.db.count("Item Price") == 0,
)
frappe.db.commit()
frappe.destroy()
print("FAILED: " + "; ".join(failed) if failed else "ALL CHECKS PASSED")
sys.exit(1 if failed else 0)
