"""One product from nothing to a store plan, acting as the three pilot logins in turn.

    ../env/bin/python flow_as_three_logins.py <site>

For a throwaway copy only: it creates records and commits them. It refuses to run on the
real site. Everything is done through the same document rules the screens use, as the
signed-in person, never as Administrator.
"""

import base64
import json
import sys

import frappe

SITE = sys.argv[1]
if SITE == "pim.cetechbpa.com" or not SITE.startswith("rehearse"):
	sys.exit("This creates test records. It runs on a throwaway copy only.")

EDITOR = "pilot.editor@cetech-pilot.test"
REVIEWER = "pilot.reviewer@cetech-pilot.test"
MANAGER = "pilot.manager@cetech-pilot.test"
PNG = base64.b64decode(
	"iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)

frappe.init(site=SITE)
frappe.connect()

from frappe.model.workflow import apply_workflow, get_transitions

failed = []


def check(label, ok, detail=""):
	print(("ok   " if ok else "FAIL ") + label + (f"  [{detail}]" if detail != "" else ""))
	if not ok:
		failed.append(label)


def make(user, values):
	frappe.set_user(user)
	return frappe.get_doc(values).insert()


def act(user, doc, action):
	frappe.set_user(user)
	apply_workflow(frappe.get_doc(doc.doctype, doc.name), action)
	return frappe.get_doc(doc.doctype, doc.name)


def refused(user, doc, action):
	frappe.set_user(user)
	offered = [row["action"] for row in get_transitions(frappe.get_doc(doc.doctype, doc.name))]
	return action not in offered


# ---- Manager: the three records the setup files do not carry
system = make(
	MANAGER,
	{
		"doctype": "PIM External System",
		"system_code": "woocommerce",
		"system_name": "WooCommerce",
		"system_kind": "Commerce",
	},
)
instance = make(
	MANAGER,
	{
		"doctype": "PIM External Instance",
		"instance_code": "cetech_store",
		"instance_name": "CETECH web store",
		"external_system": system.name,
		"environment": "Development",
	},
)
surface = make(
	MANAGER,
	{
		"doctype": "PIM Sales Surface",
		"surface_code": "cetech_web_store",
		"surface_name": "CETECH web store",
		"external_instance": instance.name,
		"surface_kind": "Ecommerce",
		"allowed_audiences": [{"audience": "retail"}],
	},
)
check("Manager set up the sales surface", bool(surface.name))

# ---- Editor: one product, one item sold two ways
frappe.set_user(EDITOR)
check(
	"Editor cannot read an ERPNext Item", not frappe.has_permission("Item", "read", doc="SCREW-BRONZE-4X70")
)
check("Editor can pick an ERPNext Item", bool(frappe.has_permission("Item", "select")))
check(
	"Editor's Item list is empty, so no cost can be read from it",
	frappe.get_list("Item", fields=["name"], limit=5) == [],
)
from cetech_pim.services.sku import item_link_query

offered = item_link_query("Item", "SCREW-BRONZE", "name", 0, 10, {})
check(
	"the SKU form's Item box offers the screw",
	any("SCREW-BRONZE-4X70" in str(row) for row in offered),
	len(offered),
)

product = make(
	EDITOR,
	{
		"doctype": "PIM Product Model",
		"product_model_code": "bronze_wood_screw_4x70",
		"product_name": "4 x 70 Bronze Wood Screws",
		"product_family": "screws",
		"lifecycle_status": "Active",
		"primary_category": "screws_cat",
		"attribute_values": [
			{"attribute": "diameter", "measurement_value": 4, "measurement_uom": "Millimeter"},
			{"attribute": "length", "measurement_value": 70, "measurement_uom": "Millimeter"},
			{"attribute": "material", "value_text": "Bronze"},
		],
	},
)
picture = make(
	EDITOR,
	{
		"doctype": "File",
		"file_name": "bronze_screw.png",
		"content": PNG,
		"is_private": 1,
		"attached_to_doctype": "PIM Product Model",
		"attached_to_name": product.name,
	},
)
from cetech_pim.services.media import add_product_picture

frappe.set_user(EDITOR)
add_product_picture(product_model=product.name, file=picture.name)
make(
	EDITOR,
	{
		"doctype": "PIM Localized Content",
		"product_model": product.name,
		"locale": "en-GH",
		"title": "4 x 70 Bronze Wood Screws",
		"slug": "4-x-70-bronze-wood-screws",
		"short_description": "Bronze wood screws, 4 x 70 mm.",
		"long_description": "<p>Bronze wood screws, 4 x 70 mm.</p>",
		"seo_title": "4 x 70 Bronze Wood Screws",
		"meta_description": "Bronze wood screws, 4 x 70 mm.",
	},
)
sku = make(EDITOR, {"doctype": "PIM SKU", "product_model": product.name, "erp_item": "SCREW-BRONZE-4X70"})
check("the item got the first PIM code", sku.sku_code == "CT-000001", sku.sku_code)
piece = make(
	EDITOR,
	{
		"doctype": "PIM Sellable Offer",
		"offer_code": "bronze_wood_screw_4x70_piece",
		"display_label": "1 piece",
		"sku": sku.name,
		"quantity": 1,
	},
)
box = make(
	EDITOR,
	{
		"doctype": "PIM Sellable Offer",
		"offer_code": "bronze_wood_screw_4x70_box",
		"display_label": "Box (200 pieces)",
		"sku": sku.name,
		"quantity": 200,
		"pack_unit": "Box",
	},
)
check(
	"store SKUs for piece and box",
	(piece.store_sku, box.store_sku) == ("CT-000001", "CT-000002"),
	(piece.store_sku, box.store_sku),
)
listings = [
	make(
		EDITOR,
		{
			"doctype": "PIM Listing",
			"sellable_offer": offer.name,
			"sales_surface": surface.name,
			"locale": "en-GH",
			"listing_audiences": [{"audience": "retail"}],
		},
	)
	for offer in (piece, box)
]
product.reload()
check(
	"the product is ready", product.base_publication_readiness == "Ready", product.base_publication_readiness
)

product = act(EDITOR, act(EDITOR, product, "Begin Enrichment"), "Submit for Review")
listings = [
	act(EDITOR, act(EDITOR, listing, "Begin Enrichment"), "Submit for Review") for listing in listings
]
check(
	"Editor submitted the product and both listings",
	product.editorial_state == "Ready for Review"
	and all(row.editorial_state == "Ready for Review" for row in listings),
)
check("the submitter is recorded", product.submitted_by == EDITOR, product.submitted_by)
check(
	"Editor is not offered Mark Reviewed or Approve",
	refused(EDITOR, product, "Mark Reviewed") and refused(EDITOR, product, "Approve"),
)
check(
	"Manager is not offered Mark Reviewed (that is the Reviewer's step)",
	refused(MANAGER, product, "Mark Reviewed"),
)

# ---- Reviewer
product = act(REVIEWER, product, "Mark Reviewed")
listings = [act(REVIEWER, listing, "Mark Reviewed") for listing in listings]
check(
	"Reviewer marked all three reviewed",
	product.editorial_state == "Reviewed" and all(row.editorial_state == "Reviewed" for row in listings),
)
check("Reviewer is not offered Approve", refused(REVIEWER, product, "Approve"))

# ---- Manager: approve, prepare, plan
product = act(MANAGER, product, "Approve")
listings = [act(MANAGER, listing, "Approve") for listing in listings]
check(
	"Manager approved all three",
	product.approval_current == 1 and all(row.approval_current == 1 for row in listings),
)
frappe.set_user(MANAGER)
# The plan is the store app's (cetech_commerce_bridge), which must be installed on the copy.
from cetech_commerce_bridge.woocommerce.plan_snapshots import capture_woocommerce_plan

from cetech_pim.publication.snapshots import prepare_publication_snapshot

for listing in listings:
	prepare_publication_snapshot(listing.name)
profile = make(
	MANAGER,
	{
		"doctype": "PIM WooCommerce Publication Profile",
		"external_instance": instance.name,
		"sales_surface": surface.name,
		"product_model": product.name,
		"locale": "en-GH",
		"topology": "Variable",
		"participating_listings": [{"listing": row.name} for row in listings],
	},
)
frappe.set_user(MANAGER)
captured = capture_woocommerce_plan(profile.name)
captured = captured if isinstance(captured, str) else getattr(captured, "name", None) or captured.get("name")
plan = json.loads(frappe.get_doc("PIM WooCommerce Plan Snapshot", captured).provider_plan)
parent = plan["variable_parent"]["document"]
selectors = [(row["name"], row["options"]) for row in parent["attributes"] if row["variation"]]
specifications = [
	f"{row['name']}: {row['options'][0]}" for row in parent["attributes"] if not row["variation"]
]
variations = sorted(row["document"]["sku"] for row in plan["variations"])
check("the plan has no blockers", plan["blocking_dependencies"] == [], plan["blocking_dependencies"])
check(
	"the customer chooses the pack", selectors == [("Pack size", ["1 piece", "Box (200 pieces)"])], selectors
)
check("each pack has its own store SKU", variations == ["CT-000001", "CT-000002"], variations)
check(
	"specifications read with their units",
	specifications == ["Diameter: 4 Millimeter", "Length: 70 Millimeter", "Material: Bronze"]
	or specifications == ["Diameter: 4 mm", "Length: 70 mm", "Material: Bronze"],
	specifications,
)
check(
	"the offers' store SKUs are now fixed",
	all(
		int(frappe.db.get_value("PIM Sellable Offer", offer.name, "store_sku_locked")) == 1
		for offer in (piece, box)
	),
)

frappe.set_user("Administrator")
check(
	"nothing was written to stock or prices",
	frappe.db.count("Stock Ledger Entry") == 16 and frappe.db.count("Item Price") == 20,
)
check(
	"the Item itself is unchanged",
	frappe.db.get_value("Item", "SCREW-BRONZE-4X70", ["item_code", "stock_uom", "valuation_rate"])
	== ("SCREW-BRONZE-4X70", "Nos", 0.0),
)
frappe.db.commit()
frappe.destroy()
print("FAILED: " + "; ".join(failed) if failed else "ALL CHECKS PASSED")
sys.exit(1 if failed else 0)
