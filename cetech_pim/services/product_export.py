# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Hand a family's products out as a sheet, in the layout the import reads.

The sheet has the same headings as the one staff fill for an import
(`services/product_import.py`), so it can be read, corrected by adding lines,
and brought back in: a product the PIM already has is found by its name, an
item by its ERPNext Item, a pack by its quantity and pack unit. One line is
one way of selling one item. A product without items has one line; an item
without an offer has one line with the offer columns empty.

Only products, items and offers that are switched on are in the sheet, and
only those the signed-in person may read. Nothing is written here, and
nothing here reads a price.
"""

import frappe
from frappe import _
from frappe.utils import cint, cstr, today

from cetech_pim.services import sheet_files
from cetech_pim.services.attributes import format_number
from cetech_pim.services.locales import primary_locale
from cetech_pim.services.product_import import CHOICE_SEPARATOR, MAX_LINES, sheet_layout

VALUE_FIELDS = [
	"parent",
	"attribute",
	"value_text",
	"value_long_text",
	"value_integer",
	"value_decimal",
	"value_boolean",
	"value_date",
	"value_option",
	"measurement_value",
	"measurement_uom",
	"value_link_name",
	"value_url",
]


@frappe.whitelist()
def export_sheet(product_family):
	"""The products of one family as an Excel file, with how much is in it.

	Every cell of the file is text, so Excel shows each value as the PIM holds it. A family
	without products gives no file.
	"""
	sheet = family_sheet(product_family)
	rows = sheet.pop("rows")
	headings = sheet.pop("headings")
	if rows:
		sheet.update(sheet_files.as_download(sheet["filename"], sheet_files.workbook(headings, rows)))
	return sheet


def family_sheet(product_family):
	"""The products of one family as headings and lines."""
	if not frappe.has_permission("PIM Product Model", "read"):
		frappe.throw(
			_("Your login may not read products. Ask a PIM Manager if it should."), frappe.PermissionError
		)
	layout = sheet_layout(product_family)
	columns = [column for column in layout["columns"] if not column.get("hidden")]
	products = frappe.get_list(
		"PIM Product Model",
		filters={"product_family": layout["family"], "enabled": 1},
		fields=[
			"name",
			"product_name",
			"brand",
			"manufacturer_model",
			"no_manufacturer_model",
			"primary_category",
		],
		order_by="product_name asc, creation asc",
		limit_page_length=0,
	)
	names = [product.name for product in products]
	items = _items(names)
	offers = _offers([item.name for group in items.values() for item in group])
	texts = _texts(names)
	values = _values("PIM Product Model", names)
	variant_values = _values("PIM SKU", [item.name for group in items.values() for item in group])
	option_labels = _option_labels(columns)
	categories = _category_names({product.primary_category for product in products})

	rows, item_count, offer_count = [], 0, 0
	for product in products:
		text = texts.get(product.name) or {}
		details = {
			"product_name": product.product_name,
			"brand": product.brand or "",
			"manufacturer_model": "none"
			if cint(product.no_manufacturer_model)
			else product.manufacturer_model or "",
			"category": categories.get(product.primary_category, ""),
			"title": text.get("title") or "",
			"short_description": text.get("short_description") or "",
		}
		details.update(_value_cells(columns, "specification", values.get(product.name), option_labels))
		# The name is on every line, so a sheet that is sorted still keeps its products whole.
		# The other details are on the product's first line only, as the import reads them.
		on_this_line = details
		for item in items.get(product.name) or [None]:
			cells = dict(on_this_line)
			if item:
				item_count += 1
				cells["erp_item"] = item.erp_item or ""
				cells.update(_value_cells(columns, "variant", variant_values.get(item.name), option_labels))
			for offer in (offers.get(item.name) if item else None) or [None]:
				line = dict(cells)
				if offer:
					offer_count += 1
					line["offer_label"] = offer.display_label or ""
					line["quantity"] = format_number(offer.quantity or 1)
					line["pack_unit"] = offer.pack_unit or ""
				rows.append([line.get(column["key"], "") for column in columns])
				cells = {key: value for key, value in cells.items() if key not in details}
				cells["product_name"] = product.product_name
			on_this_line = {"product_name": product.product_name}

	return {
		"product_family": layout["family"],
		"family_name": layout["family_name"],
		"filename": f"pim_products_{frappe.scrub(layout['family'])}_{today()}.xlsx",
		"headings": [column["label"] for column in columns],
		"rows": rows,
		"counts": {
			"products": len(products),
			"items": item_count,
			"offers": offer_count,
			"lines": len(rows),
		},
		"max_lines": MAX_LINES,
	}


def _items(products):
	by_product = {}
	if not products:
		return by_product
	for item in frappe.get_list(
		"PIM SKU",
		filters={"product_model": ["in", products], "enabled": 1},
		fields=["name", "product_model", "erp_item", "sku_code"],
		order_by="sku_code asc",
		limit_page_length=0,
	):
		by_product.setdefault(item.product_model, []).append(item)
	return by_product


def _offers(items):
	by_item = {}
	if not items:
		return by_item
	for offer in frappe.get_list(
		"PIM Sellable Offer",
		filters={"sku": ["in", items], "enabled": 1},
		fields=["name", "sku", "display_label", "quantity", "pack_unit"],
		order_by="quantity asc, creation asc",
		limit_page_length=0,
	):
		by_item.setdefault(offer.sku, []).append(offer)
	return by_item


def _texts(products):
	if not products:
		return {}
	return {
		row.product_model: row
		for row in frappe.get_list(
			"PIM Localized Content",
			filters={"product_model": ["in", products], "locale": primary_locale()},
			fields=["product_model", "title", "short_description"],
			limit_page_length=0,
		)
	}


def _values(parenttype, parents):
	"""The value rows of the records already read above, by record and then by attribute."""
	by_parent = {}
	if not parents:
		return by_parent
	for row in frappe.get_all(
		"PIM Product Attribute Value",
		filters={"parenttype": parenttype, "parent": ["in", parents]},
		fields=VALUE_FIELDS,
		order_by="parent asc, idx asc",
	):
		by_parent.setdefault(row.parent, {}).setdefault(row.attribute, []).append(row)
	return by_parent


def _option_labels(columns):
	"""Every choice of the sheet's columns by its record, switched off ones too: a value may still hold one."""
	attributes = [
		column["attribute"] for column in columns if column.get("data_type") in ("Select", "Multi Select")
	]
	if not attributes:
		return {}
	return {
		row.name: row.option_label or row.option_code
		for row in frappe.get_all(
			"PIM Attribute Option",
			filters={"attribute": ["in", attributes]},
			fields=["name", "option_code", "option_label"],
		)
	}


def _category_names(codes):
	"""A category as the import finds it again: by its name, or by its code when two share the name."""
	codes = [code for code in codes if code]
	if not codes:
		return {}
	names = dict(
		frappe.get_all(
			"PIM Category", filters={"name": ["in", codes]}, fields=["name", "category_name"], as_list=True
		)
	)
	seen, shared = set(), set()
	for name in frappe.get_all(
		"PIM Category",
		filters={"category_name": ["in", [name for name in names.values() if name] or [""]]},
		pluck="category_name",
	):
		(shared if name in seen else seen).add(name)
	return {code: code if not name or name in shared else name for code, name in names.items()}


def _value_cells(columns, kind, by_attribute, option_labels):
	cells = {}
	for column in columns:
		if column["kind"] != kind or "attribute" not in column:
			continue
		rows = (by_attribute or {}).get(column["attribute"])
		if not rows:
			continue
		text, unit = _value_text(column["data_type"], rows, option_labels)
		cells[column["key"]] = text
		if column["data_type"] == "Measurement":
			cells[f"u:{column['attribute']}"] = unit
	return cells


def _value_text(data_type, rows, option_labels):
	"""One cell for the value rows of one attribute, written as the import reads it."""
	row = rows[0]
	if data_type == "Multi Select":
		labels = [option_labels.get(each.value_option) for each in rows if each.value_option]
		return f"{CHOICE_SEPARATOR} ".join(label for label in labels if label), ""
	if data_type == "Select":
		return option_labels.get(row.value_option) or "", ""
	if data_type == "Measurement":
		if row.measurement_value is None:
			return "", ""
		return format_number(row.measurement_value), row.measurement_uom or ""
	if data_type == "Boolean":
		return ("yes" if cint(row.value_boolean) else "no"), ""
	if data_type == "Integer":
		return ("" if row.value_integer is None else str(cint(row.value_integer))), ""
	if data_type == "Decimal":
		return format_number(row.value_decimal), ""
	field = {
		"Text": "value_text",
		"Long Text": "value_long_text",
		"Date": "value_date",
		"URL": "value_url",
		"Link": "value_link_name",
	}.get(data_type)
	return (cstr(row.get(field)) if field and row.get(field) is not None else ""), ""
