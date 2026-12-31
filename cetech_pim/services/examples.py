# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Example products: loaded with one click, removed with one click.

For showing the PIM to someone, or trying a screen, without entering real
products. A PIM Manager loads two small products with their family, items,
offers, text and a picture, all as drafts, and removes them again when they
are no longer wanted.

What keeps this safe to use on a site with real work in it:

- Every record the examples create is written down in PIM Example Record.
  Removing deletes exactly those, and whatever was built on the example
  products afterwards (listings, snapshots, plans, findings). A real record
  that uses an example family, attribute or category stops the removal with
  its name; nothing is then removed.
- Example items take their codes from a range of their own, PIM-990001 and
  up. Loading and removing examples leaves no gap in the real codes.
- The PIM does not create ERPNext Items, here as everywhere. The four example
  Items are loaded once into ERPNext by someone who may do that, from a small
  file this module hands out. Removing the examples leaves those Items alone.
"""

import os

import frappe
from frappe import _
from frappe.utils import strip_html

from cetech_pim.services.same_moment import back_to

EXAMPLE_ITEMS = (
	("EXAMPLE-GLOVE-S", "Example Work Glove S"),
	("EXAMPLE-GLOVE-M", "Example Work Glove M"),
	("EXAMPLE-GLOVE-L", "Example Work Glove L"),
	("EXAMPLE-HD-GLOVE-L", "Example Heavy Duty Glove L"),
)
ITEM_GROUP = "Products"
ITEM_UOM = "Nos"
ITEMS_FILENAME = "pim_example_items.csv"

GROUP = "example_group"
SIZE = "example_size"
MATERIAL = "example_material"
FAMILY = "example_work_gloves_family"
FAMILY_NAME = "Example: Work Gloves"
CATEGORY = "example_products"
SIZES = (("s", "S"), ("m", "M"), ("l", "L"))
PRODUCTS = ("example_work_gloves", "example_heavy_duty_gloves")
PICTURE = ("public", "images", "example_product.png")
# Records built on a product, item, offer or listing are removed with it, and so is whatever is
# built on those in turn (a snapshot, and what another app built on the snapshot). Setup records
# (family, attributes, category) are not followed: a real product that uses one stops the removal.
FOLLOWED = ("PIM Product Model", "PIM SKU", "PIM Sellable Offer", "PIM Listing", "PIM Media Asset")
RECORD = "PIM Example Record"
# Set on every record this removal deletes, through Frappe's `delete_doc(flags=...)`. A record type
# that refuses to be deleted by hand may let itself go when it sees this. Nothing else sets it.
REMOVAL_FLAG = "removing_example_products"


def _require_manager():
	roles = set(frappe.get_roles())
	if frappe.session.user != "Administrator" and not roles.intersection({"PIM Manager", "System Manager"}):
		frappe.throw(_("Only a PIM Manager can load or remove the example products."), frappe.PermissionError)


def items_csv():
	"""The four example Items as a Data Import file for ERPNext's Item."""
	lines = ["item_code,item_name,item_group,stock_uom,is_stock_item"]
	lines.extend(f"{code},{name},{ITEM_GROUP},{ITEM_UOM},0" for code, name in EXAMPLE_ITEMS)
	return "\r\n".join(lines) + "\r\n"


@frappe.whitelist()
def example_status():
	"""What the Example products dialog shows: loaded or not, and which Items are still missing."""
	_require_manager()
	recorded = frappe.get_all(RECORD, fields=["reference_doctype", "reference_name"], order_by="sequence asc")
	return {
		"loaded": bool(recorded),
		"products": [row.reference_name for row in recorded if row.reference_doctype == "PIM Product Model"],
		# What the dialog shows: the names staff will look for in the list, not the record codes.
		"product_names": [
			frappe.db.get_value("PIM Product Model", row.reference_name, "product_name") or row.reference_name
			for row in recorded
			if row.reference_doctype == "PIM Product Model"
		],
		"records": len(recorded),
		"items": [code for code, _name in EXAMPLE_ITEMS],
		"missing_items": [code for code, _name in EXAMPLE_ITEMS if not frappe.db.exists("Item", code)],
		"items_filename": ITEMS_FILENAME,
		"items_csv": items_csv(),
	}


@frappe.whitelist()
def load_examples():
	"""Create the example products. All of it, or nothing."""
	_require_manager()
	if frappe.db.count(RECORD):
		frappe.throw(_("The example products are already loaded."), frappe.ValidationError)
	missing = [code for code, _name in EXAMPLE_ITEMS if not frappe.db.exists("Item", code)]
	if missing:
		frappe.throw(
			_(
				"These example Items are not in ERPNext yet: {0}. The PIM does not create Items. Ask whoever looks after ERPNext to load the example Items file in Data Import (Item, Insert New Records), then try again."
			).format(", ".join(missing)),
			frappe.ValidationError,
		)
	taken = [name for name in PRODUCTS if frappe.db.exists("PIM Product Model", name)]
	if taken or frappe.db.exists("PIM Product Family", FAMILY):
		frappe.throw(
			_(
				"Records with the example names already exist and were not made by this button: {0}. Rename or delete them first."
			).format(", ".join(taken or [FAMILY])),
			frappe.ValidationError,
		)

	created = []
	frappe.db.savepoint("pim_examples_load")
	frappe.flags.pim_example_codes = True
	try:
		_setup(created)
		_products(created)
		_pictures(created)
	except Exception as exc:
		back_to("pim_examples_load", exc)
		raise
	finally:
		frappe.flags.pim_example_codes = False
	for sequence, (doctype, name) in enumerate(created, start=1):
		frappe.get_doc(
			{"doctype": RECORD, "reference_doctype": doctype, "reference_name": name, "sequence": sequence}
		).insert(ignore_permissions=True)
	return example_status()


def _new(created, fields):
	doc = frappe.get_doc(fields).insert()
	created.append((doc.doctype, doc.name))
	return doc


def _setup(created):
	_new(created, {"doctype": "PIM Attribute Group", "group_code": GROUP, "group_name": "Example"})
	_new(
		created,
		{
			"doctype": "PIM Attribute",
			"attribute_code": SIZE,
			"attribute_name": "Example Size",
			"attribute_group": GROUP,
			"data_type": "Select",
			"enabled": 1,
		},
	)
	for order, (code, label) in enumerate(SIZES, start=1):
		_new(
			created,
			{
				"doctype": "PIM Attribute Option",
				"attribute": SIZE,
				"option_code": code,
				"option_label": label,
				"sort_order": order * 10,
				"enabled": 1,
			},
		)
	_new(
		created,
		{
			"doctype": "PIM Attribute",
			"attribute_code": MATERIAL,
			"attribute_name": "Example Material",
			"attribute_group": GROUP,
			"data_type": "Text",
			"enabled": 1,
		},
	)
	_new(
		created,
		{
			"doctype": "PIM Product Family",
			"family_code": FAMILY,
			"family_name": FAMILY_NAME,
			"enabled": 1,
			"family_attributes": [
				{"attribute": MATERIAL, "sort_order": 10},
				{"attribute": SIZE, "required": 1, "variant_dimension": 1, "sort_order": 20},
			],
		},
	)
	_new(
		created,
		{
			"doctype": "PIM Category",
			"category_code": CATEGORY,
			"category_name": "Example Products",
			"is_group": 0,
			"enabled": 1,
		},
	)


def _products(created):
	"""The two products come in through the import from a sheet, so they are made exactly as staff's are."""
	from cetech_pim.services import product_import

	layout = product_import.sheet_layout(FAMILY)
	headings = [column["label"] for column in layout["columns"]]

	def line(**cells):
		row = [""] * len(headings)
		for heading, value in cells.items():
			row[headings.index(heading.replace("_", " "))] = value
		return row

	gloves = {
		"Product_name": "Example: Work Gloves",
		"Product_code": PRODUCTS[0],
		"Manufacturer_model": "none",
		"Category": CATEGORY,
		"Title": "Example work gloves",
		"Short_description": "An example product. Three sizes, each sold by the pair.",
		"Example_Material": "Cotton with rubber grip",
	}
	rows = [headings]
	for index, (_code, label) in enumerate(SIZES):
		cells = {
			"ERPNext_Item": EXAMPLE_ITEMS[index][0],
			"Example_Size": label,
			"Offer_name": "1 pair",
			"Quantity": "1",
			"Pack_unit": "Pair",
		}
		rows.append(line(**(gloves | cells if index == 0 else {"Product_code": PRODUCTS[0], **cells})))
	rows.append(
		line(
			Product_name="Example: Heavy Duty Gloves",
			Product_code=PRODUCTS[1],
			Manufacturer_model="EX-HD-100",
			Category=CATEGORY,
			Title="Example heavy duty gloves",
			Short_description="An example product. One size, sold by the pair and by the box of 12 pairs.",
			Example_Material="Leather",
			ERPNext_Item=EXAMPLE_ITEMS[3][0],
			Example_Size="L",
			Offer_name="1 pair",
			Quantity="1",
			Pack_unit="Pair",
		)
	)
	rows.append(
		line(
			Product_code=PRODUCTS[1],
			ERPNext_Item=EXAMPLE_ITEMS[3][0],
			Offer_name="Box of 12 pairs",
			Quantity="12",
			Pack_unit="Box",
		)
	)
	result = product_import._run(FAMILY, rows, save=True)
	if not result["ok"]:
		problems = list(result["problems"])
		for product in result["products"]:
			problems.extend(line["message"] for line in product["lines"] if not line["ok"])
			if not product["ok"] and product["message"]:
				problems.append(product["message"])
		frappe.throw(
			_("The example products could not be made: {0}").format(" ".join(problems)),
			frappe.ValidationError,
		)
	for product in PRODUCTS:
		created.append(("PIM Product Model", product))
		for name in frappe.get_all("PIM Localized Content", filters={"product_model": product}, pluck="name"):
			created.append(("PIM Localized Content", name))
		skus = frappe.get_all(
			"PIM SKU", filters={"product_model": product}, pluck="name", order_by="creation asc"
		)
		created.extend(("PIM SKU", name) for name in skus)
		for name in frappe.get_all(
			"PIM Sellable Offer", filters={"sku": ["in", skus or [""]]}, pluck="name", order_by="creation asc"
		):
			created.append(("PIM Sellable Offer", name))


def _pictures(created):
	from cetech_pim.services.media import add_product_picture

	with open(frappe.get_app_path("cetech_pim", *PICTURE), "rb") as handle:
		content = handle.read()
	for product in PRODUCTS:
		file_doc = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": f"{product}{os.path.splitext(PICTURE[-1])[1]}",
				"content": content,
				"is_private": 1,
				"decode": False,
				"attached_to_doctype": "PIM Product Model",
				"attached_to_name": product,
			}
		).insert()
		created.append(("File", file_doc.name))
		placed = add_product_picture(product, file_doc.name)
		created.append(("PIM Media Asset", placed["media_asset"]))
		created.append(("PIM Product Media", placed["product_media"]))


# ---------------------------------------------------------------- removing


@frappe.whitelist()
def remove_examples():
	"""Delete the example products and everything made from them. All of it, or nothing."""
	_require_manager()
	recorded = frappe.get_all(
		RECORD, fields=["name", "reference_doctype", "reference_name"], order_by="sequence desc"
	)
	if not recorded:
		frappe.throw(_("There are no example products to remove."), frappe.ValidationError)
	frappe.db.savepoint("pim_examples_remove")
	removed = []
	try:
		done = set()
		for row in recorded:
			_remove(row.reference_doctype, row.reference_name, done, removed)
			frappe.delete_doc(RECORD, row.name, ignore_permissions=True, force=True)
	except Exception as exc:
		back_to("pim_examples_remove", exc)
		frappe.clear_messages()
		frappe.throw(
			_(
				"The example products were not removed, and nothing was changed. Something real still uses them: {0}"
			).format(" ".join(strip_html(str(exc)).split())),
			frappe.ValidationError,
		)
	frappe.clear_messages()
	return {"removed": len(removed), "status": example_status()}


def _remove(doctype, name, done, removed, built_on_example=False):
	"""Delete one record, after what is built on it. `built_on_example`: it was reached from an
	example record, so what is built on it is followed too, whatever its kind."""
	key = (doctype, name)
	if key in done:
		return
	done.add(key)
	if not frappe.db.exists(doctype, name):
		return
	follow = built_on_example or doctype in FOLLOWED
	if follow:
		for other_doctype, other_name in _built_on(doctype, name):
			_remove(other_doctype, other_name, done, removed, built_on_example=True)
		for issue in frappe.get_all(
			"PIM Quality Issue", filters={"entity_doctype": doctype, "entity_name": name}, pluck="name"
		):
			frappe.delete_doc("PIM Quality Issue", issue, ignore_permissions=True, force=True)
	frappe.delete_doc(doctype, name, ignore_permissions=True, flags={REMOVAL_FLAG: True})
	if follow:
		# Deleting an item or offer re-checks its product, which can write findings again.
		for issue in frappe.get_all(
			"PIM Quality Issue", filters={"entity_doctype": doctype, "entity_name": name}, pluck="name"
		):
			frappe.delete_doc("PIM Quality Issue", issue, ignore_permissions=True, force=True)
	removed.append(key)


def _built_on(doctype, name):
	"""PIM records that point at this one through a Link field: its listings, snapshots, placements."""
	found = []
	links = frappe.get_all(
		"DocField",
		filters={"fieldtype": "Link", "options": doctype, "parent": ["like", "PIM %"]},
		fields=["parent", "fieldname"],
	)
	for link in links:
		if link.parent == RECORD:
			continue
		if frappe.get_meta(link.parent).istable:
			for row in frappe.get_all(
				link.parent, filters={link.fieldname: name}, fields=["parent", "parenttype"]
			):
				if row.parent and row.parenttype and (row.parenttype, row.parent) != (doctype, name):
					found.append((row.parenttype, row.parent))
		else:
			for other in frappe.get_all(link.parent, filters={link.fieldname: name}, pluck="name"):
				if (link.parent, other) != (doctype, name):
					found.append((link.parent, other))
	return found
