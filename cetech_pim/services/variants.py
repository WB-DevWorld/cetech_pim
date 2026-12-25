# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Variant values on a PIM SKU.

A product family marks some attributes as variant dimensions, for example
Volume and Colour for paint. Those values differ from one item to the next,
so they are stored on each SKU, not on the product. The label staff see is
written from the values. Two enabled SKUs of one product cannot hold the same
combination: the application says so in plain words, and a unique fingerprint
column makes the database refuse it when two saves race.

Nothing here reads or writes an ERPNext Item.
"""

import hashlib

import frappe
from frappe import _

from cetech_pim.services.attributes import attribute_requirement_met, format_number, validate_typed_value
from cetech_pim.services.read_once import once
from cetech_pim.services.value_source import mark

VALUE_COLUMNS = (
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
	"value_link_doctype",
	"value_link_name",
	"value_url",
	"display_value",
)


def family_variant_dimensions(family_name):
	"""The family's variant dimensions, in the family's own order."""
	if not family_name:
		return []
	rows = frappe.get_all(
		"PIM Family Attribute",
		filters={"parent": family_name, "parenttype": "PIM Product Family", "variant_dimension": 1},
		fields=["attribute", "required", "sort_order", "idx"],
		order_by="sort_order asc, idx asc",
	)
	names = [row.attribute for row in rows if row.attribute]
	if not names:
		return []
	meta = {
		row.name: row
		for row in frappe.get_all(
			"PIM Attribute",
			filters={"name": ["in", names]},
			fields=["name", "attribute_name", "data_type", "enabled", "link_doctype"],
		)
	}
	dimensions = []
	for row in rows:
		attribute = meta.get(row.attribute)
		if not attribute:
			continue
		dimensions.append(
			frappe._dict(
				name=row.attribute,
				attribute=row.attribute,
				attribute_name=attribute.attribute_name or row.attribute,
				data_type=attribute.data_type,
				link_doctype=attribute.link_doctype,
				enabled=int(attribute.enabled or 0),
				required=int(row.required or 0),
			)
		)
	return dimensions


def product_variant_dimensions(product_model):
	if not product_model:
		return []
	return once(
		("variant_dimensions", product_model),
		lambda: family_variant_dimensions(
			frappe.db.get_value("PIM Product Model", product_model, "product_family")
		),
	)


def validate_variant_values(doc):
	"""Check the SKU's variant rows, write its label, and refuse a repeated combination."""
	dimensions = product_variant_dimensions(doc.product_model)
	by_name = {dimension.attribute: dimension for dimension in dimensions}
	rows = list(doc.get("variant_values") or [])
	previous = doc.get_doc_before_save()
	previous_rows = {row.name: row for row in (previous.get("variant_values") or [])} if previous else {}
	options = _load_options([row.value_option for row in rows if row.value_option])

	seen = set()
	for row in rows:
		if not row.attribute:
			frappe.throw(_("Choose the variant dimension on each variant row."), frappe.ValidationError)
		dimension = by_name.get(row.attribute)
		if not dimension:
			frappe.throw(
				_(
					"{0} is not a variant dimension of this product's family. Enter it on the product as a specification, or ask a PIM Manager to mark it as a variant dimension on the family."
				).format(_attribute_label(row.attribute)),
				frappe.ValidationError,
			)
		if dimension.data_type == "Multi Select":
			frappe.throw(
				_("{0} allows several values at once, so it cannot tell one item from another.").format(
					dimension.attribute_name
				),
				frappe.ValidationError,
			)
		if row.attribute in seen:
			frappe.throw(
				_("{0} is entered twice. An item has one value for each variant dimension.").format(
					dimension.attribute_name
				),
				frappe.ValidationError,
			)
		seen.add(row.attribute)
		before = previous_rows.get(row.name)
		if (before is None or before.attribute != row.attribute) and not dimension.enabled:
			frappe.throw(
				_("{0} is disabled and cannot be newly entered.").format(dimension.attribute_name),
				frappe.ValidationError,
			)
		option = options.get(row.value_option) if row.value_option else None
		validate_typed_value(row, dimension, option=option, previous=before)
	mark(doc, "variant_values")

	if rows:
		ordered = [row for dimension in dimensions for row in rows if row.attribute == dimension.attribute]
		label = " / ".join(row.display_value for row in ordered if row.display_value)
		doc.variant_label = label[:140] or None
	doc.variant_key = variant_key_for(doc, dimensions)
	_reject_repeated_combination(doc)


def variant_key_for(doc, dimensions=None):
	"""Fingerprint of the product and the SKU's values. None when disabled or without values."""
	rows = list(doc.get("variant_values") or [])
	if not rows or not int(doc.enabled or 0) or not doc.product_model:
		return None
	if dimensions is None:
		dimensions = product_variant_dimensions(doc.product_model)
	by_attribute = {row.attribute: row for row in rows}
	parts = [doc.product_model]
	for dimension in dimensions:
		row = by_attribute.get(dimension.attribute)
		parts.append(f"{dimension.attribute}={_canonical(row, dimension.data_type) if row else ''}")
	return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()


def variant_signature(doc):
	"""What a reviewer would see change: the dimension and its displayed value."""
	if not doc:
		return ()
	return tuple(
		sorted((row.attribute or "", row.display_value or "") for row in doc.get("variant_values") or [])
	)


def sku_variant_state(product_model):
	"""Enabled SKUs of a product and the variant rows each one holds.

	Returns ``(names, rows)`` where ``rows[sku][attribute]`` is a list of row
	dicts. Used by completeness, which must not load every SKU document.
	"""
	if not product_model or not frappe.db.exists("DocType", "PIM SKU"):
		return (), {}
	return once(("sku_variant_state", product_model), lambda: _sku_variant_state(product_model))


def _sku_variant_state(product_model):
	names = frappe.get_all(
		"PIM SKU", filters={"product_model": product_model, "enabled": 1}, pluck="name", order_by="name asc"
	)
	state = {name: {} for name in names}
	if names:
		for row in frappe.get_all(
			"PIM Product Attribute Value",
			filters={"parenttype": "PIM SKU", "parentfield": "variant_values", "parent": ["in", names]},
			fields=["parent", *VALUE_COLUMNS],
		):
			if row.attribute:
				state[row.parent].setdefault(row.attribute, []).append(row)
	return tuple(names), state


def skus_missing_dimension(dimension, names, state):
	"""Enabled SKUs that hold no real value for one variant dimension."""
	return [
		name
		for name in names
		if not attribute_requirement_met(
			dimension.data_type, state.get(name, {}).get(dimension.attribute, [])
		)
	]


@frappe.whitelist()
def read_variant_dimensions(product_model=None):
	"""The variant dimensions a SKU of this product should fill, for the SKU form."""
	if not product_model or not frappe.db.exists("PIM Product Model", product_model):
		return []
	if not frappe.has_permission("PIM Product Model", "read", doc=product_model):
		frappe.throw(
			_("Your login may not open this product. Ask a PIM Manager if it should."), frappe.PermissionError
		)
	return [
		{
			"attribute": dimension.attribute,
			"attribute_name": dimension.attribute_name,
			"data_type": dimension.data_type,
			"required": dimension.required,
			"enabled": dimension.enabled,
		}
		for dimension in product_variant_dimensions(product_model)
	]


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def variant_dimension_query(doctype, txt, searchfield, start, page_len, filters):
	"""Link query for a new variant row: only the family's enabled variant dimensions."""
	del doctype, searchfield
	filters = frappe._dict(filters or {})
	product_model = filters.get("product_model")
	if not product_model or not frappe.db.exists("PIM Product Model", product_model):
		return []
	if not frappe.has_permission("PIM Product Model", "read", doc=product_model):
		return []
	text = (txt or "").strip().casefold()
	rows = []
	for dimension in product_variant_dimensions(product_model):
		if not dimension.enabled or dimension.data_type == "Multi Select":
			continue
		if (
			text
			and text not in dimension.attribute.casefold()
			and text not in dimension.attribute_name.casefold()
		):
			continue
		rows.append([dimension.attribute, dimension.attribute_name, dimension.data_type])
	first = int(start or 0)
	return rows[first : first + int(page_len or 20)]


def _reject_repeated_combination(doc):
	if not doc.variant_key:
		return
	other = frappe.db.get_value(
		"PIM SKU",
		{"variant_key": doc.variant_key, "name": ["!=", doc.name or ""]},
		["name", "sku_code", "item_code"],
		as_dict=True,
	)
	if not other:
		return
	frappe.throw(
		repeated_combination_message(other.sku_code or other.name, other.item_code, doc.variant_label),
		frappe.ValidationError,
	)


def repeated_combination_message(other_code, other_item, label):
	"""The other item is named as staff see it: by its PIM code, and its ERPNext Item where that differs."""
	other = _("Item {0}").format(other_code)
	if other_item and other_item != other_code:
		other = _("Item {0} (ERPNext Item {1})").format(other_code, other_item)
	return _(
		"{0} of this product already has {1}. Two items of one product cannot have the same variant values. Change a value here, or ask a PIM Manager to add what tells the two apart, such as the maker's model number, as another variant dimension."
	).format(other, label or _("these values"))


def _canonical(row, data_type):
	"""One stable piece of text per value, so 4, 4.0 and "4" litres are the same combination."""
	if data_type == "Measurement":
		return f"{format_number(row.measurement_value)}|{row.measurement_uom or ''}"
	if data_type in ("Select", "Multi Select"):
		return str(row.value_option or "")
	if data_type == "Text":
		return " ".join(str(row.value_text or "").split()).casefold()
	if data_type == "Long Text":
		return " ".join(str(row.value_long_text or "").split()).casefold()
	if data_type == "Integer":
		return str(int(row.value_integer or 0))
	if data_type == "Decimal":
		return format_number(row.value_decimal or 0)
	if data_type == "Boolean":
		return "1" if int(row.value_boolean or 0) else "0"
	if data_type == "Date":
		return str(row.value_date or "")
	if data_type == "Link":
		return f"{row.value_link_doctype or ''}|{row.value_link_name or ''}"
	if data_type == "URL":
		return str(row.value_url or "").strip()
	return ""


def _attribute_label(attribute):
	return frappe.db.get_value("PIM Attribute", attribute, "attribute_name") or attribute


def _load_options(names):
	names = [name for name in names if name]
	if not names:
		return {}
	rows = frappe.get_all(
		"PIM Attribute Option",
		filters={"name": ["in", names]},
		fields=["name", "attribute", "enabled", "option_label", "option_code"],
	)
	return {row.name: row for row in rows}
