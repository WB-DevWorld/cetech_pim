# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""A product's text for one place in one language (D37, Frank, 22 Dec 2026).

There is one product, whatever the number of countries. Its main text (PIM Localized Content, one
for each language) is written once. A PIM Local Text holds only what is different for a place, such
as Accra in English or Lomé in French. A box left empty shows the text of the place it is in, then
of the country, then the main text in the same language. It never shows another language: a missing
translation is said to be missing.

A text is normally for every shop. It can also be for one shop (a sales surface), in one place or
everywhere, because the companies sell through several storefronts and what is true of one, such as
its own branch, is not true of another. For a customer in Accra on one shop the order is: Accra in
that shop, Accra in every shop, Ghana in that shop, Ghana in every shop, everywhere in that shop,
the main text. A country nobody wrote for simply shows the main text, so selling to the whole world
needs no rows at all.

Its check is its own. Writing for Accra does not reopen the product, and approving the product does
not approve the words for Accra. The person who sends a text does not approve it (the PIM's
four-eyes setting), and a PIM Manager approves, as for a product. The shops get the copy that was
approved: changing an approved text makes a new draft beside it, and the approved words stay until
the new ones are approved.

Google counts pages that differ only in the name of the town, and lists of areas, as spam
("doorway abuse" and "keyword stuffing", its spam policies, read 22 Dec 2026). So a text that says
nothing different is refused when it is sent, with the advice to leave the box empty.
"""

import hashlib
import json
import re
from difflib import SequenceMatcher

import frappe
from frappe import _
from frappe.utils import cint, cstr, get_fullname, now_datetime, sanitize_html, strip_html

from cetech_pim.services import places
from cetech_pim.services.content import plain_text, text_present
from cetech_pim.services.description_html import advice, limits, refuse_longer, tidy_long
from cetech_pim.services.locales import pim_locales, primary_locale

DOCTYPE = "PIM Local Text"
CONTENT = "PIM Localized Content"
PRODUCT = "PIM Product Model"
DRAFT = "Draft"
WAITING = "Being checked"
SENT_BACK = "Sent back"
# Never a state of the record: how My Work shows a text whose suggestion waits for an answer.
SUGGESTED = "Suggested"
APPROVED = "Approved"
FIELDS = ("title", "short_description", "long_description", "seo_title", "meta_description")
# What the simple page has a box for.
BOXES = ("title", "short_description", "long_description", "search_words")
STEP_FLAG = "pim_local_text_step"
STEP_FIELDS = (
	"check_state",
	"submitted_by",
	"submitted_on",
	"sent_back_reason",
	"approved_by",
	"approved_on",
	"approved_base",
	"approved_copy",
)
APPROVERS = frozenset({"PIM Manager", "System Manager"})
# Two texts this much alike, once the names of the places are taken out, say the same thing.
SAME_TEXT = 0.9
MOST_AREAS = 3


# ---------------------------------------------------------------- the record


def validate_local_text(doc):
	previous = doc.get_doc_before_save()
	if not previous:
		spot = _spot(doc.place, doc.locale, doc.sales_surface)
		if not (spot.name or spot.shop):
			frappe.throw(_("Choose a place, a shop, or both."), frappe.ValidationError)
		doc.text_key = "|".join((doc.product_model, spot.name, spot.shop, doc.locale))
		if frappe.db.exists(DOCTYPE, {"text_key": doc.text_key}):
			frappe.throw(
				_("This product already has a text for {0} in this language. Open that one.").format(
					spot.short
				),
				frappe.ValidationError,
			)
	if doc.flags.get(STEP_FLAG):
		return
	# Only the steps below move the check on; a form or an import cannot.
	for field in STEP_FIELDS:
		doc.set(field, previous.get(field) if previous else (DRAFT if field == "check_state" else None))
	tidy_long(doc)
	refuse_longer(doc)
	if not previous or not _words_changed(previous, doc):
		return
	if previous.check_state == WAITING:
		frappe.throw(
			_("Someone is checking this text, so it cannot be changed now. Take it back first."),
			frappe.ValidationError,
		)
	if previous.check_state == APPROVED:
		doc.check_state = DRAFT


def _words_changed(before, after):
	return any(cstr(before.get(field)).strip() != cstr(after.get(field)).strip() for field in FIELDS)


def refuse_deleting_live_text(doc):
	if doc.approved_copy and not _approves():
		frappe.throw(
			_(
				"This text was approved, so only a PIM Manager can remove it. Untick Enabled to take it out of the shops."
			),
			frappe.ValidationError,
		)


# ---------------------------------------------------------------- what a customer in a place reads


def base_locale(locale):
	"""The language the main text is written in for ``locale``: itself, else its general form.

	A text for Nigeria in English (en-NG) falls back to the catalogue's English (en-GH), and
	fr-TG to French. Never to another language.
	"""
	offered = pim_locales()
	if locale in offered:
		return locale
	stem = cstr(locale).split("-")[0]
	return next((row for row in offered if row.split("-")[0] == stem), None)


def inherited(product, spot, locale):
	"""What each box shows when it is left empty: ``{field: {"value", "source"}}``.

	``spot`` is where the text is for (`_spot`), or None for the main text, which has nothing under it.
	"""
	found = {}
	if spot:
		order = [
			(place, shop)
			for place in (*([spot.name] if spot.name else []), *spot.above, "")
			for shop in ((spot.shop, "") if spot.shop else ("",))
			if place or shop
		]
		wider = order[order.index((spot.name, spot.shop)) + 1 :]
		if wider:
			rows = {
				(row.place or "", row.sales_surface or ""): row
				for row in frappe.get_all(
					DOCTYPE,
					filters={"product_model": product, "locale": locale, "enabled": 1},
					fields=["place", "sales_surface", *FIELDS],
				)
			}
			names = {row.name: row.place_name for row in places.enabled_places()}
			for place, shop in wider:
				row = rows.get((place, shop))
				if not row:
					continue
				source = names.get(place, _("Everywhere"))
				if shop:
					source = f"{source}, {spot.shop_name}"
				for field in FIELDS:
					if field not in found and text_present(row.get(field)):
						found[field] = {"value": row.get(field), "source": source}
	base = base_locale(locale)
	main = (
		frappe.db.get_value(CONTENT, {"product_model": product, "locale": base}, FIELDS, as_dict=True)
		if base and spot
		else None
	)
	for field in FIELDS:
		if field not in found:
			value = main.get(field) if main else ""
			found[field] = {
				"value": value or "",
				"source": _("the main text") if text_present(value) else "",
			}
	return found


def _base_key(product, spot, locale):
	"""A mark of the words underneath, to tell later that they have changed."""
	words = inherited(product, spot, locale)
	raw = json.dumps([cstr(words[field]["value"]) for field in FIELDS])
	return hashlib.sha256(raw.encode()).hexdigest()[:40]


def approved_local_texts(product, sales_surface=None):
	"""The approved texts of a product for places in use, for one shop (`cetech_pim.api`).

	One row for each place and language: where it is, and only the boxes that differ there. Rows for
	every shop come with ``only_here`` False, and rows for ``sales_surface`` alone with True; another
	shop's rows are never given. A shop fills each box from the first row that has it: the customer's
	place (``only_here`` first), then the place in ``inside`` and so on up, then the row without a
	place, then the product's own text.
	"""
	in_use = {row.name: row for row in places.enabled_places()}
	result = []
	for row in frappe.get_all(
		DOCTYPE,
		filters={"product_model": product, "enabled": 1, "approved_copy": ["is", "set"]},
		fields=["place", "sales_surface", "locale", "approved_copy", "approved_on"],
	):
		if row.sales_surface and row.sales_surface != sales_surface:
			continue
		place = in_use.get(row.place) if row.place else frappe._dict()
		if place is None or (row.place and row.locale not in place.languages):
			continue
		text = {field: value for field, value in json.loads(row.approved_copy).items() if value}
		result.append(
			{
				"place": place.name or None,
				"place_name": place.place_name or None,
				"kind": place.place_kind.lower() if place else "everywhere",
				"inside": place.parent_place or None,
				"country": cstr(frappe.db.get_value("Country", place.country, "code")).upper()
				if place
				else None,
				"only_here": bool(row.sales_surface),
				"locale": row.locale,
				"text": text,
				"approved_on": cstr(row.approved_on),
			}
		)
	return sorted(result, key=lambda row: (row["place"] or "", row["locale"], not row["only_here"]))


# ---------------------------------------------------------------- the product's page


@frappe.whitelist()
def choices(product, shop=None):
	"""The texts a product can have besides its main one, for the one picker on its page.

	``shop``: a sales surface, for the words of that shop only.
	"""
	_readable(product)
	shop = cstr(shop)
	shops = _shops()
	if shop and shop not in shops:
		frappe.throw(_("This shop is not in use. Reload the page."), frappe.ValidationError)
	written, elsewhere = {}, {}
	for row in frappe.get_all(
		DOCTYPE,
		filters={"product_model": product},
		fields=["place", "sales_surface", "locale", "check_state", "submitted_by"],
	):
		held = row.sales_surface or ""
		if held == shop:
			written[(row.place or "", row.locale)] = row
		if held:
			elsewhere[held] = elsewhere.get(held, 0) + 1

	def line(place, locale, label):
		row = written.get((place, locale))
		return {
			"place": place,
			"locale": locale,
			"label": f"{label}, {places.language_name(locale)}",
			"stage": _stage(row.check_state if row else "none"),
			"yours": bool(row and row.check_state == WAITING and _may_approve(row)),
		}

	rows = []
	main = primary_locale()
	has = set(frappe.get_all(CONTENT, filters={"product_model": product}, pluck="locale"))
	for locale in pim_locales():
		if shop:
			rows.append(line("", locale, _("Everywhere")))
		elif locale != main:
			rows.append(
				line("", locale, _("Everywhere")) | {"stage": _stage("main" if locale in has else "none")}
			)
	for place in places.enabled_places():
		rows += [line(place.name, locale, place.label) for locale in place.languages]
	return {
		"rows": rows,
		"main_label": _("Everywhere, {0} (main text)").format(places.language_name(main)),
		"shops": [
			{"value": name, "label": label, "written": elsewhere.get(name, 0)}
			for name, label in shops.items()
		],
	}


def _shops():
	return {
		row.name: row.surface_name
		for row in frappe.get_all(
			"PIM Sales Surface",
			filters={"enabled": 1},
			fields=["name", "surface_name"],
			order_by="surface_name asc",
		)
	}


def _stage(state):
	return {
		"none": {"key": "none", "label": _("Not written"), "tone": "gray"},
		"main": {"key": "main", "label": _("Written"), "tone": "gray"},
		DRAFT: {"key": "draft", "label": _("Draft"), "tone": "gray"},
		WAITING: {"key": "check", "label": _("Being checked"), "tone": "blue"},
		SUGGESTED: {"key": "suggested", "label": _("Words suggested"), "tone": "blue"},
		SENT_BACK: {"key": "sent_back", "label": _("Sent back"), "tone": "orange"},
		APPROVED: {"key": "approved", "label": _("Approved"), "tone": "green"},
	}[state]


@frappe.whitelist()
def text(product, locale, place=None, shop=None):
	"""One text as the page shows it: what is written, and what an empty box shows instead."""
	from cetech_pim.services import simple

	model = _readable(product)
	spot = _spot(place, locale, shop) if place or shop else None
	if spot:
		doc = _find(product, spot, locale)
		words = doc or frappe._dict()
		state = doc.check_state if doc else "none"
		can_edit = state != WAITING and _may_write()
	else:
		_main_language(locale)
		doc = None
		words = (
			frappe.db.get_value(
				CONTENT,
				{"product_model": product, "locale": locale},
				[*FIELDS, "short_description_html"],
				as_dict=True,
			)
			or frappe._dict()
		)
		state = "main" if words else "none"
		can_edit = simple._is_open(model.editorial_state) and bool(frappe.has_permission(CONTENT, "write"))
	below = inherited(product, spot, locale)
	html = words.get("long_description") or ""
	return {
		"product": product,
		"name": doc.name if doc else "",
		"place": spot.name if spot else "",
		"shop": spot.shop if spot else "",
		"shop_name": spot.shop_name if spot else "",
		"place_name": spot.short if spot else "",
		"locale": locale,
		"label": f"{spot.label if spot else _('Everywhere')}, {places.language_name(locale)}",
		"stage": _stage(state),
		"boxes": {
			"title": words.get("title") or "",
			"short_description": words.get("short_description") or "",
			"long_description": simple.to_plain(html),
			"search_words": words.get("search_words") or "",
		},
		"formatted": simple.is_formatted(html),
		"long_html": sanitize_html(html, always_sanitize=True) if html else "",
		# Words for a place or a shop have a plain short description; a language's main text may be formatted.
		"short_html": "" if spot else simple.short_html(words),
		"short_formatted": not spot,
		"limits": limits(),
		"advice": advice(words),
		"suggested": _suggested(doc) if can_edit else {},
		"suggest_state": _suggest_state(doc) if spot and can_edit else "",
		"suggest_note": (json.loads(doc.suggested).get("note") or "") if doc and doc.suggested else "",
		"instead": {
			field: {"value": simple.to_plain(row["value"]), "source": row["source"]}
			for field, row in below.items()
			if field in BOXES
		},
		"areas": _lines(spot.popular_areas) if spot else [],
		"local_words": _lines(spot.local_words) if spot else [],
		"sent_back_reason": (doc.sent_back_reason or "") if doc and state == SENT_BACK else "",
		"sent_by": get_fullname(doc.submitted_by) if doc and state == WAITING and doc.submitted_by else "",
		# The main text was changed after this one was approved, so someone should read it again.
		"look_again": bool(
			doc and state == APPROVED and doc.approved_base != _base_key(product, spot, locale)
		),
		"live": bool(doc and doc.approved_copy and state != APPROVED),
		"can_edit": can_edit,
		"can_send": bool(spot and doc and state in (DRAFT, SENT_BACK) and _may_write()),
		"can_approve": bool(doc and state == WAITING and _may_approve(doc)),
		"can_send_back": bool(doc and state == WAITING and (_approves() or _sent_by_me(doc))),
		"own": bool(doc and state == WAITING and _sent_by_me(doc)),
	}


@frappe.whitelist(methods=["POST"])
def save(product, locale, changes, place=None, shop=None, seen=None):
	"""Save the boxes the person changed and give the text back as it now stands.

	``seen`` and the answer's ``clashes`` are as in `simple.save`.
	"""
	from cetech_pim.services import simple

	model = _readable(product)
	changes = frappe.parse_json(changes) or {}
	formatted = {"long_html"} if place or shop else set(simple.FORMATTED_BOXES)
	if set(changes) - set(BOXES) - formatted:
		frappe.throw(_("This box cannot be changed here. Use the full form."), frappe.ValidationError)
	seen = frappe.parse_json(seen) or {}
	clashing = []
	if seen:
		where = (
			_where(product, _spot(place, locale, shop), locale)
			if place or shop
			else {"product_model": product, "locale": locale}
		)
		kept_in = DOCTYPE if place or shop else CONTENT
		held = frappe.db.get_value(kept_in, where, "name", for_update=True)
		clashing = simple.text_clashes(held, changes, seen, "local", kept_in)
		if clashing and not changes:
			return {**text(product, locale, place, shop), "clashes": clashing}
	values = {box: cstr(value).strip() for box, value in changes.items() if box in BOXES}
	if "long_description" in values:
		values["long_description"] = simple.to_html(values["long_description"])
	values.update(simple.formatted_values(changes))
	if place or shop:
		spot = _spot(place, locale, shop)
		doc = _find(product, spot, locale) or frappe.get_doc(
			{
				"doctype": DOCTYPE,
				"product_model": product,
				"place": spot.name or None,
				"sales_surface": spot.shop or None,
				"locale": locale,
			}
		)
	else:
		_main_language(locale)
		values.pop("search_words", None)
		if not simple._is_open(model.editorial_state):
			frappe.throw(
				_("This product is no longer a draft, so its main text cannot be changed."),
				frappe.ValidationError,
			)
		name = frappe.db.get_value(CONTENT, {"product_model": product, "locale": locale}, "name")
		doc = (
			frappe.get_doc(CONTENT, name)
			if name
			else frappe.get_doc({"doctype": CONTENT, "product_model": product, "locale": locale})
		)
	doc.update(values)
	doc.save()
	answer = text(product, locale, place, shop)
	return {**answer, "clashes": clashing} if clashing else answer


# ---------------------------------------------------------------- words suggested by the AI


@frappe.whitelist(methods=["POST"])
def suggest(product, locale, place=None, shop=None, prompt=None, extra_instructions=None):
	"""Ask the AI for words for this place, in the background. They are offered, never filled in.

	``prompt`` and ``extra_instructions`` are what the person chose and typed under "How should it
	be done?" (D72).
	"""
	from cetech_pim.services.ai.proposals import start_local_words

	_readable(product)
	if not _may_write():
		frappe.throw(_("A PIM Editor writes these texts."), frappe.PermissionError)
	spot = _spot(place, locale, shop)
	doc = _find(product, spot, locale)
	if not doc:
		save(product, locale, {}, place, shop)
		doc = _find(product, spot, locale)
	if doc.check_state == WAITING:
		_moved_on()
	if json.loads(doc.suggested or "{}").get("state") != "writing":
		mark_writing(doc)
		start_local_words([doc.name], prompt, extra_instructions)
	return text(product, locale, place, shop)


@frappe.whitelist(methods=["POST"])
def answer(product, locale, box, use, place=None, shop=None):
	"""Use one suggestion, or leave it out. Used words are saved as if they had been typed."""
	spot = _spot(place, locale, shop)
	doc = _held(product, spot, locale)
	doc.check_permission("write")
	held = json.loads(doc.suggested or "{}")
	words = held.get("words") or {}
	value = words.pop(box, None)
	if value is None:
		frappe.throw(_("This suggestion was already answered. Reload the page."), frappe.ValidationError)
	if cint(use):
		save(product, locale, {box: value}, place, shop)
		doc = _find(product, spot, locale)
	_keep(doc, held)
	return text(product, locale, place, shop)


def keep_suggestion(name, data):
	"""Called by the run with the AI's answer. Only what differs from what is there is offered."""
	from cetech_pim.services import simple

	doc = frappe.get_doc(DOCTYPE, name)
	words = {}
	for box in ("title", "short_description", "long_description"):
		value = cstr(data.get(box)).strip()
		if box == "title":
			value = " ".join(value.split())[:140]
		if value and value != simple.to_plain(doc.get(box)):
			words[box] = value
	_keep(doc, {"state": "ready", "words": words, "note": cstr(data.get("note")).strip()[:500]})


def suggestion_waits(name, message):
	if frappe.db.exists(DOCTYPE, name):
		_keep(frappe.get_doc(DOCTYPE, name), {"state": "writing", "note": message})


def suggestion_failed(name, message):
	if frappe.db.exists(DOCTYPE, name):
		_keep(frappe.get_doc(DOCTYPE, name), {"state": "failed", "note": message})


def mark_writing(doc):
	"""The words are asked for. Who asked is kept: the suggestion then waits on their My Work."""
	_keep(doc, {"state": "writing", "by": frappe.session.user})


def _keep(doc, held):
	by = json.loads(doc.suggested or "{}").get("by")
	if by:
		held.setdefault("by", by)
	doc.db_set("suggested", json.dumps(held, ensure_ascii=False), update_modified=False)


def _suggested(doc):
	return (json.loads(doc.suggested or "{}").get("words") or {}) if doc else {}


def _suggest_state(doc):
	"""Empty where the AI is off or the person may not use it, else ask, writing, ready or failed."""
	from cetech_pim.services.ai.settings import load_settings, may_start_runs

	if not (load_settings().enabled and may_start_runs()):
		return ""
	return (json.loads(doc.suggested or "{}").get("state") if doc else "") or "ask"


# ---------------------------------------------------------------- the check


@frappe.whitelist(methods=["POST"])
def send(product, locale, place=None, shop=None):
	"""Send one text for checking, once it says something the wider text does not."""
	spot = _spot(place, locale, shop)
	doc = _held(product, spot, locale)
	doc.check_permission("write")
	if doc.check_state not in (DRAFT, SENT_BACK):
		_moved_on()
	problems = problems_with(doc, spot)
	if problems:
		frappe.throw("<br>".join(problems), frappe.ValidationError, title=_("Not sent yet"))
	_step(
		doc,
		check_state=WAITING,
		submitted_by=frappe.session.user,
		submitted_on=now_datetime(),
		sent_back_reason=None,
	)
	return text(product, locale, place, shop)


@frappe.whitelist(methods=["POST"])
def approve(product, locale, place=None, shop=None):
	spot = _spot(place, locale, shop)
	doc = _held(product, spot, locale)
	if doc.check_state != WAITING:
		_moved_on()
	if not _approves():
		frappe.throw(_("A PIM Manager approves texts."), frappe.PermissionError)
	if not _may_approve(doc):
		frappe.throw(_("You sent this text yourself, so someone else approves it."), frappe.PermissionError)
	_step(
		doc,
		check_state=APPROVED,
		approved_by=frappe.session.user,
		approved_on=now_datetime(),
		approved_base=_base_key(product, spot, locale),
		approved_copy=json.dumps({field: cstr(doc.get(field)) for field in FIELDS}, ensure_ascii=False),
	)
	_tell(doc, spot, _("Approved: the text for {0}").format(spot.label))
	return text(product, locale, place, shop)


@frappe.whitelist(methods=["POST"])
def send_back(product, locale, place=None, reason=None, shop=None):
	"""Send a text back with a reason, or take back one's own."""
	spot = _spot(place, locale, shop)
	doc = _held(product, spot, locale)
	if doc.check_state != WAITING:
		_moved_on()
	own = _sent_by_me(doc)
	if not (own or _approves()):
		frappe.throw(_("A PIM Manager sends a text back."), frappe.PermissionError)
	reason = cstr(reason).strip()
	if not own and not reason:
		frappe.throw(_("Say what has to change."), frappe.ValidationError)
	_step(doc, check_state=DRAFT if own else SENT_BACK, sent_back_reason=None if own else reason)
	if not own:
		_tell(doc, spot, _("Sent back: the text for {0}").format(spot.label))
	return text(product, locale, place, shop)


def _step(doc, **values):
	doc.update(values)
	doc.flags[STEP_FLAG] = True
	# Who may take the step is decided above; an approver need not be someone who may write texts.
	doc.save(ignore_permissions=True)


def _moved_on():
	frappe.throw(_("Someone has already moved this text on. Reload the page."), frappe.ValidationError)


def problems_with(doc, spot):
	"""Why a text is not ready to be checked, in words that say what to do."""
	filled = [field for field in FIELDS if text_present(doc.get(field))]
	if not filled:
		return [_("Nothing is written for {0} yet. Fill in at least one box.").format(spot.short)]
	labels = {
		"title": _("The title"),
		"short_description": _("The short description"),
		"long_description": _("The full description"),
		"seo_title": _("The search title"),
		"meta_description": _("The search description"),
	}
	problems = []
	instead = inherited(doc.product_model, spot, doc.locale)
	others = frappe.get_all(
		DOCTYPE,
		filters={
			"product_model": doc.product_model,
			"locale": doc.locale,
			"enabled": 1,
			"name": ["!=", doc.name],
		},
		fields=["place", "sales_surface", *FIELDS],
	)
	named = {row.name: row for row in places.enabled_places()}
	words = _place_words(list(named))
	for field in filled:
		mine = plain_text(doc.get(field))
		wider = instead[field]
		if field not in ("short_description", "long_description"):
			if wider["source"] and mine.lower() == plain_text(wider["value"]).lower():
				problems.append(
					_("{0} is the same as {1}. Empty the box; customers see that one.").format(
						labels[field], wider["source"]
					)
				)
			continue
		if wider["source"] and same_words(mine, plain_text(wider["value"]), words):
			problems.append(
				_(
					"{0} says the same as {1}, apart from the place. Write what is different for customers in {2}, or empty the box."
				).format(labels[field], wider["source"], spot.short)
			)
			continue
		for other in others:
			beside = other.place in named and other.place != spot.name and other.place not in spot.above
			if beside and (other.sales_surface or "") == spot.shop and text_present(other.get(field)):
				if same_words(mine, plain_text(other.get(field)), words):
					problems.append(
						_(
							"{0} says the same as the text for {1}. Write what is different for customers in {2}, or empty the box."
						).format(labels[field], named[other.place].place_name, spot.short)
					)
					break
	areas = _lines(spot.popular_areas)
	everything = " ".join(plain_text(doc.get(field)) for field in filled)
	used = [area for area in areas if _holds(everything, area)]
	if len(used) > MOST_AREAS:
		problems.append(
			_(
				"The text names {0} areas ({1}). Name at most {2}, where it helps the customer. Google counts a list of areas as spam."
			).format(len(used), ", ".join(used), MOST_AREAS)
		)
	return problems


def same_words(one, other, names):
	"""True when two texts say the same thing once the names of places are taken out."""

	def core(value):
		value = value.lower()
		for name in names:
			value = re.sub(rf"\b{re.escape(name)}\b", " ", value)
		return re.findall(r"\w+", value)

	first, second = core(one), core(other)
	if not first or not second:
		return first == second
	return SequenceMatcher(None, first, second, autojunk=False).ratio() >= SAME_TEXT


def _place_words(names):
	words = set()
	for row in frappe.get_all(
		places.DOCTYPE, filters={"name": ["in", names]}, fields=["place_name", "popular_areas"]
	):
		words.add(row.place_name.lower())
		words.update(area.lower() for area in _lines(row.popular_areas))
	return sorted(words, key=len, reverse=True)


def _holds(value, word):
	return bool(re.search(rf"\b{re.escape(word)}\b", value, flags=re.IGNORECASE))


def _lines(value):
	return [line.strip() for line in cstr(value).splitlines() if line.strip()]


# ---------------------------------------------------------------- work waiting for someone


def waiting_for_me(limit=6):
	"""Texts this person may approve, and their own that came back, for My Work: (rows, how many)."""
	if not frappe.has_permission(DOCTYPE, "read"):
		return [], 0
	fields = ["product_model", "place", "sales_surface", "locale", "check_state", "submitted_by"]
	rows = []
	if _approves():
		rows += [
			row
			for row in frappe.get_all(
				DOCTYPE,
				filters={"check_state": WAITING},
				fields=fields,
				order_by="submitted_on asc",
				limit=200,
			)
			if _may_approve(row)
		]
	rows += frappe.get_all(
		DOCTYPE,
		filters={"check_state": SENT_BACK, "submitted_by": frappe.session.user},
		fields=fields,
		order_by="modified desc",
		limit=50,
	)
	rows += _suggested_for_me(fields)
	return rows[:limit], len(rows)


def _suggested_for_me(fields):
	"""Words the AI suggested for this person and nobody has answered."""
	found = frappe.get_all(
		DOCTYPE,
		filters={"suggested": ["like", '%"state": "ready"%'], "check_state": ["!=", WAITING]},
		fields=[*fields, "suggested"],
		order_by="modified desc",
		limit=500,
	)
	rows = []
	for row in found:
		held = json.loads(row.pop("suggested"))
		if held.get("words") and held.get("by") == frappe.session.user:
			row.check_state = SUGGESTED
			rows.append(row)
	return rows


# ---------------------------------------------------------------- small helpers


def _approves():
	return bool(set(frappe.get_roles()) & APPROVERS) or frappe.session.user == "Administrator"


def _sent_by_me(row):
	return bool(row.submitted_by) and row.submitted_by == frappe.session.user


def _may_approve(row):
	from cetech_pim.services.review import different_person_required

	return _approves() and not (different_person_required() and _sent_by_me(row))


def _may_write():
	return bool(frappe.has_permission(DOCTYPE, "create")) and bool(frappe.has_permission(DOCTYPE, "write"))


def _where(product, spot, locale):
	return {
		"product_model": product,
		"place": spot.name or ["is", "not set"],
		"sales_surface": spot.shop or ["is", "not set"],
		"locale": locale,
	}


def _find(product, spot, locale):
	name = frappe.db.get_value(DOCTYPE, _where(product, spot, locale), "name")
	return frappe.get_doc(DOCTYPE, name) if name else None


def _held(product, spot, locale):
	_readable(product)
	name = frappe.db.get_value(DOCTYPE, _where(product, spot, locale), "name", for_update=True)
	if not name:
		frappe.throw(_("Nothing is written for {0} yet.").format(spot.short), frappe.ValidationError)
	return frappe.get_doc(DOCTYPE, name)


def _spot(place, locale, shop=None):
	"""Where a text is for: a place, a shop or both, checked to be in use.

	``name`` and ``shop`` are empty for everywhere and for every shop; ``above`` is the places it is
	in, nearest first; ``label`` is the whole name and ``short`` the name for a sentence.
	"""
	place, shop = cstr(place), cstr(shop)
	spot = frappe._dict(name="", above=[], label=_("Everywhere"), short=_("everywhere"))
	if place:
		found = next((row for row in places.enabled_places() if row.name == place), None)
		if not found or locale not in found.languages:
			frappe.throw(
				_(
					"Texts are not written for this place in this language. A PIM Manager can add it under Places."
				),
				frappe.ValidationError,
			)
		spot = found
		spot.short = found.place_name
		spot.update(
			frappe.db.get_value(
				places.DOCTYPE, place, ["popular_areas", "local_words", "local_facts"], as_dict=True
			)
		)
	else:
		_main_language(locale)
	spot.shop, spot.shop_name = shop, ""
	if shop:
		spot.shop_name = _shops().get(shop)
		if not spot.shop_name:
			frappe.throw(_("This shop is not in use. Choose another."), frappe.ValidationError)
		spot.label = f"{spot.label}, {spot.shop_name}"
		spot.short = f"{spot.short} ({spot.shop_name})" if place else spot.shop_name
	return spot


def _main_language(locale):
	if locale not in pim_locales():
		frappe.throw(_("The PIM has no main text in this language."), frappe.ValidationError)


def _readable(product):
	from cetech_pim.services import simple

	return simple._readable(product)


def _tell(doc, spot, subject):
	from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification

	if not doc.submitted_by or doc.submitted_by == frappe.session.user:
		return
	name = frappe.db.get_value(PRODUCT, doc.product_model, "product_name")
	enqueue_create_notification(
		[doc.submitted_by],
		{
			"type": "Alert",
			"document_type": PRODUCT,
			"document_name": doc.product_model,
			"subject": f"{strip_html(cstr(name))}: {subject}",
			"from_user": frappe.session.user,
			"link": f"/desk/pim-home/product/{doc.product_model}/words",
		},
	)
