# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Words for one place or shop, suggested by the AI for many products in one press (D60).

The same suggestion as on one product's page (`local_text.suggest`), started from the product list
as one run with one cost and one log. Nothing is filled in: each suggestion waits on My Work of the
person who asked, who uses it or leaves it out on the product's page.
"""

import json

import frappe
from frappe import _
from frappe.utils import cstr

from cetech_pim.services import local_text, places, simple
from cetech_pim.services.ai import proposals
from cetech_pim.services.ai.settings import load_settings, require_may_start_runs
from cetech_pim.services.content import text_present
from cetech_pim.services.locales import pim_locales

# In one press. Each suggestion has to be read by a person afterwards.
MOST = 50


@frappe.whitelist()
def offer():
	"""What the window asks: the places with their languages, and the shops."""
	_require()
	if not load_settings().enabled:
		return {"on": False, "message": proposals.switched_off_message()}
	rows = [
		{"place": place.name, "locale": locale, "label": f"{place.label}, {places.language_name(locale)}"}
		for place in places.enabled_places()
		for locale in place.languages
	]
	shops = [{"value": name, "label": label} for name, label in local_text._shops().items()]
	if shops:
		# Everywhere makes sense for one shop only; for every shop it is the main text.
		rows += [
			{"place": "", "locale": locale, "label": f"{_('Everywhere')}, {places.language_name(locale)}"}
			for locale in pim_locales()
		]
	return {
		"on": bool(rows),
		"most": MOST,
		"places": rows,
		"shops": shops,
		"message": "" if rows else _("No place is in use yet. A PIM Manager switches one on under Places."),
	}


@frappe.whitelist(methods=["POST"])
def start(products, locale, place=None, shop=None):
	"""Ask for words for each product. Returns ``{"run", "products", "left_out"}``."""
	_require()
	if not load_settings().enabled:
		frappe.throw(proposals.switched_off_message(), frappe.ValidationError)
	if not (place or shop):
		frappe.throw(_("Choose a place, a shop, or both."), frappe.ValidationError)
	names = list(dict.fromkeys(cstr(name) for name in frappe.parse_json(products) or [] if name))
	if not names:
		frappe.throw(_("Tick the products first."), frappe.ValidationError)
	if len(names) > MOST:
		frappe.throw(
			_("Tick at most {0} products. Somebody has to read each suggestion afterwards.").format(MOST),
			frappe.ValidationError,
		)
	spot = local_text._spot(place, locale, shop)
	texts, left_out = [], []
	for index, product in enumerate(names):
		point = f"pim_local_words_{index}"
		frappe.db.savepoint(point)
		try:
			doc, reason = _to_write(product, spot, locale)
		except simple.ROW_ERRORS as exc:
			frappe.db.rollback(save_point=point)
			frappe.clear_messages()
			doc, reason = None, simple._plain(exc)
		if doc:
			texts.append(doc)
		else:
			label = frappe.db.get_value(local_text.PRODUCT, product, "product_name") or product
			left_out.append({"product": label, "reason": reason})
	run = None
	if texts:
		for doc in texts:
			local_text.mark_writing(doc)
		run = proposals.start_local_words([doc.name for doc in texts])
	return {"run": run, "products": len(texts), "left_out": left_out}


def _to_write(product, spot, locale):
	"""``(the text to suggest words for, None)``, or ``(None, why not)``."""
	local_text._readable(product)
	doc = local_text._find(product, spot, locale)
	if doc:
		if any(text_present(doc.get(field)) for field in local_text.FIELDS):
			return None, _("It already has words for {0}.").format(spot.short)
		held = json.loads(doc.suggested or "{}")
		if held.get("state") == "writing":
			return None, _("The AI is already writing these.")
		if held.get("words"):
			return None, _("It has a suggestion that nobody has answered yet.")
	contents = frappe.get_all(
		local_text.CONTENT, filters={"product_model": product}, fields=list(local_text.FIELDS)
	)
	if not any(text_present(value) for row in contents for value in row.values()):
		return None, _("It has no main text yet. Write that first.")
	if not doc:
		local_text.save(product, locale, {}, spot.name, spot.shop)
		doc = local_text._find(product, spot, locale)
	return doc, None


def _require():
	require_may_start_runs()
	if not local_text._may_write():
		frappe.throw(_("A PIM Editor writes these texts."), frappe.PermissionError)
