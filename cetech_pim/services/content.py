# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Locale-aware product copy.

One PIM Localized Content row is one Product Model plus one Language. The
canonical product_name stays on the Product Model. A non-blank slug is unique
per locale through slug_key. A future sales-surface override can extend that
key; this phase does not store a surface.
"""

import re
import unicodedata

import frappe
from frappe import _

from cetech_pim.services.description_html import keep_short_pair, refuse_longer, tidy_long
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
	doc.slug_key = slug_key_for(doc.locale, doc.slug)
	_reject_duplicate_slug(doc)
	_validate_benefits(doc)
	_clean_search_keyword(doc)
	keep_short_pair(doc)
	tidy_long(doc)
	refuse_longer(doc)


SEARCH_KEYWORD_LENGTH = 100


def _clean_search_keyword(doc):
	"""One line of plain words (Frank's answers of 5 Dec 2026, section 2: a search keyword)."""
	text = " ".join(str(doc.get("search_keyword") or "").split())
	if len(text) > SEARCH_KEYWORD_LENGTH:
		frappe.throw(
			_(
				"The Search Keyword is {0} characters long. Keep it to {1}: the words a customer types."
			).format(len(text), SEARCH_KEYWORD_LENGTH),
			frappe.ValidationError,
		)
	doc.search_keyword = text or None


# The two stages in which someone is reading a product to pass it on.
IN_REVIEW_STATES = ("Ready for Review", "Reviewed")


def refuse_text_change_during_review(doc, deleting=False):
	"""A product's text is not changed while the product waits for review or for approval.

	The product's own fields lock once it is sent for review; its text is a record of its
	own and did not. An Editor could change a title while the Reviewer was reading the
	product, or after it was marked reviewed, and the approval then covered words nobody
	had reviewed (the same gap as for pictures, seen in team 2's pilot on 24 Nov 2026).
	After approval nothing changes here: a change to the text still goes through and makes
	the approval out of date, as it always has, and the product is reviewed again.
	"""
	from cetech_pim.services.examples import REMOVAL_FLAG
	from cetech_pim.services.review import content_is_material, may_send_back, who_sends_back

	if doc.flags.get(REMOVAL_FLAG):
		return
	if not deleting and not content_is_material(doc):
		return
	products = {doc.product_model}
	previous = None if deleting else doc.get_doc_before_save()
	if previous and previous.product_model:
		products.add(previous.product_model)
	for product in products:
		if not product:
			continue
		state = frappe.db.get_value("PIM Product Model", product, "editorial_state") or "Draft"
		if state in IN_REVIEW_STATES:
			# Whoever may send it back at this stage is told to do it; everyone else whom to ask (W53).
			if may_send_back(state, product):
				message = _(
					"This product is at the stage {0}, so its text cannot be changed now: someone is reading it for review or approval. To change it, send the product back with Actions > Request Changes; once it is in Enrichment its text can be changed again."
				).format(_(state))
			else:
				message = _(
					"This product is at the stage {0}, so its text cannot be changed now: someone is reading it for review or approval. To change it, ask {1} to send the product back with Actions > Request Changes; once it is in Enrichment its text can be changed again."
				).format(_(state), who_sends_back(state))
			frappe.throw(message, frappe.ValidationError)


def normalize_slug(value):
	"""Return an ASCII web slug, or blank when the field was left empty.

	Latin accents are transliterated with Unicode NFKD. Pompe Électrique
	becomes pompe-electrique, Crème Blanche becomes creme-blanche, and
	Surface Pump 2" becomes surface-pump-2. Characters that do not decompose
	into ASCII are removed. The stored slug stays ASCII so a later public URL
	does not depend on percent-encoding. Normalization is idempotent: saving
	an existing slug again does not change it, and a title edit does not
	rebuild the slug.
	"""
	if value is None or not str(value).strip():
		return ""
	text = unicodedata.normalize("NFKD", str(value).strip().lower())
	text = "".join(character for character in text if not unicodedata.combining(character))
	text = text.replace("_", "-")
	text = re.sub(r"\s+", "-", text)
	text = re.sub(r"[^a-z0-9-]", "", text)
	text = re.sub(r"-{2,}", "-", text).strip("-")
	if not text or not SLUG_PATTERN.match(text):
		frappe.throw(
			_(
				"The web path must be small letters and digits joined by hyphens, such as silverine-surface-pump."
			),
			frappe.ValidationError,
		)
	return text


def slug_key_for(locale, slug):
	"""Identity for the unique index. Blank slugs return None, which MariaDB stores as NULL."""
	if not slug:
		return None
	return f"{locale}|{slug}"


def _reject_duplicate_locale(doc):
	existing = frappe.db.get_value(
		"PIM Localized Content",
		{"product_model": doc.product_model, "locale": doc.locale},
		"name",
	)
	if existing and existing != doc.name:
		frappe.throw(
			_(
				"This product already has text in the language {0}. Open that text and change it there; a product has one text for each language."
			).format(doc.locale),
			frappe.ValidationError,
		)


def _reject_duplicate_slug(doc):
	if not doc.slug_key:
		return
	existing = frappe.db.get_value(
		"PIM Localized Content",
		{"slug_key": doc.slug_key},
		"name",
	)
	if existing and existing != doc.name:
		frappe.throw(
			_(
				"The web path {0} is already used in the language {1}. Give this text another web path."
			).format(doc.slug, doc.locale),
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
