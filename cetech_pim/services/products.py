# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe
from frappe import _

from cetech_pim.services.attributes import CODE_PATTERN, validate_typed_value

LIFECYCLE_STATUSES = ("Draft", "Active", "Discontinued", "Archived")


def validate_product_model(doc):
	if not doc.product_model_code or not CODE_PATTERN.match(doc.product_model_code):
		frappe.throw(
			_(
				"Product Model Code must be small letters, digits and underscores, starting with a letter, such as gsb_18v_50."
			),
			frappe.ValidationError,
		)
	if doc.lifecycle_status not in LIFECYCLE_STATUSES:
		frappe.throw(
			_("Lifecycle Status must be one of: {0}.").format(", ".join(LIFECYCLE_STATUSES)),
			frappe.ValidationError,
		)
	if not doc.product_family:
		frappe.throw(_("Product Family is required."), frappe.ValidationError)
	if int(doc.get("no_manufacturer_model") or 0) and (doc.manufacturer_model or "").strip():
		frappe.throw(
			_(
				"This product has a manufacturer model, {0}, and is also ticked as having none. "
				"Clear the model or untick Has No Manufacturer Model."
			).format(doc.manufacturer_model),
			frappe.ValidationError,
		)

	family = frappe.get_doc("PIM Product Family", doc.product_family)
	_validate_family_is_assignable(doc, family)
	from cetech_pim.services.taxonomy import validate_classification

	validate_classification(doc)

	schema = {row.attribute: row for row in family.family_attributes or []}
	attributes = _load_attributes([row.attribute for row in doc.attribute_values or []])
	options = _load_options([row.value_option for row in doc.attribute_values or [] if row.value_option])
	previous_rows = _previous_value_rows(doc)

	seen_single = set()
	seen_multi = set()

	for row in doc.attribute_values or []:
		if not row.attribute:
			frappe.throw(_("Attribute is required on each product value."), frappe.ValidationError)
		if row.attribute not in schema:
			frappe.throw(
				_("Attribute {0} is not part of family {1}.").format(row.attribute, family.name),
				frappe.ValidationError,
			)
		attribute = attributes.get(row.attribute)
		if not attribute:
			frappe.throw(_("Attribute {0} does not exist.").format(row.attribute), frappe.ValidationError)

		previous = previous_rows.get(row.name)
		newly_assigned = previous is None or previous.attribute != row.attribute
		if newly_assigned and not attribute.enabled:
			frappe.throw(
				_("Attribute {0} is disabled and cannot be assigned to a new product value.").format(
					row.attribute
				),
				frappe.ValidationError,
			)

		if attribute.data_type == "Multi Select":
			key = (row.attribute, row.value_option)
			if key in seen_multi:
				frappe.throw(
					_("Option {0} is already selected for attribute {1}.").format(
						row.value_option, row.attribute
					),
					frappe.ValidationError,
				)
			seen_multi.add(key)
		else:
			if row.attribute in seen_single:
				frappe.throw(
					_("Attribute {0} can only have one value on a product model.").format(row.attribute),
					frappe.ValidationError,
				)
			seen_single.add(row.attribute)

		option = options.get(row.value_option) if row.value_option else None
		validate_typed_value(row, attribute, option=option, previous=previous)

	# A missing family-required attribute is incomplete, not invalid.
	# Completeness and quality record it. They must not reject this save.


def _validate_family_is_assignable(doc, family):
	previous = doc.get_doc_before_save()
	family_changed = doc.is_new() or (previous and previous.product_family != doc.product_family)
	if family_changed and not family.enabled:
		frappe.throw(
			_("Product Family {0} is disabled and cannot be assigned.").format(family.name),
			frappe.ValidationError,
		)


def _load_attributes(names):
	names = [name for name in names if name]
	if not names:
		return {}
	rows = frappe.get_all(
		"PIM Attribute",
		filters={"name": ["in", names]},
		fields=["name", "data_type", "enabled", "link_doctype"],
	)
	return {row.name: row for row in rows}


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


def _previous_value_rows(doc):
	previous = doc.get_doc_before_save()
	if not previous:
		return {}
	return {row.name: row for row in previous.attribute_values or []}
