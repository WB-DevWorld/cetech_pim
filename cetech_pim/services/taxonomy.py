# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""PIM Category and PIM Application assignment.

A category answers what kind of product this is. An application answers what
it is used for. Neither is an ERPNext Item Group, a product family, or a
website channel. Disabling a term leaves existing assignments in place and
rejects new ones.
"""

import frappe
from frappe import _

from cetech_pim.services.attributes import CODE_PATTERN


def validate_category(doc):
	if not doc.category_code or not CODE_PATTERN.match(doc.category_code):
		frappe.throw(
			_(
				"Category Code must be small letters, digits and underscores, starting with a letter, such as surface_pumps."
			),
			frappe.ValidationError,
		)
	if not (doc.category_name or "").strip():
		frappe.throw(_("Category Name is required."), frappe.ValidationError)
	if doc.parent_pim_category and doc.parent_pim_category == doc.name:
		frappe.throw(_("A category cannot be its own parent."), frappe.ValidationError)
	if not doc.parent_pim_category:
		return
	parent = frappe.db.get_value(
		"PIM Category",
		doc.parent_pim_category,
		["name", "enabled", "is_group"],
		as_dict=True,
	)
	if not parent:
		frappe.throw(
			_("Parent Category {0} does not exist.").format(doc.parent_pim_category),
			frappe.ValidationError,
		)
	if not int(parent.is_group or 0):
		frappe.throw(
			_("Parent Category {0} must be a group before it can contain children.").format(parent.name),
			frappe.ValidationError,
		)
	previous = doc.get_doc_before_save()
	parent_changed = not previous or previous.parent_pim_category != doc.parent_pim_category
	if parent_changed and not int(parent.enabled or 0):
		frappe.throw(
			_("Parent Category {0} is disabled and cannot receive a new child.").format(parent.name),
			frappe.ValidationError,
		)


def validate_application(doc):
	if not doc.application_code or not CODE_PATTERN.match(doc.application_code):
		frappe.throw(
			_(
				"Application Code must be small letters, digits and underscores, starting with a letter, such as water_transfer."
			),
			frappe.ValidationError,
		)
	if not (doc.application_name or "").strip():
		frappe.throw(_("Application Name is required."), frappe.ValidationError)


def validate_classification(doc):
	"""Structural rules only. A missing primary category is incomplete, not invalid."""
	previous = doc.get_doc_before_save()
	previous_primary = previous.primary_category if previous else None
	previous_categories = _child_names(previous, "additional_categories", "category") if previous else set()
	previous_applications = _child_names(previous, "applications", "application") if previous else set()

	if doc.primary_category:
		_assert_category(
			doc.primary_category,
			newly_assigned=doc.is_new() or doc.primary_category != previous_primary,
		)

	seen = set()
	if doc.primary_category:
		seen.add(doc.primary_category)
	for row in doc.additional_categories or []:
		if not row.category:
			frappe.throw(_("Additional Category is required on each row."), frappe.ValidationError)
		if row.category in seen:
			frappe.throw(
				_("Category {0} is already assigned to this product.").format(row.category),
				frappe.ValidationError,
			)
		seen.add(row.category)
		_assert_category(row.category, newly_assigned=row.category not in previous_categories)

	seen_applications = set()
	for row in doc.applications or []:
		if not row.application:
			frappe.throw(_("Application is required on each row."), frappe.ValidationError)
		if row.application in seen_applications:
			frappe.throw(
				_("Application {0} is already assigned to this product.").format(row.application),
				frappe.ValidationError,
			)
		seen_applications.add(row.application)
		_assert_application(row.application, newly_assigned=row.application not in previous_applications)


def refresh_products_using_category(category):
	names = set(frappe.get_all("PIM Product Model", filters={"primary_category": category}, pluck="name"))
	names.update(
		frappe.get_all(
			"PIM Product Category",
			filters={"category": category, "parenttype": "PIM Product Model"},
			pluck="parent",
		)
	)
	_refresh_named(names)


def refresh_products_using_application(application):
	names = frappe.get_all(
		"PIM Product Application",
		filters={"application": application, "parenttype": "PIM Product Model"},
		pluck="parent",
	)
	_refresh_named(names)


def _refresh_named(names):
	from cetech_pim.services.health import refresh_product

	for name in sorted({name for name in names if name}):
		refresh_product(name, update_modified=False)


def _assert_category(name, *, newly_assigned):
	row = frappe.db.get_value(
		"PIM Category", name, ["name", "category_name", "enabled", "is_group"], as_dict=True
	)
	if not row:
		frappe.throw(_("PIM Category {0} does not exist.").format(name), frappe.ValidationError)
	if newly_assigned and not int(row.enabled or 0):
		frappe.throw(
			_("PIM Category {0} is disabled and cannot be newly assigned.").format(name),
			frappe.ValidationError,
		)
	# The same rule as for Google's list (D58). A product that already has a group keeps it.
	if newly_assigned and int(row.is_group or 0):
		frappe.throw(
			_("{0} is a group of categories. Choose one of the categories inside it.").format(
				row.category_name or name
			),
			frappe.ValidationError,
		)


def _assert_application(name, *, newly_assigned):
	row = frappe.db.get_value("PIM Application", name, ["name", "enabled"], as_dict=True)
	if not row:
		frappe.throw(_("PIM Application {0} does not exist.").format(name), frappe.ValidationError)
	if newly_assigned and not int(row.enabled or 0):
		frappe.throw(
			_("PIM Application {0} is disabled and cannot be newly assigned.").format(name),
			frappe.ValidationError,
		)


def _child_names(doc, table, fieldname):
	return {row.get(fieldname) for row in (doc.get(table) or []) if row.get(fieldname)}
