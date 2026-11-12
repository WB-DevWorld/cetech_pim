"""Turn the pilot product file and the setup proposal into import files.

    python dev/pilot/build_import_files.py <products.json> <masters_proposal.json> <output folder>

The output is one CSV per kind of record, numbered in the order they must be
loaded, for Frappe's own Data Import (Desk > Data Import, or `bench data-import`).
Column names are field names, which Data Import accepts as they are.

What is written, and what is not:
- ERPNext: units that ERPNext does not ship, item groups, brands, Items.
- PIM: attribute groups, attributes, options, families, categories.
- No price, cost, stock or barcode. The reference price in the product file is not read.
- No PIM product, SKU, offer or listing. Entering those is the pilot.

This script only reads two files and writes a folder. It does not connect to any site.
"""

import csv
import json
import re
import sys
from pathlib import Path

ITEM_NAME_LIMIT = 140


def main(products_path, proposal_path, out_dir):
	products = json.loads(Path(products_path).read_text(encoding="utf-8"))["products"]
	proposal = json.loads(Path(proposal_path).read_text(encoding="utf-8"))
	out = Path(out_dir)
	out.mkdir(parents=True, exist_ok=True)
	families = {row["family_code"]: row for row in proposal["families"]}
	items = list(_items(products, proposal, families))

	_write(
		out / "01_uom.csv",
		["uom_name", "symbol", "must_be_whole_number", "enabled"],
		[
			[row["uom_name"], row.get("symbol", ""), row.get("must_be_whole_number", 0), 1]
			for row in proposal["units_to_add"]
		],
	)
	parent = proposal["item_group_parent"]
	groups = [[parent["item_group_name"], parent["parent_item_group"], 1]]
	for name in sorted({item["item_group"] for item in items}):
		groups.append([name, parent["item_group_name"], 0])
	_write(out / "02_item_group.csv", ["item_group_name", "parent_item_group", "is_group"], groups)
	_write(
		out / "03_brand.csv",
		["brand"],
		[[name] for name in sorted({i["brand"] for i in items if i["brand"]})],
	)
	_write(
		out / "04_item.csv",
		["item_code", "item_name", "item_group", "stock_uom", "is_stock_item", "brand"],
		[[i["item_code"], i["item_name"], i["item_group"], i["stock_uom"], 1, i["brand"]] for i in items],
	)
	_write(
		out / "05_pim_attribute_group.csv",
		["group_code", "group_name", "sort_order", "enabled"],
		[[g["group_code"], g["group_name"], g.get("sort_order", 0), 1] for g in proposal["attribute_groups"]],
	)
	attribute_rows = []
	for attribute in proposal["attributes"]:
		head = [
			attribute["attribute_code"],
			attribute["attribute_name"],
			attribute["attribute_group"],
			attribute["data_type"],
			1,
		]
		# One line per allowed unit; the attribute's own columns only on the first.
		allowed = attribute.get("allowed_units") or [""]
		for index, unit in enumerate(allowed):
			attribute_rows.append([*(head if index == 0 else [""] * len(head)), unit])
	_write(
		out / "06_pim_attribute.csv",
		["attribute_code", "attribute_name", "attribute_group", "data_type", "enabled", "allowed_units.uom"],
		attribute_rows,
	)
	options = []
	for attribute, rows in proposal["options"].items():
		for index, (code, label) in enumerate(rows, start=1):
			options.append([attribute, code, label, index * 10, 1])
	_write(
		out / "07_pim_attribute_option.csv",
		["attribute", "option_code", "option_label", "sort_order", "enabled"],
		options,
	)
	family_rows = []
	for family in proposal["families"]:
		for index, (attribute, required, variant) in enumerate(family["attributes"], start=1):
			head = [family["family_code"], family["family_name"], 1] if index == 1 else ["", "", ""]
			family_rows.append([*head, attribute, required, variant, index * 10])
	_write(
		out / "08_pim_product_family.csv",
		[
			"family_code",
			"family_name",
			"enabled",
			"family_attributes.attribute",
			"family_attributes.required",
			"family_attributes.variant_dimension",
			"family_attributes.sort_order",
		],
		family_rows,
	)
	_write(
		out / "09_pim_category.csv",
		["category_code", "category_name", "parent_pim_category", "is_group", "enabled"],
		[
			[c["category_code"], c["category_name"], c.get("parent", ""), c.get("is_group", 0), 1]
			for c in proposal["categories"]
		],
	)
	_write(
		out / "optional_uom_symbols.csv",
		["name", "symbol"],
		[[row["name"], row["symbol"]] for row in proposal.get("unit_symbols_optional", [])],
	)
	_write(
		out / "items_for_staff.csv",
		[
			"product_no",
			"tier",
			"product",
			"family",
			"category",
			"brand",
			"variant",
			"erpnext_item_code",
			"stock_unit",
			"offers (label = quantity in stock units, suggested Pack Unit)",
		],
		[
			[
				i["product_no"],
				i["tier"],
				i["product"],
				families[i["family"]]["family_name"],
				i["category_name"],
				i["brand"],
				i["variant_label"],
				i["item_code"],
				i["stock_uom"],
				i["offers"],
			]
			for i in items
		],
	)
	print(f"{len(items)} items, {len(groups)} item groups, {len(families)} families -> {out}")


def _items(products, proposal, families):
	seen = set()
	categories = {row["category_code"]: row["category_name"] for row in proposal["categories"]}
	for product in products:
		plan = proposal["products"][str(product["no"])]
		family = families[plan["family"]]
		for sku in product["skus"]:
			label = _text(sku.get("variant_label"))
			suffix = _code_part(label)
			code = plan["item_code_base"] + (f"-{suffix}" if suffix else "")
			# Two store variations with the same values (product 12) still are two Items.
			number = 2
			while code in seen:
				code = f"{plan['item_code_base']}-{suffix}-{number}"
				number += 1
			seen.add(code)
			name = product["working_name"] + (f" {label.replace(' / ', ' ')}" if label else "")
			yield {
				"product_no": product["no"],
				"tier": product["pilot_tier"],
				"product": product["working_name"],
				"family": plan["family"],
				"category_name": categories[plan["category"]],
				"brand": (product.get("brand") or "").strip(),
				"variant_label": label,
				"item_code": code,
				"item_name": name[:ITEM_NAME_LIMIT],
				"item_group": family["family_name"],
				"stock_uom": sku["proposed_stock_unit"],
				"offers": "; ".join(
					_offer_text(offer, sku["proposed_stock_unit"]) for offer in sku["offers"]
				),
			}


def _offer_text(offer, stock_unit):
	quantity = offer["quantity_in_stock_units"]
	sold_as = offer.get("sold_as") or ""
	pack = sold_as if quantity not in (1, 1.0, None) and sold_as != stock_unit else ""
	if quantity is None:
		return f"{offer['offer_label']} = quantity to be confirmed by staff"
	return f"{offer['offer_label']} = {quantity:g}" + (f", {pack}" if pack else "")


def _text(value):
	return "" if value is None else str(value).strip()


def _code_part(label):
	"""'4 L / Cream' -> '4L-CREAM'. Letters, digits, dots; parts joined by hyphens.

	A remark in brackets, as in '22 Nm (second listing)', is not part of the code.
	"""
	label = re.sub(r"\([^)]*\)", "", label)
	parts = [re.sub(r"[^A-Za-z0-9.]+", "", part) for part in label.split("/")]
	return "-".join(part.upper() for part in parts if part)


def _write(path, header, rows):
	with open(path, "w", encoding="utf-8", newline="") as handle:
		writer = csv.writer(handle, lineterminator="\n")
		writer.writerow(header)
		writer.writerows(rows)


if __name__ == "__main__":
	if len(sys.argv) != 4:
		sys.exit(__doc__)
	main(*sys.argv[1:])
