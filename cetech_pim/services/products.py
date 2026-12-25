# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import re

import frappe
from frappe import _

from cetech_pim.services.attributes import CODE_PATTERN, validate_typed_value
from cetech_pim.services.value_source import mark

LIFECYCLE_STATUSES = ("Draft", "Active", "Discontinued", "Archived")
PRODUCT_CODE_PREFIX = "PIM-PM-"
ISSUED_PRODUCT_CODE = re.compile(r"^PIM-PM-\d{5,}$")


def assign_product_code(doc):
	"""Give a new product its record code when none was sent: PIM-PM-00001 and up.

	Staff do not type it and do not need it: a product is known by its name. A code that is
	sent, as older sheets and scripts do, is kept.
	"""
	if (doc.product_model_code or "").strip():
		return
	from frappe.model.naming import getseries

	while True:
		code = f"{PRODUCT_CODE_PREFIX}{getseries(PRODUCT_CODE_PREFIX, 5)}"
		if not frappe.db.exists("PIM Product Model", code):
			doc.product_model_code = code
			return


def _refuse_a_second_product_of_the_same_name(doc):
	"""One product of a name in a family (team 1's pilot, 23 Nov 2026).

	Staff know a product by its name, and the sheet import finds a product by it. A second
	"High Visibility Safety Overall" in Protective Workwear was accepted, its items were then
	refused as belonging to "High Visibility Safety Overall", and the two could not be told apart.
	Asked only when a product is made or its name or family changes, so two that were made before
	this rule can each still be saved while one of them is cleared away.
	"""
	name = (doc.product_name or "").strip()
	if not name or not doc.product_family:
		return
	if not (doc.is_new() or doc.has_value_changed("product_name") or doc.has_value_changed("product_family")):
		return
	# The database compares names without regard to capitals.
	other = frappe.db.get_value(
		"PIM Product Model",
		{"product_name": name, "product_family": doc.product_family, "name": ["!=", doc.name or ""]},
		"name",
	)
	if other:
		family_name = frappe.db.get_value("PIM Product Family", doc.product_family, "family_name")
		frappe.throw(
			_(
				"There is already a product called {0} in the family {1} ({2}). Open that one and work "
				"on it, or give this product another name."
			).format(frappe.bold(name), family_name or doc.product_family, other),
			frappe.ValidationError,
		)


def validate_product_model(doc):
	code = doc.product_model_code or ""
	if not (CODE_PATTERN.match(code) or ISSUED_PRODUCT_CODE.match(code)):
		frappe.throw(
			_(
				"Product Model Code must be small letters, digits and underscores, starting with a "
				"letter. Leave it empty and the PIM gives one."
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

	_refuse_a_second_product_of_the_same_name(doc)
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
			frappe.throw(
				_(
					"A line under Attribute Values does not say which attribute it is for. Choose it, or remove the line."
				),
				frappe.ValidationError,
			)
		attribute = attributes.get(row.attribute)
		# What staff call it; the code only where the record is gone.
		label = (attribute.attribute_name if attribute else None) or row.attribute
		if row.attribute not in schema:
			frappe.throw(
				_(
					"{0} is not one of the attributes of the family {1}. Remove its line, or ask a PIM Manager to add it to the family."
				).format(label, family.get("family_name") or family.name),
				frappe.ValidationError,
			)
		if not attribute:
			frappe.throw(
				_("The attribute {0} does not exist any more. Remove its line.").format(row.attribute),
				frappe.ValidationError,
			)

		previous = previous_rows.get(row.name)
		newly_assigned = previous is None or previous.attribute != row.attribute
		if newly_assigned and not attribute.enabled:
			frappe.throw(
				_(
					"{0} is switched off, so it cannot be newly entered. Remove its line, or ask a PIM Manager to switch it on."
				).format(label),
				frappe.ValidationError,
			)

		if attribute.data_type == "Multi Select":
			key = (row.attribute, row.value_option)
			if key in seen_multi:
				chosen = options.get(row.value_option) if row.value_option else None
				frappe.throw(
					_("{0} is chosen twice for {1}. Remove one of the two lines.").format(
						(chosen.option_label if chosen else None) or row.value_option, label
					),
					frappe.ValidationError,
				)
			seen_multi.add(key)
		else:
			if row.attribute in seen_single:
				frappe.throw(
					_(
						"{0} is entered twice. A product has one value for it: remove one of the two lines."
					).format(label),
					frappe.ValidationError,
				)
			seen_single.add(row.attribute)

		option = options.get(row.value_option) if row.value_option else None
		validate_typed_value(row, attribute, option=option, previous=previous)
	mark(doc, "attribute_values")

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
		fields=["name", "attribute_name", "data_type", "enabled", "link_doctype"],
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
