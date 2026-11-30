"""Make pilot products with evidence for a write-up trial, on a laptop site. No outside call.

    cd sites && ../env/bin/python <path>/make_trial_products.py <site> <products.json> <items_for_staff.csv> <numbers>

- <site> must end in .localhost;
- <products.json> is `pilot_data/pilot_products_2026-11-11.json`, <items_for_staff.csv> is
  `pilot_data/import_0.10/items_for_staff.csv` (the set-up files must be loaded first, with
  `dev/pilot/load_import_files.sh`);
- <numbers> are the products' numbers in that file, for example 1,2,3,4,5,6,7,8,9,10.

For each product: the PIM product (name, family, brand, category; the manufacturer model where
the file names one), one item for each ERPNext Item of the product with its variant values where
they can be read, and two pieces of evidence: the shop's text as the file holds it (title,
categories, brand, choices, how it is sold) and the file's notes, less any sentence that holds a
money amount. No price is read: the file's reference prices stay out of the PIM. No picture is fetched. Running it again makes nothing twice.
"""

import csv
import re
import sys

import frappe

UNIT_WORDS = {
	"l": "Litre",
	"mm": "Millimeter",
	"in": "Inch",
	"w": "Watt",
	"nm": "Newton Meter",
	"yd": "Yard",
	"v": "Volt",
}
SHOP_SOURCE = "The shop's public page, read on 11 Nov 2026"
NOTES_SOURCE = "Pilot sample notes, 11 Nov 2026"


def main(site, products_file, items_file, numbers):
	if not site.endswith(".localhost"):
		raise SystemExit("This script runs on a laptop site (a name ending in .localhost) only.")
	import json

	wanted = [int(number) for number in numbers.split(",") if number.strip()]
	products = {p["no"]: p for p in json.load(open(products_file, encoding="utf-8"))["products"]}
	with open(items_file, encoding="utf-8", newline="") as handle:
		item_rows = list(csv.DictReader(handle))
	frappe.init(site=site, sites_path=".")
	frappe.connect()
	frappe.set_user("Administrator")
	try:
		from cetech_pim.services.evidence import add_evidence

		made = []
		for number in wanted:
			product = products[number]
			rows = [row for row in item_rows if int(row["product_no"]) == number]
			name = _product(product, rows)
			for row, sku in zip(rows, product["skus"], strict=False):
				_item(name, product, row, sku)
			add_evidence(
				name, "shop_text", text=_shop_text(product), source=f"{SHOP_SOURCE} ({product['store_url']})"
			)
			notes = without_amounts(product.get("notes"))
			if notes:
				add_evidence(name, "note", text=notes, source=NOTES_SOURCE)
			frappe.db.commit()
			made.append((number, name, product["working_name"], len(rows)))
		for number, name, title, items in made:
			print(f"{number:>2}  {name}  {title}  ({items} {'item' if items == 1 else 'items'})")
	finally:
		frappe.destroy()


def _family(family_name):
	return frappe.db.get_value("PIM Product Family", {"family_name": family_name}, "name")


def _category(category_name):
	return frappe.db.get_value("PIM Category", {"category_name": category_name}, "name")


def _product(product, rows):
	family = _family(product["proposed_family"])
	if not family:
		raise SystemExit(f"No family {product['proposed_family']}: load the set-up files first.")
	existing = frappe.db.get_value(
		"PIM Product Model", {"product_name": product["working_name"], "product_family": family}, "name"
	)
	if existing:
		return existing
	brand = product.get("brand") if frappe.db.exists("Brand", product.get("brand") or "") else None
	model = re.search(r"\b([A-Z]{3,}\d{3,}[A-Z0-9]*)\b", product["store_title"])
	doc = frappe.get_doc(
		{
			"doctype": "PIM Product Model",
			"product_name": product["working_name"],
			"product_family": family,
			"brand": brand,
			"manufacturer_model": model.group(1) if model else None,
			"primary_category": _category(rows[0]["category"]) if rows else None,
			"lifecycle_status": "Active",
			"enabled": 1,
		}
	).insert()
	return doc.name


def _item(product_name, product, row, sku):
	item = row["erpnext_item_code"]
	if not frappe.db.exists("Item", item):
		print(f"   Item {item} is not in ERPNext; its item is left out.")
		return
	if frappe.db.exists("PIM SKU", {"erp_item": item, "enabled": 1}):
		return
	family = frappe.db.get_value("PIM Product Model", product_name, "product_family")
	dimensions = {
		frappe.db.get_value("PIM Attribute", attribute, "attribute_name").lower(): attribute
		for attribute in frappe.get_all(
			"PIM Family Attribute",
			filters={"parent": family, "parenttype": "PIM Product Family", "variant_dimension": 1},
			pluck="attribute",
		)
	}
	values = []
	for dimension, written in (sku.get("variant_values") or {}).items():
		attribute = dimensions.get(dimension.lower())
		value = attribute and _value(attribute, written)
		if value:
			values.append(value)
	frappe.get_doc(
		{
			"doctype": "PIM SKU",
			"product_model": product_name,
			"erp_item": item,
			"enabled": 1,
			"variant_values": values,
		}
	).insert()


def _value(attribute, written):
	data_type = frappe.db.get_value("PIM Attribute", attribute, "data_type")
	written = str(written).strip()
	if data_type == "Measurement":
		match = re.match(r"^([\d.]+)\s*([A-Za-z]+)$", written)
		unit = match and UNIT_WORDS.get(match.group(2).lower())
		if match and unit and frappe.db.exists("UOM", unit):
			return {
				"attribute": attribute,
				"measurement_value": float(match.group(1)),
				"measurement_uom": unit,
			}
		return None
	if data_type == "Select":
		option = frappe.db.get_value(
			"PIM Attribute Option", {"attribute": attribute, "option_label": written}, "name"
		)
		return option and {"attribute": attribute, "value_option": option}
	if data_type == "Integer" and written.isdigit():
		return {"attribute": attribute, "value_integer": int(written)}
	if data_type == "Text":
		return {"attribute": attribute, "value_text": written}
	return None


def without_amounts(text):
	"""The text without any sentence that holds a money amount (the sample's notes mention prices)."""
	import re

	from cetech_pim.services.ai.prompts import remove_amounts

	if not text:
		return ""
	sentences = re.findall(r"(?:[^.!?]|\.(?=\d))+(?:[.!?]+|$)", str(text))
	kept = [
		sentence.strip() for sentence in sentences if sentence.strip() and not remove_amounts(sentence)[1]
	]
	return " ".join(kept)


def _shop_text(product):
	"""What the shop's page said, as the sample file holds it. Never its prices."""
	lines = [f"Title on the shop: {product['store_title']}"]
	if product.get("store_categories"):
		lines.append("Categories on the shop: " + " > ".join(product["store_categories"]))
	if product.get("brand") and product.get("brand_source") == "store brand field":
		lines.append(f"Brand on the shop: {product['brand']}")
	choices = {}
	for sku in product.get("skus") or []:
		for dimension, value in (sku.get("variant_values") or {}).items():
			choices.setdefault(dimension, [])
			if str(value) not in choices[dimension]:
				choices[dimension].append(str(value))
	for dimension, values in choices.items():
		lines.append(f"{dimension} on the shop: " + ", ".join(values))
	sold = []
	for sku in product.get("skus") or []:
		for offer in sku.get("offers") or []:
			if offer.get("offer_label") and offer["offer_label"] not in sold:
				sold.append(offer["offer_label"])
	if sold:
		lines.append("Sold on the shop as: " + ", ".join(sold))
	return "\n".join(lines)


if __name__ == "__main__":
	main(*sys.argv[1:5])
