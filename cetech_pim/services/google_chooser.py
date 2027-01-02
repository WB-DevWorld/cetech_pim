# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Choosing a Google category: suggestions, search, and the list one level at a time (D58).

What may be chosen is decided in ``google_categories.checked_choice``, whichever way it was found.
This module only helps a person find it, on the simple product page, on the full form and on the
category map, and gives a PIM Manager the list of exceptions. Everything is read with the person's
own rights; nothing here calls Google.
"""

import re
import unicodedata

import frappe
from frappe import _
from frappe.utils import cint, cstr

from cetech_pim.services import google_categories as google

SEPARATOR = google.SEPARATOR
ROWS_SHOWN = 30
HEADINGS_SHOWN = 4
SUGGESTIONS_SHOWN = 3
EXAMPLES_SHOWN = 2
EXCEPTIONS_SHOWN = 100
MOST_WORDS = 12
# Words that say nothing about what a product is, in the two languages of the list.
SMALL_WORDS = frozenset(
	"and are for from new not of or the with your au aux avec de des du en et la le les ou par pour sur un une".split()
)
FIELDS = ("name", "name_en", "name_fr", "path", "path_fr", "has_children")


# ---------------------------------------------------------------- finding a category by words


def plain(text):
	"""Small letters without accents, so that "echelles" finds "Échelles"."""
	text = unicodedata.normalize("NFD", cstr(text).lower())
	return "".join(letter for letter in text if not unicodedata.combining(letter))


def search_words(text, shortest=2):
	"""The words to look for, each without its plural s, once each."""
	words = []
	for word in re.findall(r"[^\W_]+", plain(text)):
		if len(word) < shortest or word in SMALL_WORDS:
			continue
		if len(word) > 3 and word.endswith("s") and not word.endswith("ss"):
			word = word[:-1]
		if word not in words:
			words.append(word)
	return words[:MOST_WORDS]


def _has(word, text):
	"""True when a word of the text starts with it: "rice" is in "Rice Cookers", not in "Price"."""
	return re.search(rf"\b{re.escape(word)}", text) is not None


def has_all(words, text, whole=False):
	"""True when each of the words starts a word of the text or, with ``whole``, is one, plural or not."""
	return all((_is if whole else _has)(word, text) for word in words)


def _is(word, text):
	"""True when the text has the word itself, plural or not, and not only a longer one."""
	return re.search(rf"\b{re.escape(word)}s?\b", text) is not None


def _scored(words, *, ends_only=True):
	"""Categories of the current list with at least one of the words, each with how well it matches."""
	if not words:
		return []
	rows = frappe.get_all(
		google.DOCTYPE,
		filters={"in_current_list": 1, **({"has_children": 0} if ends_only else {"has_children": 1})},
		or_filters=[[field, "like", f"%{word}%"] for word in words for field in ("path", "path_fr")],
		fields=list(FIELDS),
		limit=0,
	)
	scored = []
	for row in rows:
		best = (0, 0, 0, 0, False)
		for name, path in ((row.name_en, row.path), (row.name_fr, row.path_fr)):
			last, whole = plain(name), plain(path)
			best = max(
				best,
				(
					sum(_has(word, whole) for word in words),
					sum(_has(word, last) + _is(word, last) for word in words),
					# A drill under Tools > Drills is more a drill than one among the nail tools.
					sum(_has(word, part) for word in words for part in whole.split(plain(SEPARATOR))),
					sum(_has(word, last) for word in words),
					all(_is(own, " ".join(words)) for own in search_words(name)),
				),
			)
		if best[0]:
			keys = ("anywhere", "in_name", "levels", "named", "nothing_else")
			scored.append(frappe._dict(row, **dict(zip(keys, best, strict=True))))
	return scored


def _place(row, words):
	"""Where a category comes among those a person's words found; the smallest is first."""
	names = f"{plain(row.name_en)} {plain(row.name_fr)}"
	path = plain(row.path)
	return (
		-row.anywhere,
		-row.in_name,
		not row.nothing_else,
		# The last word mostly says what it is: a water pump is a pump.
		not _has(words[-1], names),
		# Somebody who means the parts for it says so.
		"accessor" in path and not any(word.startswith("accessor") for word in words),
		-row.levels,
		len(row.name_en or ""),
		path,
	)


def closest(text, limit, shortest=4):
	"""The end categories whose words come closest to a text, ``{number: path}``: the AI's short list."""
	rows = _scored(search_words(text, shortest))
	rows.sort(key=lambda row: (-(2 * row.in_name + row.anywhere), -row.levels, len(row.path), row.name))
	return {row.name: row.path for row in rows[:limit]}


@frappe.whitelist()
def search(text=None):
	"""End categories for what a person typed, in English or French; the best match first.

	``headings`` are categories with others below them whose own name was typed: the person looks
	inside those. ``loose`` says that no category has all the words, so the rows have some of them.
	"""
	_require_reader()
	words = search_words(cstr(text)[:140])
	rows = _scored(words)
	loose = bool(rows) and max(row.anywhere for row in rows) < len(words)
	rows.sort(key=lambda row: _place(row, words))
	# With words Google does not have, a heading made of the others alone: "cordless drill", Drills.
	headings = [
		row
		for row in _scored(words, ends_only=False)
		if row.named == len(words) or (loose and row.nothing_else)
	]
	headings.sort(key=lambda row: (len(row.name_en or ""), row.path))
	return {
		"rows": _shown_rows(rows[:ROWS_SHOWN]),
		"more": len(rows) > ROWS_SHOWN,
		"headings": _shown_rows(headings[:HEADINGS_SHOWN]),
		"loose": loose,
	}


@frappe.whitelist()
def browse(parent=None):
	"""One level of the list: the categories below ``parent``, or the top of the list without one."""
	_require_reader()
	above = None
	if parent:
		above = frappe.db.get_value(
			google.DOCTYPE,
			google.google_category_name(parent),
			["name", "name_en", "name_fr", "path", "path_fr", "level", "parent_google_category"],
			as_dict=True,
		)
	rows = frappe.get_all(
		google.DOCTYPE,
		filters={"in_current_list": 1, "parent_google_category": above.name if above else ["is", "not set"]},
		fields=list(FIELDS),
		order_by="name_en asc",
		limit=0,
	)
	return {
		"parent": above
		and {
			"id": above.name,
			"name": above.name_en,
			"path": above.path,
			"path_fr": above.path_fr,
			"up": above.parent_google_category or "",
			# The 21 at the top hold everything, so they are never an answer, not even with a reason.
			"may_be_exception": cint(above.level) > 1,
		},
		"rows": _shown_rows(rows),
	}


def _shown_rows(rows):
	counts = _ends_below([row for row in rows if cint(row.has_children)])
	examples = _examples([row.name for row in rows if not cint(row.has_children)])
	return [
		{
			"id": row.name,
			"name": row.name_en,
			"path": row.path,
			"above": SEPARATOR.join(row.path.split(SEPARATOR)[:-1]),
			"path_fr": row.path_fr or "",
			"opens": bool(cint(row.has_children)),
			"count": counts.get(row.name, 0),
			"examples": examples.get(row.name, []),
		}
		for row in rows
	]


def _ends_below(rows):
	"""How many end categories lie below each of these."""
	if not rows:
		return {}
	paths = frappe.get_all(
		google.DOCTYPE,
		filters={"in_current_list": 1, "has_children": 0},
		or_filters=[["path", "like", f"{row.path}{SEPARATOR}%"] for row in rows],
		pluck="path",
		limit=0,
	)
	return {row.name: sum(1 for path in paths if path.startswith(f"{row.path}{SEPARATOR}")) for row in rows}


def _examples(names):
	"""A product or two that a person put in each category, among those this person may read."""
	if not names:
		return {}
	found = {}
	for row in frappe.get_list(
		google.PRODUCT,
		filters={"google_category": ["in", names], "google_category_state": google.CONFIRMED},
		fields=["google_category", "product_name"],
		order_by="google_category_confirmed_on desc",
		limit=300,
	):
		held = found.setdefault(row.google_category, [])
		if len(held) < EXAMPLES_SHOWN and row.product_name not in held:
			held.append(row.product_name)
	return found


# ---------------------------------------------------------------- suggestions for one product


@frappe.whitelist()
def suggestions(product):
	"""Up to three end categories for a product, each with where it comes from. Proposals only."""
	doc = _product(product)
	found = {}

	def add(category, source):
		if category and google.is_end_category(category):
			found.setdefault(cstr(category), []).append(source)

	if doc.google_category and doc.google_category_state == google.PROPOSED:
		if doc.google_category_source == google.SOURCE_AI:
			add(doc.google_category, _("The AI read it from the pictures and documents"))
	for category in _waiting_from_ai(doc.name):
		add(category, _("The AI read it from the pictures and documents"))
	add(google.map_default(doc.primary_category), _("Usual for the category {0}").format(_category(doc)))
	for category in _of_its_name(doc):
		add(category, _("The product's name says so"))
	for category in _of_similar(doc):
		add(category, _("Chosen for similar products"))
	names = list(found)[:SUGGESTIONS_SHOWN]
	rows = {
		row.name: row
		for row in frappe.get_all(
			google.DOCTYPE, filters={"name": ["in", names or [""]]}, fields=list(FIELDS)
		)
	}
	return [
		{**shown, "from": list(dict.fromkeys(found[shown["id"]]))}
		for shown in _shown_rows([rows[name] for name in names if name in rows])
	]


def _category(doc):
	return frappe.db.get_value("PIM Category", doc.primary_category, "category_name") or doc.primary_category


def _of_its_name(doc):
	"""The end category all of whose own words stand in the product's name: "Water Bottles" for a steel
	water bottle of 1 litre. By Google's English names: in French a cable tie would be a wire ("câble")."""
	words = search_words(cstr(doc.product_name)[:140])
	said = " ".join(words)
	rows = [
		row
		for row in _scored(words)
		if row.nothing_else and all(_is(own, said) for own in search_words(row.name_en))
	]
	rows.sort(key=lambda row: _place(row, words))
	return [row.name for row in rows[:1]]


def _of_similar(doc):
	"""What persons confirmed most for products of the same category, else of the same kind.

	A kind holds many sorts of goods ("Pots, plates and kitchen tools"), so of its products only a
	category that shares a word with this product's name is offered. Stock Pots stood here for a
	drinking bottle, as the one suggestion.
	"""
	for field in ("primary_category", "product_family"):
		if not doc.get(field):
			continue
		rows = frappe.get_all(
			google.PRODUCT,
			filters={
				field: doc.get(field),
				"name": ["!=", doc.name],
				"google_category_state": google.CONFIRMED,
				"google_category": ["is", "set"],
			},
			pluck="google_category",
			limit=500,
		)
		if not rows:
			continue
		most_first = sorted(set(rows), key=lambda name: (-rows.count(name), name))
		if field == "product_family":
			most_first = _named_in(doc.product_name, most_first)
		return most_first[:SUGGESTIONS_SHOWN]
	return []


def _named_in(product_name, categories):
	"""Those of these categories whose own name shares a word with the product's name."""
	names = {
		row.name: f"{row.name_en} {row.name_fr}"
		for row in frappe.get_all(
			google.DOCTYPE, filters={"name": ("in", categories)}, fields=["name", "name_en", "name_fr"]
		)
	}
	return [name for name in categories if shares_a_word(product_name, names.get(name, ""))]


def shares_a_word(product_name, category_name):
	"""True when a word of the product's name stands in the category's name, plural or not."""
	said = plain(category_name)
	return any(_has(word, said) for word in search_words(cstr(product_name)[:140]))


def _waiting_from_ai(product):
	from cetech_pim.services.ai import page

	return page.google_waiting(product)


# ---------------------------------------------------------------- what a product has now


def shown(doc, can_edit=False):
	"""The product's Google category as its pages show it, with one mark in plain words."""
	row = (
		frappe.db.get_value(
			google.DOCTYPE,
			doc.google_category,
			["path", "path_fr", "has_children", "in_current_list"],
			as_dict=True,
		)
		if doc.get("google_category")
		else None
	)
	state = doc.get("google_category_state") or ""
	broad = bool(row and cint(row.has_children))
	waiting = broad and state == google.PROPOSED and bool(doc.get("google_category_reason"))
	return {
		"category": doc.get("google_category") or "",
		"path": row.path if row else "",
		"path_fr": (row.path_fr or "") if row else "",
		"mark": _mark(doc, row, waiting),
		"reason": _(doc.google_category_reason) if doc.get("google_category_reason") else "",
		"note": doc.get("google_category_note") or "",
		"sent_back": state == google.SENT_BACK,
		"waiting": waiting,
		"can_choose": bool(can_edit) and google.may_confirm(),
		"can_confirm": bool(can_edit) and state == google.PROPOSED and not broad and google.may_confirm(),
		"can_decide": waiting and google.may_confirm_exceptions(),
	}


def _mark(doc, row, waiting):
	state = doc.get("google_category_state") or ""
	if not row:
		if state == google.NO_CATEGORY_FITS:
			return {"label": _("No category fits"), "tone": "gray"}
		if state == google.SENT_BACK:
			return {"label": _("Choose another one"), "tone": "orange"}
		return {"label": _("Not chosen yet"), "tone": "gray"}
	if not cint(row.in_current_list):
		return {"label": _("No longer in Google's list, choose another one"), "tone": "orange"}
	if waiting:
		return {"label": _("Broad, waiting for a Manager"), "tone": "orange"}
	if cint(row.has_children):
		if doc.get("google_category_reason"):
			return {"label": _("Broad, confirmed"), "tone": "gray"}
		return {"label": _("Broad, choose a more exact one"), "tone": "orange"}
	if state == google.PROPOSED:
		return {"label": _("Suggested, please check"), "tone": "blue"}
	return {"label": _("Chosen"), "tone": "green"}


# ---------------------------------------------------------------- the PIM Manager's list


@frappe.whitelist()
def exceptions():
	"""Broader categories that wait for a PIM Manager, and what else is worth a look now and then."""
	google.require_exception_confirmer()
	_require_reader()
	waiting = _products({"google_category_state": google.PROPOSED, "google_category_fit": google.BROADER})
	gone = frappe.get_all(google.DOCTYPE, filters={"in_current_list": 0}, pluck="name", limit=0)
	parents = frappe.get_all(google.DOCTYPE, filters={"has_children": 1}, pluck="name", limit=0)
	return {
		"waiting": waiting,
		"look": [
			group
			for group in (
				{
					"title": _("No longer in Google's list"),
					"rows": _products({"google_category": ["in", gone]}) if gone else [],
				},
				{
					"title": _("Broad from before the rule, with no reason"),
					"rows": _products(
						{
							"google_category": ["in", parents],
							"google_category_reason": ["is", "not set"],
						}
					),
				},
				{
					"title": _("Broad and confirmed"),
					"rows": _products(
						{"google_category_state": google.CONFIRMED, "google_category_fit": google.BROADER}
					),
				},
				{
					"title": _("No category fits"),
					"rows": _products({"google_category_state": google.NO_CATEGORY_FITS}),
				},
			)
			if group["rows"]
		],
	}


def _products(filters):
	rows = frappe.get_list(
		google.PRODUCT,
		filters=filters,
		fields=[
			"name",
			"product_name",
			"google_category",
			"google_category_reason",
			"google_category_note",
			"google_category_proposed_by",
			"google_category_confirmed_by",
		],
		order_by="google_category_proposed_on asc, product_name asc",
		limit=EXCEPTIONS_SHOWN,
	)
	paths = {
		row.name: row.path
		for row in frappe.get_all(
			google.DOCTYPE,
			filters={"name": ["in", [row.google_category for row in rows if row.google_category] or [""]]},
			fields=["name", "path"],
		)
	}
	return [
		{
			"name": row.name,
			"product_name": row.product_name,
			"path": paths.get(row.google_category, ""),
			"reason": _(row.google_category_reason) if row.google_category_reason else "",
			"note": row.google_category_note or "",
			"by": _full_name(row.google_category_proposed_by),
			"confirmed_by": _full_name(row.google_category_confirmed_by),
			"alone": bool(
				row.google_category_proposed_by
				and row.google_category_proposed_by == row.google_category_confirmed_by
			),
		}
		for row in rows
	]


def _full_name(user):
	return frappe.utils.get_fullname(user) if user else ""


# ---------------------------------------------------------------- small helpers


def _require_reader():
	for doctype in (google.PRODUCT, google.DOCTYPE):
		if not frappe.has_permission(doctype, "read"):
			frappe.throw(
				_("Your login may not open the products. Ask a PIM Manager if it should."),
				frappe.PermissionError,
			)


def _product(name):
	doc = frappe.get_doc(google.PRODUCT, google._product_name(name))
	doc.check_permission("read")
	return doc
