# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Change the details of a product the PIM already has, from the lines of a sheet.

The import (`services/product_import.py`) leaves a product it finds as it is and adds the
items of the sheet to it. With the box "Also change products that are already in the PIM"
ticked, it calls this for each such product. What a filled cell of the product's lines says
replaces what the PIM holds: Brand, Manufacturer model, Category, Title, Short description
and the product's specifications. An empty cell changes nothing, so a sheet can never clear
a value. The product's name is how it is found and is not changed, and neither are its items.

Everything is saved through the product's own record and its own text record, under the
signed-in person's rights. So every rule the server holds the form to holds here too: a
product that has been reviewed or approved is refused until it is reopened, and a change to
a product's text counts as a change to the product. One difference from the screen, seen on
20 Nov 2026: the form shows a draft product to a PIM Manager as read-only (Frappe's own lock
for the stage), while the server's rule lets a PIM Editor or a PIM Manager change it, so a
Manager's sheet does change a draft product.
"""

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt

from cetech_pim.services.locales import primary_locale


def change_product(layout, existing, group):
	"""Apply what the sheet says about one existing product. Returns what was changed.

	Each change is `{"label", "before", "after"}` in the words of the sheet, for the report.
	Nothing is saved where nothing differs.
	"""
	from cetech_pim.services.product_import import NONE_WORDS, _category, _norm, _value_rows

	first = group["lines"][0]["cells"]
	doc = frappe.get_doc("PIM Product Model", existing.name)
	changes = []

	brand = cstr(first.get("brand")).strip()
	if brand:
		# Written in other capitals it is still the same brand, by the name its record has.
		brand = frappe.db.get_value("Brand", brand, "name") or brand
	if brand and brand != cstr(doc.brand):
		changes.append(_change(_("Brand"), doc.brand, brand))
		doc.brand = brand

	model = cstr(first.get("manufacturer_model")).strip()
	if model:
		before = "none" if cint(doc.no_manufacturer_model) else cstr(doc.manufacturer_model)
		if _norm(model) in NONE_WORDS:
			if not cint(doc.no_manufacturer_model):
				changes.append(_change(_("Manufacturer model"), before, "none"))
				doc.manufacturer_model = ""
				doc.no_manufacturer_model = 1
		elif model != before:
			changes.append(_change(_("Manufacturer model"), before, model))
			doc.manufacturer_model = model
			doc.no_manufacturer_model = 0

	category = cstr(first.get("category")).strip()
	if category:
		wanted = _category(category)
		if wanted != doc.primary_category:
			changes.append(_change(_("Category"), _category_shown(doc.primary_category), category))
			doc.primary_category = wanted

	changes.extend(_specification_changes(layout, doc, _value_rows(layout, group["lines"], "specification")))

	if changes:
		if not frappe.has_permission("PIM Product Model", "write", doc=doc):
			frappe.throw(
				_("Your login may not change product {0}. Ask a PIM Manager if it should.").format(
					doc.product_name or doc.name
				),
				frappe.PermissionError,
			)
		doc.save()

	changes.extend(_text_changes(doc, first))
	return changes


def _change(label, before, after):
	return {"label": label, "before": cstr(before), "after": cstr(after)}


def _category_shown(code):
	if not code:
		return ""
	return frappe.db.get_value("PIM Category", code, "category_name") or code


# ---------------------------------------------------------------- specifications


def _specification_changes(layout, doc, rows):
	from cetech_pim.services.product_export import _option_labels

	wanted = {}
	for row in rows:
		wanted.setdefault(row["attribute"], []).append(row)
	if not wanted:
		return []
	columns = {
		column["attribute"]: column
		for column in layout["columns"]
		if column["kind"] == "specification" and "attribute" in column
	}
	option_labels = _option_labels(list(columns.values()))
	changes = []
	for attribute, new_rows in wanted.items():
		column = columns[attribute]
		held = [row for row in doc.get("attribute_values") or [] if row.attribute == attribute]
		kind = column["data_type"]
		if sorted(_held_value(kind, row) for row in held) == sorted(
			_held_value(kind, row) for row in new_rows
		):
			continue
		changes.append(
			_change(
				column["label"],
				_shown(kind, held, option_labels),
				_shown(kind, [frappe._dict(row) for row in new_rows], option_labels),
			)
		)
		for row in held:
			doc.remove(row)
		for row in new_rows:
			doc.append("attribute_values", row)
	return changes


def _held_value(kind, row):
	"""What one value row holds, in a form two rows can be compared by."""
	get = row.get
	if kind in ("Select", "Multi Select"):
		return cstr(get("value_option"))
	if kind == "Measurement":
		return f"{flt(get('measurement_value')):.9g} {cstr(get('measurement_uom'))}"
	if kind == "Boolean":
		return cstr(cint(get("value_boolean")))
	if kind == "Integer":
		return cstr(cint(get("value_integer")))
	if kind == "Decimal":
		return f"{flt(get('value_decimal')):.9g}"
	field = {
		"Text": "value_text",
		"Long Text": "value_long_text",
		"Date": "value_date",
		"URL": "value_url",
		"Link": "value_link_name",
	}.get(kind)
	return _text(get(field)) if field else ""


def _shown(kind, rows, option_labels):
	"""The value as the downloaded sheet writes it, with its unit."""
	from cetech_pim.services.product_export import _value_text

	if not rows:
		return ""
	text, unit = _value_text(kind, rows, option_labels)
	return f"{text} {unit}".strip()


# ---------------------------------------------------------------- title and short description


def _text_changes(doc, first):
	title = cstr(first.get("title")).strip()
	short = cstr(first.get("short_description")).strip()
	if not title and not short:
		return []
	locale = primary_locale()
	name = frappe.db.get_value("PIM Localized Content", {"product_model": doc.name, "locale": locale}, "name")
	if not name:
		_require_open_for_text(doc)
		frappe.get_doc(
			{
				"doctype": "PIM Localized Content",
				"product_model": doc.name,
				"locale": locale,
				"title": title or doc.product_name,
				"short_description": short,
			}
		).insert()
		changes = [_change(_("Title"), "", title or doc.product_name)]
		if short:
			changes.append(_change(_("Short description"), "", short))
		return changes
	text = frappe.get_doc("PIM Localized Content", name)
	changes = []
	if title and title != _text(text.title):
		changes.append(_change(_("Title"), _text(text.title), title))
		text.title = title
	if short and _text(short) != _text(text.short_description):
		changes.append(_change(_("Short description"), _text(text.short_description), short))
		text.short_description = short
	if changes:
		_require_open_for_text(doc)
		if not frappe.has_permission("PIM Localized Content", "write", doc=text):
			frappe.throw(
				_(
					"Your login may not change the text of product {0}. Ask a PIM Manager if it should."
				).format(doc.product_name or doc.name),
				frappe.PermissionError,
			)
		text.save()
	return changes


def _require_open_for_text(doc):
	"""A sheet changes a product's text only while the product is being worked on.

	The product's own details are refused by its record once it is reviewed or approved. Its
	text is a record of its own with no such lock, so a sheet that changed only a title went
	through and left an approved product with an approval that was out of date (found on 23 Nov
	2026 while the staff testing kit was written). The sheet's own promise is that such a
	product is left out until it is reopened, so the same refusal is given here.
	"""
	from cetech_pim.services.review import EDITABLE_STATES

	state = frappe.db.get_value("PIM Product Model", doc.name, "editorial_state") or "Draft"
	if state not in EDITABLE_STATES:
		frappe.throw(
			_("Reopen this record to Enrichment before changing reviewed information."),
			frappe.ValidationError,
		)


def _text(value):
	"""Text as a cell of a sheet holds it: no spaces around it, one kind of line end."""
	return cstr(value).replace("\r\n", "\n").strip()
