# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Bring many products in from one sheet, one product family at a time.

Staff download a sheet made for one family: its columns are the product's
name and classification, the family's specifications, the things its items
differ by, and how each item is sold. One line is one way of selling one
item. Lines with the same product belong together.

The sheet is always checked first. A check does everything an import does,
with every rule the forms apply, and then undoes all of it, so what it
reports is what an import would do. An import saves each product whose
lines are all in order and leaves out, whole, each product with a problem.
Nothing is half-saved.

A product is found again by its name as it is written, so "Claw Hammer 16oz"
and "Claw-Hammer 16 oz" would become two. So the check also lists each new
product of the sheet that looks like one the PIM has, or like one above it
in the sheet, as a person adding one by hand is shown them (D73,
`services/twins.py`). The list is for a person to read: it leaves no product
out, and the import is what it was.

A sheet of more than 150 lines is checked and imported by the server's
background worker, one product after the other, each saved for good or left
out whole as it goes; the page shows how far it is (`services/long_sheets.py`).

Every record is created the ordinary way, as a draft, under the signed-in
person's own permissions. Products still go through review and approval.
Nothing here reads a price. Nothing here writes an ERPNext Item either: where
PIM Settings lets the PIM make Items, a line may leave ERPNext Item empty, and
the item's own save has `services/items.py` make it, as the SKU form does.
"""

import re

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt, strip_html

from cetech_pim.services import long_sheets, sheet_files, twins
from cetech_pim.services.attributes import allowed_units
from cetech_pim.services.bulk_items import TABLE_TYPES
from cetech_pim.services.items import may_make_items
from cetech_pim.services.locales import primary_locale
from cetech_pim.services.number_reader import read_detail, read_number
from cetech_pim.services.offers import find_enabled_offer_for_pack
from cetech_pim.services.sku_codes import PACK_UNITS
from cetech_pim.services.value_source import SHEET, said_by

# One request does a whole sheet, twice (check, then import), and each line is several
# documents with their checks. 150 lines stay well inside the web server's time limit.
# A longer sheet is handed to the background worker (services/long_sheets.py).
LINES_AT_ONCE = 150
MAX_LINES = 2000
SHEET_TYPES = ("csv", "xlsx")
# What a cell of the sheet can hold: every kind of value the form takes.
SHEET_VALUE_TYPES = (*TABLE_TYPES, "Long Text", "Date", "Multi Select", "URL", "Link")
# Several choices in one cell are separated by a semicolon: "Wood; Metal".
CHOICE_SEPARATOR = ";"
DATE_PATTERN = re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})(?:[ T]00:00(?::00(?:\.0+)?)?)?$")
NONE_WORDS = frozenset({"none", "no model", "n/a", "na", "-"})
YES_WORDS = frozenset({"1", "yes", "y", "true"})
NO_WORDS = frozenset({"0", "no", "n", "false"})
ROW_ERRORS = (
	frappe.ValidationError,
	frappe.DuplicateEntryError,
	frappe.DoesNotExistError,
	frappe.PermissionError,
)

PRODUCT_COLUMNS = (
	("product_name", "Product name"),
	("product_code", "Product code"),
	("brand", "Brand"),
	("manufacturer_model", "Manufacturer model"),
	("category", "Category"),
	("title", "Title"),
	("short_description", "Short description"),
)
ITEM_COLUMN = ("erp_item", "ERPNext Item")
OFFER_COLUMNS = (
	("offer_label", "Offer name"),
	("quantity", "Quantity"),
	("pack_unit", "Pack unit"),
)


# ---------------------------------------------------------------- the sheet for a family


@frappe.whitelist()
def import_template(product_family):
	"""The empty sheet for one family: its column headings, and how to fill them."""
	_require_import_rights()
	layout = sheet_layout(product_family)
	# The Product code column is still read from a sheet that has it, and is no longer handed out.
	layout = dict(layout, columns=[column for column in layout["columns"] if not column.get("hidden")])
	notes = [
		_("One line is one way of selling one item. Lines with the same Product name belong to one product."),
		_(
			"Product name is needed on the first line of each product. On the lines under it, leave it empty or repeat it."
		),
		_(
			"A product that is already in the PIM is found by its name. Its own details are left as they are, and the items of the sheet are added to it."
		),
		_(
			"To change such a product from the sheet, tick Also change products that are already in the PIM. Brand, Manufacturer model, Category, Title, Short description and the specifications are then taken from the sheet wherever their cell is filled. An empty cell changes nothing. A product's name and its items are not changed."
		),
		_(
			"ERPNext Item is the Item's code. Leave it empty and the PIM makes the Item for that line. Two lines of one product that differ in nothing but how the item is sold are one item."
		)
		if may_make_items()
		else _("ERPNext Item is the Item's code. The Item must exist in ERPNext already."),
		_(
			"Offer name, Quantity and Pack unit say how the item is sold: 1 piece, or a Box of 200. Leave Offer name empty to add the item without an offer."
		),
		_("Pack unit is one of: {0}.").format(", ".join(PACK_UNITS)),
		_("Manufacturer model: write none when the maker gives the product no model number."),
		_(
			"A sheet holds at most {0} lines. Check it first; nothing is saved by a check. A sheet of more than {1} lines is checked and imported in the background, and the page shows how far it is."
		).format(MAX_LINES, LINES_AT_ONCE),
	]
	for column in layout["columns"]:
		if column.get("data_type") == "Multi Select":
			notes.append(
				_("{0} takes one or more of: {1}. Put a semicolon between them.").format(
					column["label"], ", ".join(column["choices"])
				)
			)
		elif column.get("choices"):
			notes.append(_("{0} is one of: {1}.").format(column["label"], ", ".join(column["choices"])))
		if column.get("data_type") == "Link":
			notes.append(
				_("{0} is a {1}. Write its name exactly as its own list shows it.").format(
					column["label"], _(column["link_doctype"])
				)
			)
		if column.get("data_type") == "Date":
			notes.append(
				_("{0} is a date, written year-month-day, such as 2026-11-19.").format(column["label"])
			)
		if column.get("units"):
			notes.append(_("{0} is one of: {1}.").format(column["label"], ", ".join(column["units"])))
	return {
		"product_family": layout["family"],
		"family_name": layout["family_name"],
		"headings": [column["label"] for column in layout["columns"]],
		"example_rows": _example_rows(layout),
		"notes": notes,
		"left_out": layout["left_out"],
	}


@frappe.whitelist()
def template_file(product_family, example=0):
	"""The sheet for one family as an Excel file: empty, or with its made-up lines.

	Every cell is text, so Excel keeps what is typed as it is typed. The notes on how to
	fill the sheet are on a second sheet of the file.
	"""
	template = import_template(product_family)
	family = frappe.scrub(template["product_family"])
	filename = f"pim_products_{family}_example.xlsx" if cint(example) else f"pim_products_{family}.xlsx"
	rows = template["example_rows"] if cint(example) else []
	return sheet_files.as_download(
		filename, sheet_files.workbook(template["headings"], rows, notes=template["notes"])
	)


def _example_rows(layout):
	"""Two made-up lines that show how a filled sheet looks: one item sold singly and by the box.

	Nothing here is real and nothing is saved by showing it. `ITEM-CODE-1` stands for an Item's code.
	"""

	def made_up(column):
		if column.get("unit_of"):
			return (column.get("units") or [""])[0]
		kind = column.get("data_type")
		if kind in ("Select", "Multi Select"):
			return (column.get("choices") or [""])[0]
		if kind == "Boolean":
			return "yes"
		if kind in ("Text", "Long Text"):
			return _("text")
		if kind == "Date":
			return "2026-01-31"
		if kind == "URL":
			return "https://example.com/page"
		if kind == "Link":
			# A made-up name would be refused, and a real one is not this sheet's to show.
			return ""
		return "1"

	# Where the PIM makes Items the example leaves the box empty, as staff will.
	item = "" if may_make_items() else "ITEM-CODE-1"
	product = {
		"product_name": _("Example product"),
		"manufacturer_model": "none",
		"title": _("Example product"),
		"short_description": _("One sentence about the product."),
		"erp_item": item,
		"offer_label": _("1 piece"),
		"quantity": "1",
	}
	box = {"erp_item": item, "offer_label": _("Box of 10"), "quantity": "10", "pack_unit": "Box"}
	first, second = [], []
	for column in layout["columns"]:
		if "attribute" in column or column.get("unit_of"):
			first.append(made_up(column))
			second.append("")
		else:
			first.append(product.get(column["key"], ""))
			second.append(box.get(column["key"], ""))
	return [first, second]


def sheet_layout(product_family):
	if not product_family or not frappe.db.exists("PIM Product Family", product_family):
		frappe.throw(_("Choose a product family."), frappe.ValidationError)
	family = frappe.get_doc("PIM Product Family", product_family)
	family.check_permission("read")
	names = [row.attribute for row in family.family_attributes or [] if row.attribute]
	meta = {
		row.name: row
		for row in frappe.get_all(
			"PIM Attribute",
			filters={"name": ["in", names or [""]]},
			fields=["name", "attribute_name", "data_type", "enabled", "link_doctype"],
		)
	}
	columns = [{"key": key, "label": label, "kind": "product"} for key, label in PRODUCT_COLUMNS]
	for column in columns:
		if column["key"] == "product_code":
			column["hidden"] = True
	taken = {_norm(column["label"]) for column in columns}
	taken.update(_norm(label) for _key, label in (ITEM_COLUMN, *OFFER_COLUMNS))
	specification, variant, left_out = [], [], []
	rows = sorted(family.family_attributes or [], key=lambda row: (cint(row.sort_order), cint(row.idx)))
	for row in rows:
		attribute = meta.get(row.attribute)
		if not attribute or not cint(attribute.enabled):
			continue
		if attribute.data_type not in SHEET_VALUE_TYPES:
			left_out.append(attribute.attribute_name)
			continue
		label = attribute.attribute_name
		if _norm(label) in taken:
			label = f"{label} ({_('specification')})"
		taken.add(_norm(label))
		column = {
			"key": f"a:{attribute.name}",
			"label": label,
			"kind": "variant" if cint(row.variant_dimension) else "specification",
			"attribute": attribute.name,
			"attribute_name": attribute.attribute_name,
			"data_type": attribute.data_type,
		}
		if attribute.data_type in ("Select", "Multi Select"):
			column["options"] = _options(attribute.name)
			column["choices"] = [option["label"] for option in column["options"]]
		if attribute.data_type == "Link":
			column["link_doctype"] = attribute.link_doctype
		target = variant if cint(row.variant_dimension) else specification
		target.append(column)
		if attribute.data_type == "Measurement":
			unit_label = f"{label} {_('unit')}"
			taken.add(_norm(unit_label))
			target.append(
				{
					"key": f"u:{attribute.name}",
					"label": unit_label,
					"kind": column["kind"],
					"unit_of": attribute.name,
					"units": allowed_units(attribute.name),
				}
			)
	columns.extend(specification)
	columns.append({"key": ITEM_COLUMN[0], "label": ITEM_COLUMN[1], "kind": "item"})
	columns.extend(variant)
	columns.extend({"key": key, "label": label, "kind": "offer"} for key, label in OFFER_COLUMNS)
	return {
		"family": family.name,
		"family_name": family.get("family_name") or family.name,
		"columns": columns,
		"left_out": left_out,
	}


def _options(attribute):
	return [
		{"name": row.name, "code": row.option_code, "label": row.option_label or row.option_code}
		for row in frappe.get_all(
			"PIM Attribute Option",
			filters={"attribute": attribute, "enabled": 1},
			fields=["name", "option_code", "option_label", "sort_order"],
			order_by="sort_order asc, option_label asc",
		)
	]


# ---------------------------------------------------------------- check and import


@frappe.whitelist()
def check_sheet(product_family, file_url, change=0):
	"""What an import of this sheet would do. Saves nothing.

	With `change`, a product the PIM already has is also changed to what the sheet says
	(`services/product_changes.py`); without it, such a product is left as it is.
	"""
	return _start(product_family, file_url, save=False, change=cint(change))


@frappe.whitelist()
def import_sheet(product_family, file_url, change=0):
	"""Save every product of the sheet whose lines are all in order. The others are left out whole."""
	return _start(product_family, file_url, save=True, change=cint(change))


def _start(product_family, file_url, save, change=False):
	"""Do a short sheet at once. Hand a long one to the background worker and say where it stands."""
	rows = _sheet_rows(file_url)
	lines, problems = _read_lines(rows, sheet_layout(product_family))
	if problems or len(lines) <= LINES_AT_ONCE:
		return _run(product_family, rows, save=save, change=change)
	return long_sheets.start(product_family, file_url, save, len(lines), change=change)


def run_long_sheet(sheet_job, product_family, file_url, save, change=False):
	"""The background worker's part: the same check or import, one product settled after the other."""
	try:
		# Started: from here on the page is told how far the sheet is.
		long_sheets.progress(sheet_job, 0, 0)
		result = _run(
			product_family,
			_sheet_rows(file_url),
			save=save,
			each=lambda done, total: long_sheets.progress(sheet_job, done, total),
			change=change,
		)
	except Exception:
		if not frappe.flags.in_test:
			frappe.db.rollback()
		frappe.log_error(title="PIM: a long sheet stopped before the end")
		long_sheets.fail(sheet_job)
		return
	long_sheets.finish(sheet_job, result)


def _require_import_rights():
	for doctype in ("PIM Product Model", "PIM SKU", "PIM Sellable Offer"):
		if not frappe.has_permission(doctype, "create"):
			frappe.throw(
				_(
					"Your login may not import products. It has to be able to create products, items and offers. Ask a PIM Manager."
				),
				frappe.PermissionError,
			)


def _sheet_rows(file_url):
	"""The uploaded sheet as rows of cells. Only the person who uploaded it may read it here."""
	_require_import_rights()
	name = frappe.db.get_value("File", {"file_url": file_url, "owner": frappe.session.user}, "name")
	if not file_url or not name:
		frappe.throw(_("Upload the sheet first."), frappe.ValidationError)
	file_doc = frappe.get_doc("File", name)
	kind = (file_doc.file_name or file_url).rpartition(".")[2].lower()
	if kind not in SHEET_TYPES:
		frappe.throw(_("The sheet must be a CSV or an Excel (.xlsx) file."), frappe.ValidationError)
	content = file_doc.get_content()
	if kind == "xlsx":
		return sheet_files.rows_of(content)
	from frappe.utils.csvutils import read_csv_content

	return read_csv_content(content)


def _run(product_family, rows, save, each=None, change=False):
	"""Check or import the lines. `each` is given for a long sheet: it is told after every product."""
	_require_import_rights()
	layout = sheet_layout(product_family)
	lines, problems = _read_lines(rows, layout)
	result = {
		"saved": bool(save),
		"change": bool(change),
		"product_family": layout["family"],
		"problems": problems,
		"products": [],
		"counts": {"lines": len(lines)},
	}
	if problems:
		return _counted(result)
	products = _grouped(lines)
	# Where each ERPNext Item of this sheet was first used: an Item belongs to one product.
	layout = dict(layout, items_in_sheet={}, save=bool(save), change=bool(change))
	apart = each is not None
	if not apart:
		frappe.db.savepoint("pim_import_all")
	for number, group in enumerate(products, start=1):
		if apart:
			frappe.db.savepoint(APART)
		result["products"].append(_one_product(layout, group, number))
		if apart:
			_settle(save)
			each(number, len(products))
	if not save and not apart:
		# A check does the real work and then takes all of it back, PIM codes included.
		frappe.db.rollback(save_point="pim_import_all")
	if not save:
		_without_codes_of_a_check(result)
		# After everything of the check is taken back, so that the sheet's own products are not found.
		result["twins"] = _likely_twins(products, result["products"])
	frappe.clear_messages()
	return _counted(result)


def _likely_twins(groups, reports):
	"""For the check: the new products of the sheet that the PIM may have already (D73).

	``[{"line", "product_name", "looks_like": [twin, ...]}]``, a twin being a product that is there
	or one above it in the sheet (`twins.among`). Only what an import would make is looked at: a
	product that is found by its name gets its items added and is no second one, and a product with
	a mistake is left out until the sheet is corrected and checked again.
	"""
	rows = []
	for group, report in zip(groups, reports, strict=True):
		if report["existing"] or not report["ok"]:
			continue
		first = group["lines"][0]
		model = first["cells"].get("manufacturer_model")
		rows.append(
			{
				"line": first["line"],
				"product_name": group["name"],
				"brand": first["cells"].get("brand"),
				# "None" in that cell says that the product has no model number.
				"manufacturer_model": "" if _norm(model) in NONE_WORDS else model,
			}
		)
	try:
		found = twins.among(rows) if rows else {}
	except frappe.PermissionError:
		# Somebody who may add products and open none is shown none. The check is not held up.
		return []
	return [
		{"line": row["line"], "product_name": row["product_name"], "looks_like": found[row["line"]]}
		for row in rows
		if row["line"] in found
	]


def _without_codes_of_a_check(result):
	"""A check gives its PIM codes back, so its report does not show them.

	The code a new product, a made Item or a new pack got during the check is free again
	afterwards, and the import gives the next one, which need not be the same.
	"""
	for product in result["products"]:
		if not product["existing"]:
			product["product_code"] = ""
		for line in product["lines"]:
			if line.get("item_made"):
				line["item"] = ""
			if line.get("new_offer"):
				line["store_sku"] = ""


APART = "pim_import_apart"


def _settle(save):
	"""In a long sheet each product is settled on its own: saved for good, or taken back.

	One transaction over the whole of a long sheet would hold the counter of the PIM codes
	for minutes, and nobody else could save a new item meanwhile. The products of a sheet do
	not depend on each other: each is found by its own name, and an ERPNext Item used twice
	in the sheet is caught from the sheet itself.
	"""
	if frappe.flags.in_test:
		# A test runs inside one transaction that is undone at its end.
		if not save:
			frappe.db.rollback(save_point=APART)
		return
	if save:
		frappe.db.commit()
	else:
		frappe.db.rollback()


def _counted(result):
	products = result["products"]
	good = [product for product in products if product["ok"]]
	result["counts"].update(
		{
			"products": len(products),
			"products_in_order": len(good),
			"products_with_problems": len(products) - len(good),
			"new_products": sum(1 for product in good if not product["existing"]),
			"changed_products": sum(1 for product in good if product.get("changes")),
			"items": sum(product["new_items"] for product in good),
			"offers": sum(product["new_offers"] for product in good),
		}
	)
	result["ok"] = not result["problems"] and all(product["ok"] for product in products)
	return result


# ---------------------------------------------------------------- reading the sheet


def _norm(text):
	return " ".join(cstr(text).strip().lower().split())


def _cell(value):
	if value is None:
		return ""
	if isinstance(value, float) and value == int(value):
		return str(int(value))
	if isinstance(value, float):
		# Python writes a very small number as 1e-05, which nobody would type.
		return cstr(value) if "e" not in cstr(value) else f"{value:.9f}"
	return cstr(value).strip()


def _read_lines(rows, layout):
	rows = [list(row) for row in rows or [] if any(_cell(cell) for cell in row)]
	if not rows:
		return [], [_("The sheet is empty. Fill at least one line under the headings.")]
	by_label = {_norm(column["label"]): column for column in layout["columns"]}
	positions, unknown = {}, []
	for index, heading in enumerate(rows[0]):
		heading = _cell(heading)
		if not heading:
			continue
		column = by_label.get(_norm(heading))
		if not column:
			unknown.append(heading)
		elif column["key"] in positions:
			return [], [
				_("The heading {0} is in the sheet twice. Remove one of the two columns.").format(heading)
			]
		else:
			positions[column["key"]] = index
	problems = []
	if unknown:
		problems.append(
			_(
				"These headings are not in the sheet for {0}: {1}. Download the sheet for this family again and copy your lines into it."
			).format(layout["family_name"], ", ".join(unknown))
		)
	if "product_name" not in positions:
		problems.append(
			_(
				"The sheet has no Product name column. Download the sheet for this family and use its headings."
			)
		)
	body = rows[1:]
	if not body:
		problems.append(_("The sheet has headings and no lines. Add one line for each way an item is sold."))
	if len(body) > MAX_LINES:
		problems.append(
			_("The sheet has {0} lines. Import at most {1} at a time.").format(len(body), MAX_LINES)
		)
	if problems:
		return [], problems
	lines = []
	for offset, row in enumerate(body, start=2):
		cells = {key: _cell(row[index]) if index < len(row) else "" for key, index in positions.items()}
		lines.append({"line": offset, "cells": cells})
	return lines, []


def _grouped(lines):
	"""Lines of one product, in the order of the sheet. An empty name means: the product above.

	Lines belong together by their Product name. A sheet that still carries a Product code
	column groups by that code where it is filled.
	"""
	groups, by_key, current = [], {}, None
	for line in lines:
		cells = line["cells"]
		name, code = cells.get("product_name", ""), cells.get("product_code", "")
		if not name and not code:
			if current is None:
				current = {"code": "", "name": "", "lines": []}
				groups.append(current)
			current["lines"].append(line)
			continue
		key = ("code", code) if code else ("name", _norm(name))
		current = by_key.get(key)
		if current is None:
			current = {"code": code, "name": name, "lines": []}
			by_key[key] = current
			groups.append(current)
		elif name and not current["name"]:
			current["name"] = name
		current["lines"].append(line)
	return groups


# ---------------------------------------------------------------- one product


def _one_product(layout, group, number):
	point = f"pim_import_product_{number}"
	frappe.db.savepoint(point)
	report = {
		"product_code": group["code"],
		"product_name": group["name"],
		"ok": True,
		"existing": False,
		"message": "",
		"changes": [],
		"new_items": 0,
		"new_offers": 0,
		"lines": [],
	}
	try:
		with said_by(SHEET):
			product = _product(layout, group, report)
	except ROW_ERRORS as exc:
		frappe.db.rollback(save_point=point)
		frappe.clear_messages()
		report["ok"] = False
		report["message"] = _plain(exc)
		report["lines"] = [{"line": line["line"], "ok": False, "message": ""} for line in group["lines"]]
		return report

	skus = {}
	for index, line in enumerate(group["lines"], start=1):
		line_point = f"pim_import_line_{number}_{index}"
		frappe.db.savepoint(line_point)
		try:
			with said_by(SHEET):
				report["lines"].append(_one_line(layout, product, line, skus, report))
		except ROW_ERRORS as exc:
			frappe.db.rollback(save_point=line_point)
			frappe.clear_messages()
			report["ok"] = False
			report["lines"].append({"line": line["line"], "ok": False, "message": _plain(exc)})
	if not report["ok"]:
		# One bad line leaves the whole product out, so a product is never half there.
		frappe.db.rollback(save_point=point)
		report["new_items"] = report["new_offers"] = 0
		report["changes"] = []
		report["message"] = _("Left out. Correct the lines marked below, then check the sheet again.")
		for line in report["lines"]:
			if line["ok"]:
				line["message"] = _("This line has no problem. It waits for the other lines of this product.")
	return report


def _existing_product(code, name, family):
	"""The product a group of lines means: by its code where the sheet gives one, else by its name.

	A product of this family with that name comes first. One with the same name in another
	family is still returned, so that a sheet for the wrong family is stopped and not doubled.
	"""
	fields = ["name", "product_name", "product_family"]
	if code:
		return frappe.db.get_value("PIM Product Model", code, fields, as_dict=True)
	rows = frappe.get_all(
		"PIM Product Model",
		filters={"product_name": name},
		fields=fields,
		order_by="creation asc",
	)
	for row in rows:
		if row.product_family == family:
			return row
	return rows[0] if rows else None


def _product(layout, group, report):
	code, name = group["code"], group["name"]
	if not code and not name:
		frappe.throw(
			_(
				"The first line of the sheet has no Product name. Every product needs its name on its first line."
			),
			frappe.ValidationError,
		)
	first = group["lines"][0]["cells"]
	existing = _existing_product(code, name, layout["family"])
	if existing:
		shown = name or existing.product_name or code
		if existing.product_family != layout["family"]:
			frappe.throw(
				_(
					"Product {0} already exists in the family {1}. This sheet is for {2}. Use the sheet for that family, or give this product another name."
				).format(shown, existing.product_family, layout["family_name"]),
				frappe.ValidationError,
			)
		if not frappe.has_permission("PIM Product Model", "read", doc=existing.name):
			frappe.throw(
				_("Your login may not open product {0}. Ask a PIM Manager if it should.").format(shown),
				frappe.PermissionError,
			)
		report["existing"] = True
		report["product_code"] = existing.name
		report["product_name"] = existing.product_name
		if not layout.get("change"):
			report["message"] = _(
				"Already in the PIM. Its own details are left as they are; items are added."
			)
			return existing
		from cetech_pim.services.product_changes import change_product

		report["changes"] = change_product(layout, existing, group)
		if not report["changes"]:
			report["message"] = _("Already in the PIM. The sheet changes none of its details.")
		elif layout.get("save"):
			report["message"] = _("Already in the PIM. Changed from the sheet:")
		else:
			report["message"] = _("Already in the PIM. The import would change:")
		return existing
	if not name:
		frappe.throw(
			_("Product {0} is new and has no Product name. Give its name on its first line.").format(code),
			frappe.ValidationError,
		)

	model = cstr(first.get("manufacturer_model"))
	no_model = _norm(model) in NONE_WORDS
	doc = frappe.get_doc(
		{
			"doctype": "PIM Product Model",
			"product_model_code": code or None,
			"product_name": name,
			"product_family": layout["family"],
			"brand": first.get("brand") or None,
			"manufacturer_model": "" if no_model else model,
			"no_manufacturer_model": 1 if no_model else 0,
			"lifecycle_status": "Draft",
			"enabled": 1,
			"primary_category": _category(first.get("category")),
			"attribute_values": _value_rows(layout, group["lines"], "specification"),
		}
	).insert()
	report["product_code"] = doc.name
	title, short = first.get("title") or "", first.get("short_description") or ""
	if title or short:
		frappe.get_doc(
			{
				"doctype": "PIM Localized Content",
				"product_model": doc.name,
				"locale": primary_locale(),
				"title": title or name,
				"short_description": short,
			}
		).insert()
	return frappe._dict(name=doc.name, product_name=doc.product_name, product_family=doc.product_family)


def _category(value):
	value = cstr(value).strip()
	if not value:
		return None
	# By its own code, as the record has it: the database finds PAINT for paint, and the code
	# as typed would then read as a change of category on every sheet (seen on 25 Nov 2026).
	held = frappe.db.get_value("PIM Category", value, "name")
	if held:
		return held
	matches = frappe.get_all("PIM Category", filters={"category_name": value}, pluck="name", limit=2)
	if len(matches) == 1:
		return matches[0]
	if matches:
		frappe.throw(
			_("More than one category is called {0}. Give its code instead.").format(value),
			frappe.ValidationError,
		)
	frappe.throw(
		_(
			"There is no category {0}. Give a category's code or its exact name, or leave Category empty."
		).format(value),
		frappe.ValidationError,
	)


def _value_rows(layout, lines, kind):
	"""Typed value rows for the columns of one kind, read from the first line that fills each."""
	rows = []
	for column in layout["columns"]:
		if column["kind"] != kind or "attribute" not in column:
			continue
		value, unit = "", ""
		for line in lines:
			cells = line["cells"]
			found = cells.get(column["key"], "")
			if not found:
				continue
			if value and found != value:
				frappe.throw(
					_(
						"Line {0} gives {1} as {2}, but an earlier line of the same product gives {3}. A product has one value: use the same on every line, or leave the other lines empty."
					).format(line["line"], column["label"], found, value),
					frappe.ValidationError,
				)
			if not value:
				value, unit = found, cells.get(f"u:{column['attribute']}", "")
		for typed in _typed_rows(column, value, unit):
			rows.append({"attribute": column["attribute"], **typed})
	return rows


def _typed_rows(column, value, unit=""):
	"""The value rows of one cell: one, or one for each choice of a several-choices cell."""
	if value == "":
		return []
	if column["data_type"] != "Multi Select":
		typed = _typed(column, value, unit)
		return [typed] if typed else []
	rows, seen = [], set()
	for part in value.split(CHOICE_SEPARATOR):
		part = part.strip()
		if not part:
			continue
		name = _option_name(column, part)
		if name not in seen:
			seen.add(name)
			rows.append({"value_option": name})
	return rows


def _option_name(column, value):
	wanted = _norm(value)
	for option in column["options"]:
		if wanted in (_norm(option["label"]), _norm(option["code"]), _norm(option["name"])):
			return option["name"]
	frappe.throw(
		_("{0}: {1} is not one of the choices ({2}).").format(
			column["label"], value, ", ".join(column["choices"])
		),
		frappe.ValidationError,
	)


def _typed(column, value, unit=""):
	if value == "":
		return None
	kind, label = column["data_type"], column["label"]
	if kind == "Select":
		return {"value_option": _option_name(column, value)}
	if kind == "Long Text":
		return {"value_long_text": value}
	if kind == "URL":
		from frappe.utils import validate_url

		if not validate_url(value, throw=False, valid_schemes=("http", "https")):
			frappe.throw(
				_("{0}: {1} is not a web address. Write it in full, starting with https://.").format(
					label, value
				),
				frappe.ValidationError,
			)
		return {"value_url": value}
	if kind == "Date":
		return {"value_date": _date(value, label)}
	if kind == "Link":
		return {
			"value_link_doctype": column["link_doctype"],
			"value_link_name": _linked_record(column, value),
		}
	if kind == "Boolean":
		if _norm(value) in YES_WORDS:
			return {"value_boolean": 1}
		if _norm(value) in NO_WORDS:
			return {"value_boolean": 0}
		frappe.throw(_("{0}: write yes or no, not {1}.").format(label, value), frappe.ValidationError)
	if kind == "Text":
		return {"value_text": value}
	number = read_detail(column["attribute"], value, _unit(unit), label)
	if kind == "Integer":
		if number != int(number):
			frappe.throw(
				_("{0}: {1} is not a whole number. Write a number such as 4.").format(label, value),
				frappe.ValidationError,
			)
		return {"value_integer": int(number)}
	if kind == "Decimal":
		return {"value_decimal": number}
	return {"measurement_value": number, "measurement_uom": _unit(unit)}


def _date(value, label):
	"""A date written year-month-day. An Excel date cell arrives so, with a midnight after it."""
	import datetime

	match = DATE_PATTERN.match(cstr(value).strip())
	try:
		if not match:
			raise ValueError
		return datetime.date(*(int(part) for part in match.groups())).isoformat()
	except ValueError:
		frappe.throw(
			_("{0}: {1} is not a date. Write it year-month-day, such as 2026-11-19.").format(label, value),
			frappe.ValidationError,
		)


def _linked_record(column, value):
	"""The record a cell names: by its own name, or by its title when exactly one has it."""
	doctype, label = column["link_doctype"], column["label"]
	name = frappe.db.get_value(doctype, value, "name")
	if name:
		return name
	title_field = frappe.get_meta(doctype).get_title_field()
	matches = []
	if title_field and title_field != "name":
		matches = frappe.get_all(doctype, filters={title_field: value}, pluck="name", limit=2)
	if len(matches) == 1:
		return matches[0]
	if matches:
		frappe.throw(
			_("{0}: more than one {1} is called {2}. Write its code instead.").format(
				label, _(doctype), value
			),
			frappe.ValidationError,
		)
	frappe.throw(
		_("{0}: there is no {1} called {2}. Write its name exactly as its own list shows it.").format(
			label, _(doctype), value
		),
		frappe.ValidationError,
	)


def _unit(value):
	"""A unit by its name, or by its short symbol when exactly one unit has it."""
	value = cstr(value).strip()
	if not value or frappe.db.exists("UOM", value):
		return value
	matches = frappe.get_all("UOM", filters={"symbol": value}, pluck="name", limit=2)
	return matches[0] if len(matches) == 1 else value


# ---------------------------------------------------------------- one line


def _one_line(layout, product, line, skus, report):
	cells = line["cells"]
	item = cells.get("erp_item", "")
	out = {"line": line["line"], "ok": True, "item": item, "message": ""}
	if not item:
		filled = [
			column["label"]
			for column in layout["columns"]
			if column["kind"] in ("variant", "offer") and cells.get(column["key"])
		]
		if not filled:
			out["message"] = _("Product only: no item on this line.")
			return out
		if not may_make_items():
			frappe.throw(
				_(
					"This line fills {0} and has no ERPNext Item. Add the Item's code, or clear those cells."
				).format(", ".join(filled)),
				frappe.ValidationError,
			)
		sku = _item_without_code(layout, product, line, skus, report, out)
	else:
		sku = skus.get(item)
	if not sku:
		found = frappe.db.get_value(
			"PIM SKU",
			{"erp_item": item, "product_model": product.name, "enabled": 1},
			["name", "sku_code", "variant_label"],
			as_dict=True,
		)
		if found:
			sku = found
			out["message"] = _("Item already on this product ({0}).").format(found.sku_code)
		else:
			first = layout.setdefault("items_in_sheet", {}).setdefault(
				item, {"line": line["line"], "product": product.name, "product_name": product.product_name}
			)
			if first["product"] != product.name:
				# Said here, in the sheet's own words. The form's message would name an item
				# by a code that a check gives back.
				frappe.throw(
					_(
						"ERPNext Item {0} is on line {1} of this sheet too, under the product {2}. An Item belongs to one product: correct one of the two lines."
					).format(item, first["line"], first["product_name"]),
					frappe.ValidationError,
				)
			sku = frappe.get_doc(
				{
					"doctype": "PIM SKU",
					"product_model": product.name,
					"erp_item": item,
					"enabled": 1,
					"variant_values": _value_rows(layout, [line], "variant"),
				}
			).insert()
			report["new_items"] += 1
			out["new_item"] = True
		skus[item] = sku
	out["variant_label"] = sku.variant_label or ""

	label = cells.get("offer_label", "")
	if not label:
		if cells.get("quantity") or cells.get("pack_unit"):
			frappe.throw(
				_(
					"This line gives a quantity or pack unit and no Offer name. Add an Offer name, or clear them."
				),
				frappe.ValidationError,
			)
		return out
	quantity = read_number(cells.get("quantity") or "1", _("Quantity"))
	pack_unit = _pack_unit(cells.get("pack_unit", ""))
	same = find_enabled_offer_for_pack(sku.name, {"quantity": quantity, "pack_unit": pack_unit})
	if same:
		out["message"] = _("This pack is already offered ({0}).").format(same.store_sku or same.display_label)
		out["store_sku"] = same.store_sku
		return out
	offer = frappe.get_doc(
		{
			"doctype": "PIM Sellable Offer",
			"display_label": label,
			"sku": sku.name,
			"quantity": quantity,
			"pack_unit": pack_unit or None,
			"enabled": 1,
		}
	).insert()
	report["new_offers"] += 1
	out["new_offer"] = True
	out["store_sku"] = offer.store_sku
	return out


def _item_without_code(layout, product, line, skus, report, out):
	"""The item a line without an ERPNext Item means, made when the product has none like it.

	Lines of one product with the same variant values are one item: the first makes it (and
	the PIM makes its ERPNext Item, `services/items.py`), the others add their offers to it.
	An item the product already has with those values is used as it is.
	"""
	from cetech_pim.services.items import unit_for_new_item
	from cetech_pim.services.variants import variant_key_for

	rows = _value_rows(layout, [line], "variant")
	doc = frappe.get_doc(
		{
			"doctype": "PIM SKU",
			"product_model": product.name,
			"erp_item": None,
			"stock_uom": unit_for_new_item(),
			"enabled": 1,
			"variant_values": rows,
		}
	)
	key = ("made", variant_key_for(doc) if rows else None)
	if key in skus:
		return skus[key]
	found = _item_on_product(product, key[1])
	if found:
		out["message"] = _("Item already on this product ({0}).").format(found.sku_code)
		skus[key] = found
		return found
	doc.insert()
	report["new_items"] += 1
	out["new_item"] = True
	out["item"] = doc.erp_item
	out["item_made"] = True
	skus[key] = doc
	return doc


def _item_on_product(product, variant_key):
	fields = ["name", "sku_code", "variant_label"]
	if variant_key:
		return frappe.db.get_value(
			"PIM SKU", {"product_model": product.name, "variant_key": variant_key}, fields, as_dict=True
		)
	# No variant values on the line: it can only mean the one item of a product that has one.
	items = frappe.get_all(
		"PIM SKU", filters={"product_model": product.name, "enabled": 1}, fields=fields, limit=2
	)
	if len(items) > 1:
		frappe.throw(
			_(
				"This product has several items and this line does not say which one. Fill the columns its items differ by, or write the item's ERPNext Item."
			),
			frappe.ValidationError,
		)
	return items[0] if items else None


def _pack_unit(value):
	value = cstr(value).strip()
	if not value:
		return ""
	for name in PACK_UNITS:
		if _norm(name) == _norm(value):
			return name
	frappe.throw(
		_("Pack unit {0} is not one of: {1}.").format(value, ", ".join(PACK_UNITS)),
		frappe.ValidationError,
	)


def _plain(exc):
	return " ".join(strip_html(str(exc)).split())
