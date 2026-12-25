# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Locale identity for PIM content.

A locale is a Frappe Language, not a sales channel. en-GH is the V1 primary
and the only required locale until PIM Settings lists more. Optional
translations may exist without affecting completeness.

French (`fr`) is the PIM's second language (Frank, 28 Nov 2026: "French beside Ghana
English"). It is offered, not required: product text in French is written, reviewed and
approved as English is, a listing can be in French, and names of specifications, choices,
units and offers can have a French name (`services/name_translations.py`). English stays the
only language every product must have.
"""

import frappe
from frappe import _

from cetech_pim.services.read_once import once

PRIMARY_LOCALE = "en-GH"
PRIMARY_LOCALE_NAME = "English (Ghana)"
FRENCH = "fr"
FRENCH_NAME = "Français"
# Languages of the PIM besides the required ones: offered for text, listings and names.
OFFERED_LOCALES = (FRENCH,)
FRENCH_DONE_KEY = "cetech_pim_french_enabled"


def ensure_french_language():
	"""Make French a language the PIM can use: Frappe's Language `fr`, there and switched on.

	Frappe ships `fr` switched on; a site where it is missing gets it. Where it was switched off,
	it is switched on once and that is remembered, so a System Manager who switches it off later
	on purpose is not overruled at the next migrate. Returns True when it changed anything.
	"""
	if not frappe.db.exists("DocType", "Language"):
		return False
	if not frappe.db.exists("Language", FRENCH):
		frappe.get_doc(
			{"doctype": "Language", "language_code": FRENCH, "language_name": FRENCH_NAME, "enabled": 1}
		).insert(ignore_permissions=True)
		frappe.db.set_default(FRENCH_DONE_KEY, "1")
		return True
	if frappe.db.get_default(FRENCH_DONE_KEY):
		return False
	frappe.db.set_default(FRENCH_DONE_KEY, "1")
	if int(frappe.db.get_value("Language", FRENCH, "enabled") or 0):
		return False
	language = frappe.get_doc("Language", FRENCH)
	language.enabled = 1
	language.save(ignore_permissions=True)
	return True


def pim_locales():
	"""The PIM's languages: the required ones first, then the offered ones (French)."""
	ordered = []
	for locale in (*required_locales(), *OFFERED_LOCALES):
		if locale and locale not in ordered:
			ordered.append(locale)
	return tuple(ordered)


def ensure_primary_language():
	if not frappe.db.exists("DocType", "Language"):
		return
	if frappe.db.exists("Language", PRIMARY_LOCALE):
		return
	frappe.get_doc(
		{
			"doctype": "Language",
			"language_code": PRIMARY_LOCALE,
			"language_name": PRIMARY_LOCALE_NAME,
			"enabled": 1,
		}
	).insert(ignore_permissions=True)


def ensure_pim_settings():
	"""Seed V1 settings once. Do not overwrite a locale an administrator changed.

	Frappe creates an empty single row when the DocType is synced, so existence
	alone is not proof that the primary locale was chosen.
	"""
	if not frappe.db.exists("DocType", "PIM Settings"):
		return
	ensure_primary_language()
	if frappe.db.get_single_value("PIM Settings", "primary_locale"):
		return
	if frappe.db.exists("PIM Settings", "PIM Settings"):
		doc = frappe.get_doc("PIM Settings")
	else:
		doc = frappe.new_doc("PIM Settings")
	doc.primary_locale = PRIMARY_LOCALE
	if not any(row.locale == PRIMARY_LOCALE for row in doc.required_locales or []):
		doc.append("required_locales", {"locale": PRIMARY_LOCALE})
	doc.save(ignore_permissions=True)


LOCALE_FIELDS = (("PIM Listing", "locale"), ("PIM Localized Content", "locale"))


def ensure_locale_defaults():
	"""A new listing and a new text start in the catalogue's main language.

	Frappe fills an empty Link to Language on a new form with the language of the person's
	own screen (`en`), which is not the catalogue's (`en-GH`). A listing saved that way is in
	a language that has no text. A default on the field itself comes before that (read in
	`frappe/public/js/frappe/model/create_new.js`), so this keeps one on each locale field,
	equal to PIM Settings' Primary Locale. It is a Property Setter, because the value is a
	setting of the site and not of the app. A language chosen by the person, or passed by a
	link that creates the record, is left as it is.

	Safe to run again. Called at install, at migrate, and when PIM Settings is saved.
	"""
	if not frappe.db.exists("DocType", "PIM Settings"):
		return
	primary = primary_locale()
	for doctype, fieldname in LOCALE_FIELDS:
		if not frappe.db.exists("DocType", doctype):
			continue
		current = frappe.db.get_value(
			"Property Setter",
			{"doc_type": doctype, "field_name": fieldname, "property": "default"},
			"value",
		)
		if current == primary:
			continue
		frappe.make_property_setter(
			{
				"doctype": doctype,
				"doctype_or_field": "DocField",
				"fieldname": fieldname,
				"property": "default",
				"value": primary,
				"property_type": "Text",
			},
			validate_fields_for_doctype=False,
		)
		frappe.clear_cache(doctype=doctype)


def required_locales():
	"""Locales that participate in Content completeness.

	The list lives on PIM Settings so a later release can require French
	without a new content table. A missing settings row falls back to en-GH.
	"""
	return once(("required_locales",), _required_locales)


def _required_locales():
	if frappe.db.exists("DocType", "PIM Required Locale"):
		rows = frappe.get_all(
			"PIM Required Locale",
			filters={"parent": "PIM Settings", "parenttype": "PIM Settings"},
			pluck="locale",
			order_by="idx asc",
		)
		if rows:
			return tuple(row for row in rows if row)
	if frappe.db.exists("DocType", "PIM Settings"):
		primary = frappe.db.get_single_value("PIM Settings", "primary_locale")
		if primary:
			return (primary,)
	return (PRIMARY_LOCALE,)


def primary_locale():
	locales = required_locales()
	if frappe.db.exists("DocType", "PIM Settings"):
		primary = frappe.db.get_single_value("PIM Settings", "primary_locale")
		if primary:
			return primary
	return locales[0]


def validate_settings(doc):
	if not doc.primary_locale:
		frappe.throw(_("Choose the main language of the catalogue."), frappe.ValidationError)
	_assert_language(doc.primary_locale, newly_assigned=True)
	seen = set()
	for row in doc.required_locales or []:
		if not row.locale:
			frappe.throw(
				_("Choose a language on each row of Required Languages, or remove the empty row."),
				frappe.ValidationError,
			)
		if row.locale in seen:
			frappe.throw(
				_("{0} is in Required Languages twice. Remove one of the two rows.").format(row.locale),
				frappe.ValidationError,
			)
		seen.add(row.locale)
		_assert_language(row.locale, newly_assigned=True)
	if not seen:
		frappe.throw(_("Add at least one language to Required Languages."), frappe.ValidationError)
	if doc.primary_locale not in seen:
		frappe.throw(
			_(
				"The main language, {0}, must also be in Required Languages. Add it there, or choose another main language."
			).format(doc.primary_locale),
			frappe.ValidationError,
		)


def assert_assignable_locale(locale, *, newly_assigned):
	if not locale or not frappe.db.exists("Language", locale):
		frappe.throw(
			_("{0} is not a language this site knows. Choose one from the list.").format(locale),
			frappe.ValidationError,
		)
	_assert_language(locale, newly_assigned=newly_assigned)


def _assert_language(locale, *, newly_assigned):
	enabled = frappe.db.get_value("Language", locale, "enabled", cache=False)
	if enabled is None:
		frappe.throw(
			_("{0} is not a language this site knows. Choose one from the list.").format(locale),
			frappe.ValidationError,
		)
	if newly_assigned and not int(enabled or 0):
		frappe.throw(
			_(
				"The language {0} is switched off on this site, so it cannot be chosen. Choose another, or ask a System Manager to switch it on."
			).format(locale),
			frappe.ValidationError,
		)


def settings_locales_changed(previous, doc):
	if previous.primary_locale != doc.primary_locale:
		return True
	before = tuple(row.locale for row in previous.required_locales or [])
	after = tuple(row.locale for row in doc.required_locales or [])
	return before != after
