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

Words for a shop (D74, Frank, 26 Dec 2026). Each storefront does best with words of its own, so the
page asks for the shop first, then the country, the place in it (none means the whole country) and
the language. A sales surface can say which country and language its words start in, and empty
answers change nothing. Words for every shop stay possible as the second choice, and everything
above still holds: an empty box shows the wider text.

A set of words can be copied to another shop, country or language. The copy is a new draft with the
same boxes filled and has nothing to do with its source afterwards. It remembers what it was copied
from only to say what is still the same: a copy into another language is not sent for checking while
a description still reads as its source does, because it has not been translated.

The search phrases are part of what is checked. Changing them asks for a new check, the approved
copy keeps them, and the shops get them from there as a tidy list (`phrases`), for tags or search
words and never inside the description. They belong to their own set of words and are not filled
from a wider one. Fewer than ten, a phrase that is only the name of a place, or only the product's
own name, are advised against and stop nothing (D65 point 6).

While PIM Settings has Advise When Shops Share the Same Words ticked, a product that is listed in
two or more shops names each shop that has no words of its own, because that shop shows the main
text or the words for every shop. The same products are counted on My Work, and sending words for
every shop asks once first. It is advice and never a refusal.

A shop of one country is never given another country's words: the store app says which country a
shop sells in, and the words for places elsewhere are left out for it (`approved_local_texts`).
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
from cetech_pim.services.read_once import once, one_reading

DOCTYPE = "PIM Local Text"
CONTENT = "PIM Localized Content"
PRODUCT = "PIM Product Model"
LISTING = "PIM Listing"
# PIM Settings: Advise When Shops Share the Same Words. Off unless a PIM Manager ticks it.
SHARED_SWITCH = "advise_shared_words"
DRAFT = "Draft"
WAITING = "Being checked"
SENT_BACK = "Sent back"
# Never a state of the record: how My Work shows a text whose suggestion waits for an answer.
SUGGESTED = "Suggested"
APPROVED = "Approved"
FIELDS = ("title", "short_description", "long_description", "seo_title", "meta_description")
# The search phrases of the words for a place or a shop. No wider text fills them.
KEYWORDS = "search_words"
# What the check covers: a change to any of these asks for a new one, and the approved copy keeps them.
CHECKED = (*FIELDS, KEYWORDS)
# What the simple page has a box for.
BOXES = ("title", "short_description", "long_description", "search_words")
# The box a reason is about, as the record keeps it for whoever reads its form (D81 point 18).
ABOUT = {
	"search_words": "Search phrases",
	"title": "Title",
	"short_description": "Short description",
	"long_description": "Full description",
}
# What came back is answered for: cleared by an approval, and by nothing else.
NOTHING_CAME_BACK = dict.fromkeys(("sent_back_reason", "sent_back_box", "sent_back_by", "sent_back_marks"))
STEP_FLAG = "pim_local_text_step"
STEP_FIELDS = (
	"check_state",
	"submitted_by",
	"submitted_on",
	"sent_back_reason",
	"sent_back_box",
	"sent_back_by",
	"sent_back_marks",
	"approved_by",
	"approved_on",
	"approved_base",
	"approved_main",
	"approved_copy",
	"copied_from",
)
APPROVERS = frozenset({"PIM Manager", "System Manager"})
# Two texts this much alike, once the names of the places are taken out, say the same thing.
SAME_TEXT = 0.9
MOST_AREAS = 3
# Search phrases: how many are advised, how many a shop is given, and how long one may be.
FEWEST_PHRASES = 10
MOST_PHRASES = 30
LONGEST_PHRASE = 80
# The boxes of a copy into another language that hold sentences. A title can be a name, the same in both.
TRANSLATED = ("short_description", "long_description", "meta_description")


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
	return any(cstr(before.get(field)).strip() != cstr(after.get(field)).strip() for field in CHECKED)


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
	return _key_of([words[field]["value"] for field in FIELDS])


def _catalogue_key(product, locale):
	"""The same for words in another language than the catalogue's, which were written from its text:
	a mark of that text. Empty for words in the catalogue's own language, whose text is underneath."""
	main = primary_locale()
	if base_locale(locale) == main:
		return ""
	words = frappe.db.get_value(CONTENT, {"product_model": product, "locale": main}, FIELDS, as_dict=True)
	return _key_of([words.get(field) for field in FIELDS]) if words else ""


def _key_of(values):
	raw = json.dumps([cstr(value) for value in values])
	return hashlib.sha256(raw.encode()).hexdigest()[:40]


def approved_local_texts(product, sales_surface=None, country=None):
	"""The approved texts of a product for places in use, for one shop (`cetech_pim.api`).

	One row for each place and language: where it is, and only the boxes that differ there. Rows for
	every shop come with ``only_here`` False, and rows for ``sales_surface`` alone with True; another
	shop's rows are never given. A shop fills each box from the first row that has it: the customer's
	place (``only_here`` first), then the place in ``inside`` and so on up, then the row without a
	place, then the product's own text.

	``search_words`` is the row's approved search phrases as a list (`phrases`), for the shop's tags
	or search words. They are the row's own and are not filled from another row. Words approved
	before the phrases were part of the check have none.

	``country`` is the country the shop sells in, as a Country's name or its two-letter code. With
	it, the words for places of every other country are left out, and so are all of them when no
	such country is known, so that a shop of one country never carries another country's words.
	Rows without a place are the shop's own words for everywhere and stay. Without ``country``
	nothing is left out.
	"""
	only = _country_named(country) if country else None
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
		if country and row.place and place.country != only:
			continue
		copy = json.loads(row.approved_copy)
		text = {field: value for field, value in copy.items() if value and field != KEYWORDS}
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
				"search_words": phrases(copy.get(KEYWORDS)),
			}
		)
	return sorted(result, key=lambda row: (row["place"] or "", row["locale"], not row["only_here"]))


def _country_named(country):
	"""The Country a store app means, by its name or its two-letter code. False when there is none."""
	country = cstr(country).strip()
	return (
		frappe.db.get_value("Country", country, "name")
		or frappe.db.get_value("Country", {"code": ["in", [country.lower(), country.upper()]]}, "name")
		or False
	)


# ---------------------------------------------------------------- search phrases


def _typed_phrases(value):
	"""What somebody typed into the box, one for each line or comma, each once."""
	found, seen = [], set()
	for part in re.split(r"[,\n\r]+", cstr(value)):
		phrase = " ".join(part.split())
		if phrase and phrase.casefold() not in seen:
			seen.add(phrase.casefold())
			found.append(phrase)
	return found


def phrases(value):
	"""The search phrases of a box as a shop gets them: tidy, each once, the first `MOST_PHRASES`.

	One longer than `LONGEST_PHRASE` characters is nothing a customer types, and is left out.
	"""
	return [phrase for phrase in _typed_phrases(value) if len(phrase) <= LONGEST_PHRASE][:MOST_PHRASES]


def phrase_advice(product, spot, doc):
	"""What the page says about the search phrases of the words for a place or a shop.

	Advice only: nothing here stops a text from being sent or approved (D65 point 6).
	"""
	doc = doc or frappe._dict()
	typed = _typed_phrases(doc.get(KEYWORDS))
	sent = phrases(doc.get(KEYWORDS))
	advice = []
	if len(sent) < FEWEST_PHRASES:
		advice.append(
			(
				_("Add at least {0} search phrases people in {1} would type.")
				if spot.name
				else _("Add at least {0} search phrases customers of {1} would type.")
			).format(FEWEST_PHRASES, spot.place_name if spot.name else spot.shop_name)
		)
	too_long = [phrase for phrase in typed if len(phrase) > LONGEST_PHRASE]
	if too_long:
		advice.append(
			_(
				"A search phrase has at most {0} characters. The one that starts with “{1}” is longer, so it is not sent. Make it shorter."
			).format(LONGEST_PHRASE, too_long[0][:30])
		)
	if len(typed) - len(too_long) > MOST_PHRASES:
		advice.append(
			_("The shop gets the first {0} search phrases. Take out the weakest ones.").format(MOST_PHRASES)
		)
	names = _place_words([row.name for row in places.enabled_places()]) if sent else []
	only_place = [phrase for phrase in sent if not _core(phrase, names)]
	if only_place:
		advice.append(
			_(
				"“{0}” is only the name of a place. Write what people type with it, such as the goods and the place together."
			).format(only_place[0])
		)
	own = {
		" ".join(cstr(name).split()).casefold()
		for name in (
			frappe.db.get_value(PRODUCT, product, "product_name"),
			doc.get("title"),
			frappe.db.get_value(
				CONTENT, {"product_model": product, "locale": base_locale(doc.get("locale"))}, "title"
			)
			if doc.get("locale")
			else None,
		)
		if name
	}
	only_name = [phrase for phrase in sent if phrase.casefold() in own]
	if only_name:
		advice.append(
			_(
				"“{0}” is only the product's own name, which customers find anyway. Write what else they type."
			).format(only_name[0])
		)
	copied = _copied(doc)
	if copied and sent and sent == phrases(copied.words.get(KEYWORDS)):
		advice.append(
			_("These search phrases were copied from {0}. Write the ones people type here.").format(
				copied.label
			)
		)
	return {"count": len(sent), "fewest": FEWEST_PHRASES, "sent": sent, "advice": advice}


# ---------------------------------------------------------------- the product's page


@frappe.whitelist()
def choices(product, shop=None):
	"""The texts a product can have besides its main one, for the one picker on its page.

	``shop``: a sales surface, for the words of that shop only. The picker asks for the shop first
	(D74): ``shops`` says what each starts with, and ``start`` the country and language the chosen
	shop's words begin in. A shop whose two boxes are empty has no ``start``, and its rows are offered
	as they always were.
	"""
	_readable(product)
	shop = cstr(shop)
	surfaces = _shop_rows()
	shops = {name: row.surface_name for name, row in surfaces.items()}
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

	main = primary_locale()
	has = set(frappe.get_all(CONTENT, filters={"product_model": product}, pluck="locale"))

	def line(place, locale, label, country="", whole=False):
		row = written.get((place, locale))
		stage = _stage(row.check_state if row else "none")
		if shop and not row and base_locale(locale) in has:
			# "Not written" stood here right after somebody had written the words every shop shows.
			stage["label"] = _("Shows the product's main words")
		return {
			"place": place,
			"locale": locale,
			"label": f"{label}, {places.language_name(locale)}",
			"stage": stage,
			"yours": bool(row and row.check_state == WAITING and _may_approve(row)),
			# Which country the place is in, and whether it is the country itself, for the shop's start.
			"country": country,
			"hint": _("The whole country") if whole else "",
		}

	rows = []
	for locale in pim_locales():
		if shop:
			rows.append(line("", locale, _("Everywhere")))
		elif locale != main:
			rows.append(
				line("", locale, _("Everywhere")) | {"stage": _stage("main" if locale in has else "none")}
			)
	for place in places.enabled_places():
		whole = place.place_kind == places.COUNTRY
		rows += [line(place.name, locale, place.label, place.country, whole) for locale in place.languages]
	return {
		"rows": rows,
		"main_label": _("Everywhere, {0} (main text)").format(places.language_name(main)),
		"shops": [
			{
				"value": name,
				"label": label,
				"written": elsewhere.get(name, 0),
				"hint": _start(surfaces[name]).get("label", ""),
			}
			for name, label in shops.items()
		],
		"start": _start(surfaces[shop]) if shop else {},
		# How many texts are for every shop: the second choice, counted so that they are found again.
		"every_shop": frappe.db.count(
			DOCTYPE,
			{"product_model": product, "place": ["is", "set"], "sales_surface": ["is", "not set"]},
		),
	}


def _shop_rows():
	return once(("shop_rows",), _read_shops)


def _read_shops():
	return {
		row.name: row
		for row in frappe.get_all(
			"PIM Sales Surface",
			filters={"enabled": 1},
			fields=["name", "surface_name", "sells_in_country", "shop_language"],
			order_by="surface_name asc",
		)
	}


def _shops():
	return {name: row.surface_name for name, row in _shop_rows().items()}


def _start(surface):
	"""The country and language a shop's words start in, where a PIM Manager said so. Else nothing."""
	start = {}
	if surface.sells_in_country:
		start["country"] = surface.sells_in_country
	if surface.shop_language:
		start["locale"] = surface.shop_language
	if start:
		start["label"] = ", ".join(
			part
			for part in (
				_(surface.sells_in_country) if surface.sells_in_country else "",
				places.language_name(surface.shop_language) if surface.shop_language else "",
			)
			if part
		)
	return start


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
	stale = bool(doc and main_text_changed(doc))
	return {
		"product": product,
		"name": doc.name if doc else "",
		"place": spot.name if spot else "",
		"shop": spot.shop if spot else "",
		"shop_name": spot.shop_name if spot else "",
		"place_name": spot.short if spot else "",
		# The place and the language as words of their own, for a page that names them apart (D81).
		"where": spot.where if spot else "",
		"language": places.language_name(locale),
		"locale": locale,
		"label": f"{spot.label if spot else _('Everywhere')}, {places.language_name(locale)}",
		"stage": _stage(state),
		"boxes": {
			"title": words.get("title") or "",
			"short_description": words.get("short_description") or "",
			"long_description": simple.to_plain(html),
			"search_words": words.get("search_words") or "",
		},
		# The search phrases as the shop would get them, and advice on them (D74).
		"phrases": phrase_advice(product, spot, doc or frappe._dict(locale=locale)) if spot else None,
		"copy_note": _copy_note(doc, spot) if doc and state != APPROVED else "",
		"can_copy": bool(_may_write() and (doc or (not spot and words))),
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
		# What these words came back for, until they are approved (D81 point 18).
		"back": came_back(doc) if doc else None,
		"sent_by": get_fullname(doc.submitted_by) if doc and state == WAITING and doc.submitted_by else "",
		# The main text was changed after this one was approved, so someone should read it again.
		"look_again": stale,
		# What these words are held against: the catalogue's own text as it reads now.
		"main_words": _main_words(product, locale, stale) if spot else None,
		# Whoever may approve them says that they are still right, or sends them back.
		"can_confirm": bool(doc and state == APPROVED and waits_for_me(doc, model)),
		"live": bool(doc and doc.approved_copy and state != APPROVED),
		"can_edit": can_edit,
		"can_send": bool(spot and doc and state in (DRAFT, SENT_BACK) and _may_write()),
		# Advice on words for every shop (D74). Sending is never refused for it.
		"ask_before_send": _ask_before_send(spot) if spot and doc and state in (DRAFT, SENT_BACK) else "",
		# The same words as another shop's (D81): said on the page, and asked once more before
		# they are sent. A warning; sending is never refused for it.
		"same_as": _same_as_another_shop(doc, spot) if spot and doc and state in (DRAFT, SENT_BACK) else None,
		"can_approve": bool(doc and state == WAITING and _may_approve(doc)),
		"can_send_back": bool(doc and state == WAITING and (_approves() or _sent_by_me(doc))),
		"own": bool(doc and state == WAITING and _sent_by_me(doc)),
	}


def _main_words(product, locale, stale):
	"""The catalogue's own text, for whoever writes or checks a translation of it, or reads words again
	because it changed. None for other words: their empty boxes show it already."""
	from cetech_pim.services import simple

	main = primary_locale()
	if base_locale(locale) == main and not stale:
		return None
	words = frappe.db.get_value(CONTENT, {"product_model": product, "locale": main}, FIELDS, as_dict=True)
	if not words or not any(words.values()):
		return None
	return {
		"language": places.language_name(main),
		"boxes": [
			{"box": field, "text": simple.to_plain(words[field])} for field in BOXES if words.get(field)
		],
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


# ---------------------------------------------------------------- a copy for another market


@frappe.whitelist(methods=["POST"])
def copy(product, locale, to_locale, place=None, shop=None, to_place=None, to_shop=None):
	"""Start the words for another shop, country or language from the ones on the page (D74).

	The copy is a new draft with the same boxes filled, and nothing ties it to its source afterwards.
	Where the other shop, place and language have words already, nothing is written and those are
	given back with ``copied`` False, for the page to open.
	"""
	_readable(product)
	if not _may_write():
		frappe.throw(_("A PIM Editor writes these texts."), frappe.PermissionError)
	to = _spot(to_place, to_locale, to_shop)
	if not (to.name or to.shop):
		frappe.throw(_("Choose the shop or the place these words are copied to."), frappe.ValidationError)
	if place or shop:
		spot = _spot(place, locale, shop)
		source = _find(product, spot, locale)
		if (spot.name, spot.shop, locale) == (to.name, to.shop, to_locale):
			frappe.throw(
				_("These are the words you are copying. Choose another shop, country or language."),
				frappe.ValidationError,
			)
		label = f"{spot.label}, {places.language_name(locale)}"
	else:
		_main_language(locale)
		source = frappe.db.get_value(
			CONTENT, {"product_model": product, "locale": locale}, FIELDS, as_dict=True
		)
		label = _("the main text, {0}").format(places.language_name(locale))
	words = {field: cstr((source or {}).get(field)) for field in CHECKED}
	if not any(text_present(value) for value in words.values()):
		frappe.throw(_("There is nothing to copy yet. Write these words first."), frappe.ValidationError)
	if _find(product, to, to_locale):
		return {**text(product, to_locale, to.name, to.shop), "copied": False}
	doc = frappe.get_doc(
		{
			"doctype": DOCTYPE,
			"product_model": product,
			"place": to.name or None,
			"sales_surface": to.shop or None,
			"locale": to_locale,
			**words,
		}
	).insert()
	# Kept only to say what is still the same. A form or an import cannot set it (`STEP_FIELDS`).
	doc.db_set(
		"copied_from",
		json.dumps({"label": label, "locale": locale, "words": words}, ensure_ascii=False),
		update_modified=False,
	)
	return {**text(product, to_locale, to.name, to.shop), "copied": True}


def _copied(doc):
	"""What a text was copied from, as it read at that moment: ``label``, ``locale`` and ``words``."""
	held = doc.get("copied_from") if doc else None
	return frappe._dict(json.loads(held)) if held else None


def _language(locale):
	"""English for en-GH and en-NG alike: a copy between the two is not a translation."""
	return cstr(locale).split("-")[0].lower()


def _still_as_copied(doc, copied, names):
	"""The descriptions of a copy that still say what its source said, apart from the names of places."""
	return [
		field
		for field in TRANSLATED
		if text_present(doc.get(field))
		and same_words(plain_text(doc.get(field)), plain_text(copied.words.get(field)), names)
	]


def _copy_note(doc, spot):
	"""What the page says on a copy while a description is still its source's. Empty once all differ."""
	copied = _copied(doc)
	if not copied:
		return ""
	same = _still_as_copied(doc, copied, _place_words([row.name for row in places.enabled_places()]))
	if not same:
		return ""
	names = {
		"short_description": _("the short description"),
		"long_description": _("the full description"),
		"meta_description": _("the search description"),
	}
	boxes = ", ".join(str(names[field]) for field in same)
	if _language(copied.locale) != _language(doc.locale):
		return _(
			"Copied from {0} and still to be translated into {1}: {2}. It cannot be sent for checking before that."
		).format(copied.label, places.language_name(doc.locale), boxes)
	return _("Copied from {0} and still the same: {1}. Change what is different for {2}.").format(
		copied.label, boxes, spot.short
	)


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
	"""Send one text for checking, once it says something the wider text does not.

	What it came back for the last time stays with it, so that whoever checks it reads what was
	asked and what was changed since.
	"""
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
		approved_main=_catalogue_key(product, locale),
		approved_copy=json.dumps({field: cstr(doc.get(field)) for field in CHECKED}, ensure_ascii=False),
		**NOTHING_CAME_BACK,
	)
	_tell(doc, spot, _("Approved: the text for {0}").format(spot.label))
	return {**text(product, locale, place, shop), "next": next_to_check(product)}


def main_text_changed(row):
	"""Whether approved words stand on a main text that reads differently now (D81 point 18): the one
	underneath them, or for a translation the catalogue's own. Words that were approved before the
	second was kept are held to the first alone."""
	if row.check_state != APPROVED or _only_phrases(row) or not _in_use(row):
		return False
	if row.approved_main and row.approved_main != _catalogue_key(row.product_model, row.locale):
		return True
	spot = _spot(row.place, row.locale, row.sales_surface)
	return row.approved_base != _base_key(row.product_model, spot, row.locale)


def _only_phrases(row):
	"""Whether approved words are search phrases and nothing a customer reads: they stand on no text."""
	copy = json.loads(row.get("approved_copy") or "{}")
	return bool(copy) and not any(text_present(copy.get(field)) for field in FIELDS)


def _in_use(row):
	"""Whether the place, the shop and the language of a text can still be written for."""
	if row.sales_surface and row.sales_surface not in _shops():
		return False
	if not row.place:
		return row.locale in pim_locales()
	return any(place.name == row.place and row.locale in place.languages for place in places.enabled_places())


def waits_for_me(row, model, changed=None):
	"""Whether this person is to read a text now: it was sent for checking, or its main text changed.

	Words on a main text that is being changed are read once that text is approved, not before.
	``changed`` is `main_text_changed`, where whoever asks has worked it out already.
	"""
	if row.check_state == WAITING:
		return _may_approve(row)
	if model.editorial_state != "Approved" or not _may_approve(row):
		return False
	return main_text_changed(row) if changed is None else changed


@frappe.whitelist(methods=["POST"])
def still_right(product, locale, place=None, shop=None):
	"""The main text was changed after these words were approved; they were read again and stay."""
	spot = _spot(place, locale, shop)
	doc = _held(product, spot, locale)
	if doc.check_state != APPROVED or not main_text_changed(doc):
		_moved_on()
	if not waits_for_me(doc, _readable(product)):
		frappe.throw(
			_("A PIM Manager who did not send these words says that they are still right."),
			frappe.PermissionError,
		)
	_step(
		doc,
		approved_by=frappe.session.user,
		approved_on=now_datetime(),
		approved_base=_base_key(product, spot, locale),
		approved_main=_catalogue_key(product, locale),
	)
	return {**text(product, locale, place, shop), "next": next_to_check(product)}


@frappe.whitelist(methods=["POST"])
def send_back(product, locale, place=None, reason=None, shop=None, about=None):
	"""Send a text back with a reason, or take back one's own.

	``about`` is the box the reason is about, where one is named: the page then opens at that box
	for whoever puts it right. It says where to look and nothing else. Approved words go back too
	where the main text was changed since: the shops keep them until new ones are approved.
	"""
	spot = _spot(place, locale, shop)
	doc = _held(product, spot, locale)
	again = doc.check_state == APPROVED and waits_for_me(doc, _readable(product))
	if doc.check_state != WAITING and not again:
		_moved_on()
	own = not again and _sent_by_me(doc)
	if not (own or _approves()):
		frappe.throw(_("A PIM Manager sends a text back."), frappe.PermissionError)
	if own:
		# Words that came back before are still to be put right: their reason stays with them.
		_step(doc, check_state=SENT_BACK if doc.sent_back_reason else DRAFT)
		return text(product, locale, place, shop)
	reason = cstr(reason).strip()
	if not reason:
		frappe.throw(_("Say what has to change."), frappe.ValidationError)
	if about and about not in ABOUT:
		frappe.throw(_("Choose the box it is about, or none."), frappe.ValidationError)
	_step(
		doc,
		check_state=SENT_BACK,
		sent_back_reason=reason,
		sent_back_box=ABOUT.get(about),
		sent_back_by=frappe.session.user,
		sent_back_marks=json.dumps(_marks(doc)),
	)
	_tell(doc, spot, _("Sent back: the text for {0}").format(spot.label))
	return {**text(product, locale, place, shop), "next": next_to_check(product)}


def _marks(row):
	"""A short mark of what each box says, to tell later which were changed."""
	return {
		box: hashlib.sha256(cstr(row.get(box)).strip().encode()).hexdigest()[:12] if row.get(box) else ""
		for box in ABOUT
	}


def came_back(row):
	"""What a text was sent back for, for its page and the lists; None where nothing is open.

	It stays while the words are sent again, so that a second check starts from what the first one
	asked. ``right`` says that the box it is about reads differently now (any box, where none was
	named). It is a word on the page: words may be sent with nothing changed, and nobody but the
	person who checks them decides whether they are right.
	"""
	if row.check_state not in (SENT_BACK, WAITING) or not row.sent_back_reason:
		return None
	box = {label: key for key, label in ABOUT.items()}.get(row.sent_back_box, "")
	was = json.loads(row.sent_back_marks or "{}")
	now = _marks(row)
	# Words from before this was kept have no marks: nobody is told that nothing changed.
	changed = [key for key in ABOUT if was.get(key) != now[key]] if was else None
	return {
		"reason": row.sent_back_reason,
		"box": box,
		"by": get_fullname(row.sent_back_by) if row.sent_back_by else "",
		# Whoever sent them back is done with them: somebody else puts them right.
		"mine": bool(row.sent_back_by) and row.sent_back_by == frappe.session.user,
		"with": get_fullname(row.submitted_by) if row.submitted_by else "",
		"changed": changed,
		"right": changed is None or (box in changed if box else bool(changed)),
	}


def next_to_check(done):
	"""What waits for this person's check after the product ``done``: words first, then a product."""
	from cetech_pim.services import simple

	return next_words(done) or simple._next_waiting(done)


def next_words(done):
	"""The words of another product that wait for this person's check; None where there are none.

	Other words of the product itself are not named: its own page leads to them.
	"""
	row = next((row for row in (*_to_check(), *_to_read_again()) if row.product_model != done), None)
	if not row:
		return None
	# By name alone: a shop or a place that is no longer in use must not stop the check before it.
	where = {place.name: place.label for place in places.enabled_places()}.get(row.place)
	named = [_shops().get(row.sales_surface), where, places.language_name(row.locale)]
	return {
		"name": row.product_model,
		"product_name": frappe.db.get_value(PRODUCT, row.product_model, "product_name"),
		"label": ", ".join(part for part in named if part),
		"words_for": {"place": row.place or "", "shop": row.sales_surface or "", "locale": row.locale},
	}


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
	if not filled and not phrases(doc.get(KEYWORDS)):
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
	copied = _copied(doc)
	untranslated = (
		_still_as_copied(doc, copied, words)
		if copied and _language(copied.locale) != _language(doc.locale)
		else []
	)
	for field in filled:
		mine = plain_text(doc.get(field))
		if field in untranslated:
			problems.append(
				_("{0} still reads as it was copied from {1}. Write it in {2}, or empty the box.").format(
					labels[field], copied.label, places.language_name(doc.locale)
				)
			)
			continue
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
	first, second = _core(one, names), _core(other, names)
	if not first or not second:
		return first == second
	return SequenceMatcher(None, first, second, autojunk=False).ratio() >= SAME_TEXT


def _core(value, names):
	"""The words of a text without the names of places."""
	value = value.lower()
	for name in names:
		value = re.sub(rf"\b{re.escape(name)}\b", " ", value)
	return re.findall(r"\w+", value)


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
	with one_reading():
		rows = [*_to_check(), *_to_read_again()]
	rows += frappe.get_all(
		DOCTYPE,
		filters={"check_state": SENT_BACK, "submitted_by": frappe.session.user},
		fields=fields,
		order_by="modified desc",
		limit=50,
	)
	rows = _of_my_products([*rows, *_suggested_for_me(fields)])
	return rows[:limit], len(rows)


def _of_my_products(rows):
	"""The texts whose product this person may open. A login limited to some companies does not see the
	products of the others; counted all the same, they left a number that no list showed."""
	rows = list(rows)
	names = sorted({row.product_model for row in rows})
	if not names:
		return []
	mine = set(frappe.get_list(PRODUCT, filters={"name": ["in", names]}, pluck="name", limit=0))
	return [row for row in rows if row.product_model in mine]


def _to_check():
	"""Texts that wait for this person's approval, the one sent first at the head."""
	if not _approves():
		return []
	return [
		row
		for row in frappe.get_all(
			DOCTYPE,
			filters={"check_state": WAITING},
			fields=[
				"product_model",
				"place",
				"sales_surface",
				"locale",
				"check_state",
				"submitted_by",
			],
			order_by="submitted_on asc",
		)
		if _may_approve(row)
	]


def _to_read_again():
	"""Approved words whose product has a newer main text, for whoever may say they are still right: the
	text that changed first at the head. Whether it reads differently shows only when both are compared, so
	every one that was saved since is looked at: two hundred of them, in no order, lost some for good."""
	if not _approves():
		return []
	words, main, model = (frappe.qb.DocType(name) for name in (DOCTYPE, CONTENT, PRODUCT))
	rows = (
		frappe.qb.from_(words)
		.join(main)
		.on((main.product_model == words.product_model) & (main.modified > words.approved_on))
		.join(model)
		.on(model.name == words.product_model)
		.select(
			words.product_model,
			words.place,
			words.sales_surface,
			words.locale,
			words.check_state,
			words.submitted_by,
			words.approved_base,
			words.approved_main,
			words.approved_copy,
			main.modified.as_("changed_on"),
		)
		.distinct()
		.where((words.check_state == APPROVED) & (model.editorial_state == "Approved"))
		.orderby(main.modified)
		.run(as_dict=True)
	)
	found = {}
	for row in rows:
		# A product has a main text for each language: the words are read again once.
		key = (row.product_model, row.place, row.sales_surface, row.locale)
		if key not in found:
			found[key] = _may_approve(row) and main_text_changed(row) and row
	return [row for row in found.values() if row]


def few_phrases_for_me(limit=6):
	"""This person's own drafts for a place or a shop with too few search phrases: (rows, how many).

	Advice for My Work (D74). A draft with nothing written yet is not counted, and neither is a text
	that is being checked, came back or is approved: those are somebody's next step already.
	"""
	if not _may_write():
		return [], 0
	user = frappe.session.user
	rows = _of_my_products(
		row
		for row in frappe.get_all(
			DOCTYPE,
			filters={"check_state": DRAFT, "enabled": 1},
			or_filters={"owner": user, "submitted_by": user},
			fields=["product_model", "place", "sales_surface", "locale", "check_state", *CHECKED],
			order_by="modified desc",
			limit=200,
		)
		if any(text_present(row.get(field)) for field in CHECKED)
		and len(phrases(row.get(KEYWORDS))) < FEWEST_PHRASES
	)
	return rows[:limit], len(rows)


def for_page(product):
	"""What the words part of a product's page needs besides the texts themselves (D74)."""
	writes = _may_write()
	return {
		"main_locale": primary_locale(),
		"can_copy": writes,
		# The shops to write for, said to whoever can do it. Empty while the advice is switched off.
		"shared": shops_sharing_words(product) if writes else [],
	}


# ---------------------------------------------------------------- advice on shared words


def advises_on_shared_words():
	return bool(cint(frappe.db.get_single_value("PIM Settings", SHARED_SWITCH)))


def _word_shops():
	"""The shops whose customers read words: not a till, and not a catalogue for staff."""
	from cetech_pim.services.where_sold import IN_PERSON_KINDS

	return {
		row.name: row.surface_name
		for row in frappe.get_all(
			"PIM Sales Surface",
			filters={"enabled": 1, "surface_kind": ["not in", IN_PERSON_KINDS]},
			fields=["name", "surface_name"],
			order_by="surface_name asc",
		)
	}


def shops_sharing_words(product):
	"""The shops a product is listed in that have no words of their own for it (D74).

	Such a shop shows the main text, or the words for every shop. Nothing is said for a product in
	one shop only, and nothing at all while PIM Settings does not ask for the advice.
	"""
	if not advises_on_shared_words():
		return []
	listed = set(
		frappe.get_all(LISTING, filters={"product_model": product, "enabled": 1}, pluck="sales_surface")
	)
	shops = {name: label for name, label in _word_shops().items() if name in listed}
	if len(shops) < 2:
		return []
	own = set(
		frappe.get_all(
			DOCTYPE,
			filters={"product_model": product, "enabled": 1, "sales_surface": ["in", list(shops)]},
			pluck="sales_surface",
		)
	)
	return [{"value": name, "label": label} for name, label in shops.items() if name not in own]


def products_sharing_words(most=1000):
	"""The products with a shop that shows words not written for it, for My Work of whoever writes."""
	if not (advises_on_shared_words() and _may_write()):
		return []
	shops = list(_word_shops())
	if len(shops) < 2:
		return []
	listed, own = {}, {}
	for row in frappe.get_all(
		LISTING,
		filters={"enabled": 1, "sales_surface": ["in", shops], "product_model": ["is", "set"]},
		fields=["product_model", "sales_surface"],
		distinct=True,
	):
		listed.setdefault(row.product_model, set()).add(row.sales_surface)
	for row in frappe.get_all(
		DOCTYPE,
		filters={"enabled": 1, "sales_surface": ["in", shops]},
		fields=["product_model", "sales_surface"],
		distinct=True,
	):
		own.setdefault(row.product_model, set()).add(row.sales_surface)
	return [name for name, at in listed.items() if len(at) > 1 and at - own.get(name, set())][:most]


def _ask_before_send(spot):
	"""What to ask before words for every shop are sent, while the advice is on and shops are several."""
	if spot.shop or not advises_on_shared_words() or len(_word_shops()) < 2:
		return ""
	return _(
		"These words are for every shop. Each shop does better with its own words. Send them for checking as they are?"
	)


def _same_as_another_shop(doc, spot):
	"""The other shop whose words for this product say what these say, and in which boxes (D81).

	Two shops may show the same words: nothing is refused. But a shop's words are written for that
	shop's customers, and two shops that say the same thing compete for the same search, so the
	page warns while it is so and asks again before the words are sent.

	What counts as the same: a description that says what the other shop's says, as everywhere else
	here; or, where no description is written, the same title with the same search phrases, which
	is a copy nobody changed. A title alone is often a name and is not warned about. Texts in
	another language are not looked at (a copy that still has to be translated is refused by
	`problems_with`), and neither are the words of this shop for another place (refused there too).
	"""
	if not spot.shop:
		return None
	described = [field for field in ("short_description", "long_description") if text_present(doc.get(field))]
	title, phrases = _plain_lower(doc.get("title")), _phrase_set(doc.get(KEYWORDS))
	if not described and not (title and phrases):
		return None
	others = frappe.get_all(
		DOCTYPE,
		filters={
			"product_model": doc.product_model,
			"enabled": 1,
			"name": ["!=", doc.name],
			"sales_surface": ["not in", ["", spot.shop]],
		},
		fields=[
			"place",
			"sales_surface",
			"locale",
			"title",
			"short_description",
			"long_description",
			KEYWORDS,
		],
		order_by="modified desc",
	)
	if not others:
		return None
	shops = _shops()
	named = {row.name: row.place_name for row in places.enabled_places()}
	words = _place_words(list(named))
	labels = {
		"title": _("the title"),
		"short_description": _("the short description"),
		"long_description": _("the full description"),
		KEYWORDS: _("the search phrases"),
	}
	for other in others:
		if other.sales_surface not in shops or _language(other.locale) != _language(doc.locale):
			continue
		same = [
			field
			for field in described
			if text_present(other.get(field))
			and same_words(plain_text(doc.get(field)), plain_text(other.get(field)), words)
		]
		if (
			not described
			and title == _plain_lower(other.get("title"))
			and phrases == _phrase_set(other.get(KEYWORDS))
		):
			same = ["title", KEYWORDS]
		if same:
			shop = shops[other.sales_surface]
			return {
				"shop": f"{shop} ({named[other.place]})" if other.place in named else shop,
				"boxes": ", ".join(str(labels[field]) for field in same),
				"for": spot.shop_name,
			}
	return None


def _plain_lower(value):
	return plain_text(value).strip().lower() if text_present(value) else ""


def _phrase_set(value):
	return {line.lower() for line in _lines(value)}


def _suggested_for_me(fields):
	"""Words the AI suggested for this person and nobody has answered."""
	mine = json.dumps(frappe.session.user, ensure_ascii=False)
	found = frappe.get_all(
		DOCTYPE,
		filters=[
			["suggested", "like", '%"state": "ready"%'],
			["suggested", "like", f'%"by": {mine}%'],
			["check_state", "!=", WAITING],
		],
		fields=[*fields, "suggested"],
		order_by="modified desc",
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
	return once(
		("approves_texts",),
		lambda: bool(set(frappe.get_roles()) & APPROVERS) or frappe.session.user == "Administrator",
	)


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
	# The place alone, before the shop is added to the name: a page says the two apart.
	spot.where = spot.label if place else ""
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
			# Straight to these words: the step, the shop, the language and the place.
			"link": "/".join(
				[
					"/desk/pim-home/product",
					doc.product_model,
					"step-3",
					doc.sales_surface or "-",
					doc.locale,
					*([doc.place] if doc.place else []),
				]
			),
		},
	)
