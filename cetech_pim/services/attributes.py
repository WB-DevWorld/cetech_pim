# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import re

import frappe
from frappe import _
from frappe.utils import cint, cstr, validate_url

from cetech_pim.services.name_translations import name_in

CODE_PATTERN = re.compile(r"^[a-z][a-z0-9_]*$")
OPTION_CODE_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_]*$")

DATA_TYPES = (
	"Text",
	"Long Text",
	"Integer",
	"Decimal",
	"Boolean",
	"Date",
	"Select",
	"Multi Select",
	"Measurement",
	"Link",
	"URL",
)

SELECT_TYPES = frozenset({"Select", "Multi Select"})

# Only these columns may hold a value for the declared attribute type.
VALUE_FIELDS = {
	"Text": ("value_text",),
	"Long Text": ("value_long_text",),
	"Integer": ("value_integer",),
	"Decimal": ("value_decimal",),
	"Boolean": ("value_boolean",),
	"Date": ("value_date",),
	"Select": ("value_option",),
	"Multi Select": ("value_option",),
	"Measurement": ("measurement_value", "measurement_uom"),
	"Link": ("value_link_doctype", "value_link_name"),
	"URL": ("value_url",),
}

ALL_VALUE_FIELDS = (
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
)

NUMBER_FIELDS = {"Integer": "value_integer", "Decimal": "value_decimal"}

# Frappe numeric and check fields default to 0. That default is not a stored value
# when the column does not belong to the attribute type.
ZERO_DEFAULT_FIELDS = frozenset({"value_integer", "value_decimal", "value_boolean", "measurement_value"})


def validate_attribute_group(doc):
	_validate_code(doc.group_code, "Group Code")
	_validate_sort_order(doc.sort_order)


def specification_groups(attribute_codes, language=None):
	"""``{attribute code: {"code", "name", "order"} | None}``: the heading a specification stands under (D50).

	The name is in ``language`` where one is written, else in English. None for a code the PIM does
	not know, and while the group is switched off. Not in the sealed copy: it says where a shop shows
	a specification, not what the product is.
	"""
	found = {}
	for code in attribute_codes:
		name = frappe.db.get_value("PIM Attribute", {"attribute_code": code}, "attribute_group")
		group = name and frappe.db.get_value(
			"PIM Attribute Group",
			{"name": name, "enabled": 1},
			["name", "group_code", "group_name", "sort_order"],
			as_dict=True,
		)
		found[code] = (
			{
				"code": group.group_code,
				"name": name_in("PIM Attribute Group", group.name, language, english=group.group_name),
				"order": cint(group.sort_order),
			}
			if group
			else None
		)
	return found


def validate_attribute(doc):
	_validate_code(doc.attribute_code, "Attribute Code")
	if doc.data_type not in DATA_TYPES:
		frappe.throw(
			_("Data Type must be one of: {0}.").format(", ".join(DATA_TYPES)),
			frappe.ValidationError,
		)

	_validate_group_assignment(doc)
	_validate_type_configuration(doc)
	_validate_allowed_units(doc)
	_validate_type_change(doc)


def validate_attribute_option(doc):
	_validate_option_code(doc.option_code)
	_validate_sort_order(doc.sort_order)
	if not doc.attribute:
		frappe.throw(_("Attribute is required."), frappe.ValidationError)

	attribute = frappe.db.get_value("PIM Attribute", doc.attribute, ["data_type", "enabled"], as_dict=True)
	if not attribute:
		frappe.throw(_("Attribute {0} does not exist.").format(doc.attribute), frappe.ValidationError)
	if attribute.data_type not in SELECT_TYPES:
		frappe.throw(
			_("Options can only be added to Select or Multi Select attributes. {0} is {1}.").format(
				doc.attribute, attribute.data_type
			),
			frappe.ValidationError,
		)

	previous = doc.get_doc_before_save()
	if doc.is_new() and not attribute.enabled:
		frappe.throw(
			_("Attribute {0} is disabled and cannot receive new options.").format(doc.attribute),
			frappe.ValidationError,
		)
	if previous and previous.attribute != doc.attribute and not attribute.enabled:
		frappe.throw(
			_("Attribute {0} is disabled and cannot receive new options.").format(doc.attribute),
			frappe.ValidationError,
		)

	existing = frappe.db.get_value(
		"PIM Attribute Option",
		{"attribute": doc.attribute, "option_code": doc.option_code},
		"name",
	)
	# Autoname runs before validate, so a new row can already carry the existing name.
	if existing and (doc.is_new() or existing != doc.name):
		frappe.throw(
			_("Option code {0} already exists on attribute {1}.").format(doc.option_code, doc.attribute),
			frappe.ValidationError,
		)


def choice_named(attribute, text):
	"""The choice's record for what was given: the record's name, its code or its label."""
	wanted = cstr(text).strip()
	if not wanted or frappe.db.exists("PIM Attribute Option", {"name": wanted, "attribute": attribute}):
		return wanted
	for option in frappe.get_all(
		"PIM Attribute Option",
		filters={"attribute": attribute, "enabled": 1},
		fields=["name", "option_code", "option_label"],
		order_by="sort_order asc, creation asc",
	):
		if wanted.casefold() in (option.option_code, cstr(option.option_label).strip().casefold()):
			return option.name
	frappe.throw(
		_(
			"{0} is not one of the choices for {1}. Pick one from its list, or ask a PIM Manager to add it."
		).format(wanted, frappe.db.get_value("PIM Attribute", attribute, "attribute_name") or attribute),
		frappe.ValidationError,
	)


def validate_typed_value(row, attribute, option=None, previous=None):
	"""Validate one product attribute value row against its attribute definition."""
	data_type = attribute.data_type if not isinstance(attribute, dict) else attribute["data_type"]
	link_doctype = (
		attribute.link_doctype if not isinstance(attribute, dict) else attribute.get("link_doctype")
	)
	attribute_name = attribute.name if not isinstance(attribute, dict) else attribute["name"]
	# What staff call it. The messages below name the specification by this, not by its code.
	label = attribute.get("attribute_name") or attribute_name

	if data_type not in VALUE_FIELDS:
		frappe.throw(
			_("Attribute {0} has an invalid data type.").format(attribute_name), frappe.ValidationError
		)

	_reject_inactive_storage(row, data_type)
	if data_type == "Link":
		row.value_link_doctype = link_doctype

	if _still_unanswered(row, data_type, previous):
		# Saved before D62 and not touched since. It counts as missing (attribute_requirement_met), but
		# must not stop the product, or the nightly counting of every product, from being saved.
		row.display_value = previous.display_value
		return
	_assert_value_present(row, data_type, label)
	if data_type in SELECT_TYPES:
		_validate_option_assignment(row, attribute_name, option, previous, label)
	elif data_type == "Measurement":
		_validate_measurement(row, label, previous)
	elif data_type == "Link":
		_validate_link_value(row, label, link_doctype)
	elif data_type == "URL":
		_validate_url_value(row, label)

	row.display_value = _display_value(row, data_type, option)[:140]


def attribute_requirement_met(data_type, rows):
	"""Return whether rows already hold a real value for this attribute type.

	Integer 0, Decimal 0, and Boolean False are populated. A Check or numeric
	column defaults to 0, so the presence of a validated row is the signal for
	those types, except a number saved before D62 without anybody typing it.
	Other types need their own stored value, and Multi Select needs at least
	one option.
	"""
	if not rows or data_type not in VALUE_FIELDS:
		return False
	if data_type == "Boolean":
		return True
	if data_type in NUMBER_FIELDS:
		return any(
			row.get(NUMBER_FIELDS[data_type]) is not None
			and (row.get(NUMBER_FIELDS[data_type]) or not never_answered(row))
			for row in rows
		)
	if data_type == "Text":
		return any((row.get("value_text") or "").strip() for row in rows)
	if data_type == "Long Text":
		return any((row.get("value_long_text") or "").strip() for row in rows)
	if data_type == "Date":
		return any(row.get("value_date") for row in rows)
	if data_type == "Select":
		return any(row.get("value_option") for row in rows)
	if data_type == "Multi Select":
		return any(row.get("value_option") for row in rows)
	if data_type == "Measurement":
		return any(row.get("measurement_value") is not None and row.get("measurement_uom") for row in rows)
	if data_type == "Link":
		return any(row.get("value_link_name") for row in rows)
	if data_type == "URL":
		return any((row.get("value_url") or "").strip() for row in rows)
	return False


def never_answered(row):
	"""A number line saved before D62 with its box left empty: the PIM wrote None as its text."""
	return bool(row) and (row.get("display_value") or "").strip() == "None"


def format_number(value):
	"""A number as staff would write it: 4, 4.5, 0.25. No trailing zeros."""
	if value is None or value == "":
		return ""
	number = float(value)
	if number.is_integer():
		return str(int(number))
	return format(number, "f").rstrip("0").rstrip(".")


def unit_text(uom):
	"""How a unit reads next to a number: its ERPNext symbol when one is set, otherwise its name."""
	if not uom:
		return ""
	symbol = None
	if frappe.get_meta("UOM").has_field("symbol"):
		symbol = frappe.db.get_value("UOM", uom, "symbol", cache=True)
	return (symbol or "").strip() or str(uom)


def format_measurement(value, uom):
	"""A measurement as one piece of text, for example "4 L" or "66 Newton Meter"."""
	return f"{format_number(value)} {unit_text(uom)}".strip()


def inactive_field_is_blank(fieldname, value):
	if fieldname in ZERO_DEFAULT_FIELDS:
		return value in (None, 0, 0.0)
	return value in (None, "")


def _validate_code(code, label):
	if not code or not CODE_PATTERN.match(code):
		frappe.throw(
			_(
				"{0} must be small letters, digits and underscores, starting with a letter, such as voltage or flow_rate."
			).format(label),
			frappe.ValidationError,
		)


def _validate_option_code(code):
	if not code or not OPTION_CODE_PATTERN.match(code):
		frappe.throw(
			_("Option Code must be small letters, digits and underscores, such as red or 18v."),
			frappe.ValidationError,
		)


def _validate_sort_order(sort_order):
	if sort_order is not None and int(sort_order) < 0:
		frappe.throw(_("Sort Order cannot be negative."), frappe.ValidationError)


def _validate_group_assignment(doc):
	if not doc.attribute_group:
		frappe.throw(_("Attribute Group is required."), frappe.ValidationError)
	group = frappe.db.get_value("PIM Attribute Group", doc.attribute_group, ["enabled"], as_dict=True)
	if not group:
		frappe.throw(
			_("Attribute Group {0} does not exist.").format(doc.attribute_group),
			frappe.ValidationError,
		)
	previous = doc.get_doc_before_save()
	group_changed = doc.is_new() or (previous and previous.attribute_group != doc.attribute_group)
	if group_changed and not group.enabled:
		frappe.throw(
			_("Attribute Group {0} is disabled and cannot be assigned.").format(doc.attribute_group),
			frappe.ValidationError,
		)


def _validate_type_configuration(doc):
	if doc.data_type == "Link":
		if not doc.link_doctype:
			frappe.throw(
				_("Link attributes require a Link DocType."),
				frappe.ValidationError,
			)
		if not frappe.db.exists("DocType", doc.link_doctype):
			frappe.throw(
				_("Link DocType {0} does not exist.").format(doc.link_doctype),
				frappe.ValidationError,
			)
		return

	if doc.link_doctype:
		frappe.throw(
			_("Link DocType is only valid when Data Type is Link."),
			frappe.ValidationError,
		)


def _validate_type_change(doc):
	previous = doc.get_doc_before_save()
	if not previous:
		return
	if previous.data_type == doc.data_type and previous.link_doctype == doc.link_doctype:
		return
	if frappe.db.exists("PIM Product Attribute Value", {"attribute": doc.name}):
		frappe.throw(
			_("Cannot change the data type of {0} because product values already use it.").format(doc.name),
			frappe.ValidationError,
		)


def _reject_inactive_storage(row, data_type):
	active = set(VALUE_FIELDS[data_type])
	for fieldname in ALL_VALUE_FIELDS:
		if fieldname in active:
			continue
		value = row.get(fieldname)
		if inactive_field_is_blank(fieldname, value):
			if fieldname in ZERO_DEFAULT_FIELDS:
				row.set(fieldname, 0)
			else:
				row.set(fieldname, None)
			continue
		frappe.throw(
			_("Field {0} cannot store a value on a {1} attribute.").format(
				fieldname.replace("_", " ").title(), data_type
			),
			frappe.ValidationError,
		)


def _still_unanswered(row, data_type, previous):
	return (
		data_type in NUMBER_FIELDS
		and never_answered(previous)
		and row.get("attribute") == previous.get("attribute")
		and row.get(NUMBER_FIELDS[data_type]) == 0
	)


def _assert_value_present(row, data_type, label):
	missing = False
	if data_type == "Text":
		missing = not (row.value_text or "").strip()
	elif data_type == "Long Text":
		missing = not (row.value_long_text or "").strip()
	elif data_type == "Date":
		missing = not row.value_date
	elif data_type in SELECT_TYPES:
		missing = not row.value_option
	elif data_type == "Measurement":
		missing = row.measurement_value is None or not row.measurement_uom
	elif data_type == "Link":
		missing = not row.value_link_name
	elif data_type == "URL":
		missing = not (row.value_url or "").strip()
	elif data_type in NUMBER_FIELDS:
		# 0 that somebody typed is an answer. A box nobody touched arrives as None (D62).
		missing = row.get(NUMBER_FIELDS[data_type]) is None
	# Boolean has no empty state on the form: a box without a tick reads No.
	if missing and data_type == "Measurement":
		frappe.throw(
			_("{0} needs both a number and a unit. Enter them, or remove its line.").format(label),
			frappe.ValidationError,
		)
	if missing:
		frappe.throw(
			_("{0} has no value. Enter one, or remove its line.").format(label),
			frappe.ValidationError,
		)


def _validate_option_assignment(row, attribute_name, option, previous, label=None):
	label = label or attribute_name
	if not option:
		frappe.throw(
			_("The choice {0} is no longer there. Pick one from the list for {1}.").format(
				row.value_option, label
			),
			frappe.ValidationError,
		)
	option_attribute = option.attribute if not isinstance(option, dict) else option["attribute"]
	option_enabled = option.enabled if not isinstance(option, dict) else option["enabled"]
	if option_attribute != attribute_name and option_attribute != row.attribute:
		frappe.throw(
			_("{0} is not one of the choices for {1}. Pick one from its list.").format(
				_option_label(option, row.value_option), label
			),
			frappe.ValidationError,
		)
	previous_option = previous.value_option if previous else None
	if row.value_option != previous_option and not option_enabled:
		frappe.throw(
			_(
				"{0} is switched off as a choice for {1}, so it cannot be newly chosen. Pick another, or ask a PIM Manager to switch it on."
			).format(_option_label(option, row.value_option), label),
			frappe.ValidationError,
		)


def _option_label(option, fallback):
	found = option.get("option_label") if option else None
	return found or fallback


def allowed_units(attribute):
	"""The units a Measurement attribute accepts, in the order staff listed them. Empty means any."""
	if not attribute or not frappe.db.exists("DocType", "PIM Attribute Unit"):
		return []
	return frappe.get_all(
		"PIM Attribute Unit",
		filters={"parent": attribute, "parenttype": "PIM Attribute", "parentfield": "allowed_units"},
		pluck="uom",
		order_by="idx asc",
	)


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def unit_query(doctype, txt, searchfield, start, page_len, filters):
	"""Units offered in a measurement's unit box: the attribute's own list, or every enabled unit."""
	del doctype, searchfield
	if isinstance(filters, str):
		filters = frappe.parse_json(filters)
	attribute = (filters or {}).get("attribute") if isinstance(filters, dict) else None
	conditions = {"name": ["like", f"%{txt or ''}%"]}
	if frappe.get_meta("UOM").has_field("enabled"):
		conditions["enabled"] = 1
	limited = allowed_units(attribute) if attribute and frappe.has_permission("PIM Attribute", "read") else []
	if limited:
		rows = frappe.get_all("UOM", filters={**conditions, "name": ["in", limited]}, pluck="name")
		wanted = (txt or "").lower()
		return [[name] for name in limited if name in rows and wanted in name.lower()]
	return frappe.get_list(
		"UOM",
		filters=conditions,
		fields=["name"],
		order_by="name asc",
		limit_start=int(start or 0),
		limit_page_length=int(page_len or 20),
		as_list=True,
	)


def _validate_allowed_units(doc):
	rows = list(doc.get("allowed_units") or [])
	if not rows:
		return
	if doc.data_type != "Measurement":
		frappe.throw(
			_(
				"Allowed Units apply to a Measurement attribute only. {0} is {1}. Remove the units, or change the data type to Measurement."
			).format(doc.attribute_name or doc.attribute_code, doc.data_type),
			frappe.ValidationError,
		)
	seen = set()
	for row in rows:
		if not row.uom or not frappe.db.exists("UOM", row.uom):
			frappe.throw(
				_("Unit {0} does not exist in ERPNext. Choose a unit from the list.").format(row.uom),
				frappe.ValidationError,
			)
		if row.uom in seen:
			frappe.throw(_("Unit {0} is listed twice. Remove one.").format(row.uom), frappe.ValidationError)
		seen.add(row.uom)


def _validate_measurement(row, attribute_name, previous=None):
	if not frappe.db.exists("UOM", row.measurement_uom):
		frappe.throw(
			_("The unit {0} for {1} does not exist in ERPNext. Choose a unit from the list.").format(
				row.measurement_uom, attribute_name
			),
			frappe.ValidationError,
		)
	# A unit that was accepted when it was entered stays; the list is asked of a new or changed unit.
	if not previous or previous.get("measurement_uom") != row.measurement_uom:
		limited = allowed_units(row.attribute)
		if limited and row.measurement_uom not in limited:
			label = frappe.db.get_value("PIM Attribute", row.attribute, "attribute_name") or attribute_name
			frappe.throw(
				_(
					"{0} is given in {1}. {2} is not one of these units. "
					"If another unit is needed, ask a PIM Manager to add it to the attribute."
				).format(label, ", ".join(limited), row.measurement_uom),
				frappe.ValidationError,
			)
	meta = frappe.get_meta("UOM")
	if meta.has_field("enabled"):
		enabled = frappe.db.get_value("UOM", row.measurement_uom, "enabled")
		if not enabled:
			frappe.throw(
				_(
					"The unit {0} is switched off in ERPNext, so it cannot be used for {1}. Choose another unit."
				).format(row.measurement_uom, attribute_name),
				frappe.ValidationError,
			)


def _validate_link_value(row, attribute_name, link_doctype):
	if not link_doctype:
		frappe.throw(
			_(
				"{0} is set up to point at another record, but not at which kind. Ask a PIM Manager to complete it on the attribute."
			).format(attribute_name),
			frappe.ValidationError,
		)
	if row.value_link_doctype and row.value_link_doctype != link_doctype:
		frappe.throw(
			_("{0} takes a {1}. Pick one from its list.").format(attribute_name, link_doctype),
			frappe.ValidationError,
		)
	row.value_link_doctype = link_doctype
	if not frappe.db.exists(link_doctype, row.value_link_name):
		frappe.throw(
			_("{0} {1} does not exist. Pick one from the list for {2}.").format(
				link_doctype, row.value_link_name, attribute_name
			),
			frappe.ValidationError,
		)


def _validate_url_value(row, attribute_name):
	if not validate_url(row.value_url, throw=False):
		frappe.throw(
			_("{0}: {1} is not a web address. Write it in full, starting with https://.").format(
				attribute_name, row.value_url
			),
			frappe.ValidationError,
		)


def _display_value(row, data_type, option):
	if data_type == "Text":
		return row.value_text or ""
	if data_type == "Long Text":
		return row.value_long_text or ""
	if data_type == "Integer":
		return str(row.value_integer)
	if data_type == "Decimal":
		return str(row.value_decimal)
	if data_type == "Boolean":
		return "Yes" if row.value_boolean else "No"
	if data_type == "Date":
		return str(row.value_date or "")
	if data_type in SELECT_TYPES:
		if option:
			label = option.option_label if not isinstance(option, dict) else option.get("option_label")
			return label or row.value_option
		return row.value_option or ""
	if data_type == "Measurement":
		return format_measurement(row.measurement_value, row.measurement_uom)
	if data_type == "Link":
		return row.value_link_name or ""
	if data_type == "URL":
		return row.value_url or ""
	return ""
