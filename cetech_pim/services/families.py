# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe
from frappe import _

from cetech_pim.services.attributes import CODE_PATTERN


def validate_family(doc):
	if not doc.family_code or not CODE_PATTERN.match(doc.family_code):
		frappe.throw(
			_(
				"Family Code must be small letters, digits and underscores, starting with a letter, such as water_pumps."
			),
			frappe.ValidationError,
		)

	seen = set()
	for row in doc.family_attributes or []:
		if not row.attribute:
			frappe.throw(_("Family Attribute requires an attribute."), frappe.ValidationError)
		if row.attribute in seen:
			frappe.throw(
				_("Attribute {0} is already on family {1}.").format(row.attribute, doc.family_code),
				frappe.ValidationError,
			)
		seen.add(row.attribute)
		if row.sort_order is not None and int(row.sort_order) < 0:
			frappe.throw(_("Sort Order cannot be negative."), frappe.ValidationError)

	if not seen:
		# Saving is allowed: a manager may create the family first and add attributes next.
		frappe.msgprint(
			_(
				"This family has no attributes yet. Products in it are not asked for any specification until you add some."
			),
			indicator="orange",
			alert=True,
		)
	_reject_newly_assigned_disabled_attributes(doc, seen)
	_reject_schema_removals_in_use(doc, seen)
	from cetech_pim.services.media import validate_family_media_requirements

	validate_family_media_requirements(doc)


def _reject_newly_assigned_disabled_attributes(doc, current_attributes):
	previous = doc.get_doc_before_save()
	previous_attributes = set()
	if previous:
		previous_attributes = {row.attribute for row in previous.family_attributes or []}

	new_attributes = current_attributes if doc.is_new() else current_attributes - previous_attributes
	if not new_attributes:
		return

	rows = frappe.get_all(
		"PIM Attribute",
		filters={"name": ["in", list(new_attributes)]},
		fields=["name", "enabled"],
	)
	enabled = {row.name: row.enabled for row in rows}
	for attribute in new_attributes:
		if attribute not in enabled:
			frappe.throw(_("Attribute {0} does not exist.").format(attribute), frappe.ValidationError)
		if not enabled[attribute]:
			frappe.throw(
				_("Attribute {0} is disabled and cannot be added to a family.").format(attribute),
				frappe.ValidationError,
			)


def family_health_inputs_changed(doc):
	"""Return whether required attributes changed for products in this family."""
	previous = doc.get_doc_before_save()
	if not previous:
		return False
	return _health_signature(doc) != _health_signature(previous)


def _health_signature(doc):
	from cetech_pim.services.media import family_media_signature

	attributes = tuple(
		sorted(
			(row.attribute, int(row.required or 0)) for row in (doc.family_attributes or []) if row.attribute
		)
	)
	return attributes, family_media_signature(doc)


def _reject_schema_removals_in_use(doc, current_attributes):
	previous = doc.get_doc_before_save()
	if not previous:
		return
	removed = {row.attribute for row in previous.family_attributes or []} - current_attributes
	if not removed:
		return

	for attribute in removed:
		in_use = frappe.db.sql(
			"""
			SELECT pav.name
			FROM `tabPIM Product Attribute Value` pav
			INNER JOIN `tabPIM Product Model` pm ON pm.name = pav.parent
			WHERE pav.parenttype = 'PIM Product Model'
				AND pav.attribute = %s
				AND pm.product_family = %s
			LIMIT 1
			""",
			(attribute, doc.name),
		)
		if in_use:
			frappe.throw(
				_(
					"Cannot remove attribute {0} from family {1} because a product model still stores a value for it."
				).format(attribute, doc.name),
				frappe.ValidationError,
			)
