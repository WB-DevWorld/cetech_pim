# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Locale-aware product copy.

One PIM Localized Content row is one Product Model plus one Language. The
canonical product_name stays on the Product Model. Slug uniqueness is
locale + slug. A future sales-surface override can extend that key; this
phase does not store a surface.
"""

import re

import frappe
from frappe import _

from cetech_pim.services.locales import assert_assignable_locale

SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_TAG_RE = re.compile(r"<[^>]+>")


def plain_text(value):
	if value is None:
		return ""
	text = _TAG_RE.sub(" ", str(value))
	return " ".join(text.replace("&nbsp;", " ").split())


def text_present(value):
	return bool(plain_text(value))


def validate_localized_content(doc):
	if not doc.product_model or not frappe.db.exists("PIM Product Model", doc.product_model):
		frappe.throw(_("Product Model is required."), frappe.ValidationError)
	previous = doc.get_doc_before_save()
	locale_changed = not previous or previous.locale != doc.locale
	assert_assignable_locale(doc.locale, newly_assigned=doc.is_new() or locale_changed)
	_reject_duplicate_locale(doc)
	doc.slug = normalize_slug(doc.slug)
	_reject_duplicate_slug(doc)
	_validate_benefits(doc)


def normalize_slug(value):
	"""Return a URL slug, or blank when the field was left empty.

	An entered value is normalized once on save. A later title edit does not
	rewrite a slug that is already stored. WooCommerce is not consulted.
	"""
	if value is None or not str(value).strip():
		return ""
	text = str(value).strip().lower()
	text = text.replace("_", "-")
	text = re.sub(r"\s+", "-", text)
	text = re.sub(r"[^a-z0-9-]", "", text)
	text = re.sub(r"-{2,}", "-", text).strip("-")
	if not text or not SLUG_PATTERN.match(text):
		frappe.throw(
			_("Slug must be a lowercase web path such as silverine-surface-pump."),
			frappe.ValidationError,
		)
	return text


def _reject_duplicate_locale(doc):
	existing = frappe.db.get_value(
		"PIM Localized Content",
		{"product_model": doc.product_model, "locale": doc.locale},
		"name",
	)
	if existing and existing != doc.name:
		frappe.throw(
			_("Product {0} already has content for locale {1}.").format(doc.product_model, doc.locale),
			frappe.ValidationError,
		)


def _reject_duplicate_slug(doc):
	if not doc.slug:
		return
	existing = frappe.db.get_value(
		"PIM Localized Content",
		{"locale": doc.locale, "slug": doc.slug},
		"name",
	)
	if existing and existing != doc.name:
		frappe.throw(
			_("Slug {0} is already used for locale {1}.").format(doc.slug, doc.locale),
			frappe.ValidationError,
		)


def _validate_benefits(doc):
	seen = set()
	for row in doc.benefits or []:
		if not text_present(row.benefit_text):
			frappe.throw(_("Benefit text is required."), frappe.ValidationError)
		sort_order = int(row.sort_order or 0)
		if sort_order < 0:
			frappe.throw(_("Benefit sort order cannot be negative."), frappe.ValidationError)
		row.sort_order = sort_order
		if sort_order in seen:
			frappe.throw(
				_("Benefit sort order {0} is already used.").format(sort_order),
				frappe.ValidationError,
			)
		seen.add(sort_order)


def load_localized_content(product_name, locales):
	if not product_name or not locales or not frappe.db.exists("DocType", "PIM Localized Content"):
		return {}
	rows = frappe.get_all(
		"PIM Localized Content",
		filters={"product_model": product_name, "locale": ["in", list(locales)]},
		fields=[
			"name",
			"locale",
			"title",
			"short_description",
			"long_description",
			"seo_title",
			"meta_description",
		],
	)
	return {row.locale: row for row in rows}
