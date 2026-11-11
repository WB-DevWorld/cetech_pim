"""Put a small catalogue on a site that runs cetech_pim 0.8.2, before it is upgraded.

Run inside a container that has the 0.8.2 code mounted, from the bench `sites` folder.
Laptop only. It makes: one approved product with two items, three offers and three approved,
prepared listings; one product waiting for review; one product in a family that asks for a
variant dimension on the product (the 0.8.2 way).
"""

import frappe

SITE = "upgrade082.localhost"
frappe.init(site=SITE)
frappe.connect()
frappe.set_user("Administrator")

import cetech_pim

print("app version on disk:", cetech_pim.__version__)
assert cetech_pim.__version__ == "0.8.2", "this seed is for the 0.8.2 code"

from frappe.desk.page.setup_wizard.setup_wizard import setup_complete

if not frappe.is_setup_complete():
	setup_complete(
		{
			"language": "English",
			"country": "Ghana",
			"currency": "GHS",
			"timezone": "Africa/Accra",
			"company_name": "CETECH Upgrade",
			"company_abbr": "CTU",
			"chart_of_accounts": "Standard",
			"fy_start_date": "2026-01-01",
			"fy_end_date": "2026-12-31",
			"enable_telemetry": 0,
		}
	)
	frappe.db.commit()

from frappe.model.workflow import apply_workflow

from cetech_pim.publication.snapshots import prepare_publication_snapshot
from cetech_pim.tests.factories import (
	make_attribute,
	make_catalogue_complete,
	make_family,
	make_group,
	make_instance,
	make_item,
	make_listing,
	make_model,
	make_offer,
	make_sku,
	make_surface,
	make_system,
	make_user,
)

if frappe.db.exists("PIM Product Model", "up_pump"):
	print("already seeded")
	frappe.destroy()
	raise SystemExit(0)

editor = make_user("up.editor@example.com", "PIM Editor")
reviewer = make_user("up.reviewer@example.com", "PIM Reviewer")
manager = make_user("up.manager@example.com", "PIM Manager")


def act(doc, action, user):
	frappe.set_user(user.name)
	try:
		apply_workflow(frappe.get_doc(doc.doctype, doc.name), action)
	finally:
		frappe.set_user("Administrator")
	return frappe.get_doc(doc.doctype, doc.name)


def approve(doc):
	for action, user in (
		("Begin Enrichment", editor),
		("Submit for Review", editor),
		("Mark Reviewed", reviewer),
		("Approve", manager),
	):
		doc = act(doc, action, user)
	return doc


group = make_group("up_group", "Upgrade")
note = make_attribute("up_note", "Note", group.name, "Text")
colour = make_attribute("up_colour", "Colour", group.name, "Text")
plain = make_family("up_plain", "Upgrade plain", [{"attribute": note.name, "required": 1}])
with_dimension = make_family(
	"up_dimension",
	"Upgrade with a variant dimension",
	[{"attribute": colour.name, "required": 1, "variant_dimension": 1}],
)

# 1. approved, with two items, three offers, three approved and prepared listings
pump = make_model("up_pump", "Upgrade Pump", plain.name, [{"attribute": note.name, "value_text": "Standard"}])
small = make_sku(
	pump.name, make_item("UP-PUMP-S", item_name="Upgrade Pump Small").name, variant_label="Small"
)
large = make_sku(
	pump.name, make_item("UP-PUMP-L", item_name="Upgrade Pump Large").name, variant_label="Large"
)
offers = [
	make_offer("up-pump-s-each", small.name, "Each", quantity=1),
	make_offer("up-pump-s-box", small.name, "Box of 50", quantity=50),
	make_offer("up-pump-l-each", large.name, "Each", quantity=1),
]
make_catalogue_complete(pump)
system = make_system("up_system", "Upgrade system")
instance = make_instance("up_instance", "Upgrade instance", system.name, environment="Staging")
surface = make_surface("up_surface", "Upgrade surface", instance.name, audiences=["retail"])
listings = [make_listing(offer.name, surface.name, locale="en-GH", audiences=["retail"]) for offer in offers]
approve(pump)
for listing in listings:
	approve(listing)
frappe.set_user(manager.name)
for listing in listings:
	prepare_publication_snapshot(listing.name)
frappe.set_user("Administrator")

# 2. waiting for review
valve = make_model("up_valve", "Upgrade Valve", plain.name, [{"attribute": note.name, "value_text": "Brass"}])
make_sku(valve.name, make_item("UP-VALVE-1", item_name="Upgrade Valve").name)
make_catalogue_complete(valve)
act(act(valve, "Begin Enrichment", editor), "Submit for Review", editor)

# 3. a variant dimension answered on the product, which is how 0.8.2 asked for it
paint = make_model(
	"up_paint", "Upgrade Paint", with_dimension.name, [{"attribute": colour.name, "value_text": "Cream"}]
)
make_sku(paint.name, make_item("UP-PAINT-CREAM", item_name="Upgrade Paint Cream").name, variant_label="Cream")
make_catalogue_complete(paint)

frappe.db.commit()
for row in frappe.get_all(
	"PIM Product Model",
	fields=["name", "editorial_state", "approval_current", "base_publication_readiness"],
	order_by="name",
):
	print(dict(row))
print(
	"skus",
	frappe.db.count("PIM SKU"),
	"offers",
	frappe.db.count("PIM Sellable Offer"),
	"listings",
	frappe.db.count("PIM Listing"),
	"snapshots",
	frappe.db.count("PIM Publication Snapshot"),
)
frappe.destroy()
