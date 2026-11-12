"""Try the example products on a throwaway copy of the site. Never run this on the real site.

    ../env/bin/python try_examples_on_copy.py <site> items-file <path>   write the example Items file
    ../env/bin/python try_examples_on_copy.py <site>                     load the examples, remove them
                                                                         (if they are loaded already: remove,
                                                                         load, remove)

Run from the bench `sites` folder. `rehearse_migrate_on_copy.sh ... examples` does both, with the
Items loaded through Data Import in between. It refuses a site whose name is the real one.
"""

import sys

import frappe

SITE = sys.argv[1]
if SITE == "pim.cetechbpa.com":
	sys.exit("This is for a throwaway copy, not for the real site.")

if len(sys.argv) > 3 and sys.argv[2] == "items-file":
	from cetech_pim.services.examples import items_csv

	with open(sys.argv[3], "w", newline="") as handle:
		handle.write(items_csv())
	print("example Items file written")
	sys.exit(0)

frappe.init(site=SITE)
frappe.connect()
frappe.set_user("Administrator")

from cetech_pim.services.examples import example_status, load_examples, remove_examples

COUNTED = (
	"Item",
	"PIM Product Model",
	"PIM SKU",
	"PIM Sellable Offer",
	"PIM Product Family",
	"PIM Example Record",
)


def counts():
	return {doctype: frappe.db.count(doctype) for doctype in COUNTED}


def real_counter():
	return frappe.db.sql("select `current` from tabSeries where name = 'CETECH-PIM-SKU-CODE'")[0][0]


status = example_status()
print("missing example Items:", status["missing_items"])
if status["loaded"]:
	# The site this copy was made from has the examples loaded. Take them off the copy first:
	# that also tries the removal on the examples as they really are, with whatever was made from them.
	print("the examples are loaded on the site; on the copy they are:", status["products"], counts())
	removed = remove_examples()
	frappe.db.commit()
	print("removed from the copy:", removed["removed"], "records;", counts())
before, counter = counts(), real_counter()
print("before:", before)
status = load_examples()
frappe.db.commit()
print("loaded:", status["products"], counts())
print(
	"example codes:",
	frappe.get_all(
		"PIM SKU", filters={"item_code": ["like", "EXAMPLE-%"]}, pluck="sku_code", order_by="creation asc"
	),
)
removed = remove_examples()
frappe.db.commit()
after = counts()
print("removed:", removed["removed"], "records;", after)
ok = after == before and real_counter() == counter
print(
	"same as before the load:", after == before, "| real code counter unchanged:", real_counter() == counter
)
frappe.destroy()
print("EXAMPLES: ALL AS EXPECTED" if ok else "EXAMPLES: NOT AS EXPECTED")
sys.exit(0 if ok else 1)
