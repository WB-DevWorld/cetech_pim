# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""What the windows for a category and for a kind of product offer (D83).

A member of staff who added a laptop found no Laptops, chose Calculators, and nothing on the screen
said otherwise: the window searched in the names alone, showed thirty rows without saying that there
were more, and had no way on when the right one was not there. So:

- a search looks in the name first, then in the group and in Google's words for the category, and last
  in the words of the ready-made kinds ("tv" finds Televisions);
- a kind that ships with the PIM and is not in use here is shown as what it is, not hidden;
- a list that was cut says so (`with_more`);
- a category the product's own name or Google category points to is offered (`category_of_its_name`).

Nothing here saves anything. Adding a missing one is in `kind_setup`, for a PIM Manager.
"""

import re

import frappe
from frappe import _
from frappe.utils import cstr, strip_html

from cetech_pim.services import product_kinds
from cetech_pim.services.google_categories import DOCTYPE as GOOGLE
from cetech_pim.services.google_categories import SEPARATOR
from cetech_pim.services.google_chooser import has_all, plain, search_words

CATEGORY = "PIM Category"
FAMILY = "PIM Product Family"
# More than this is not read by anybody: the window asks for a few letters instead.
MOST_SHOWN = 600
# Ready-made kinds offered under what was found.
MOST_READY = 5


def row(value, label, hint=None, **more):
	return {"value": value, "label": label or value, "hint": strip_html(cstr(hint))[:120], **more}


def with_more(rows, most):
	"""The rows a window shows. Where some are left out, a last line that says so and is no choice."""
	if len(rows) <= most:
		return rows
	words = _("There are more. Type a few letters of the one you need.")
	return [*rows[:most], row("", words, disabled=True, more=True)]


def _ranked(rows, text, name_of, more_of):
	"""The rows that fit what was typed, the closest first and otherwise in the order they came."""
	typed, words = plain(text).strip(), search_words(text)
	if not typed:
		return rows
	found = []
	for entry in rows:
		name = plain(name_of(entry))
		# "laptop" is Laptops before Laptop bags, and "tv" is TV mounts before CCTV cameras.
		if name.rstrip("s") == typed.rstrip("s"):
			found.append((0, entry))
		elif name.startswith(typed):
			found.append((1, entry))
		elif words and has_all(words, name):
			found.append((2, entry))
		elif typed in name:
			found.append((3, entry))
		elif words and has_all(words, f"{name} {plain(more_of(entry))}"):
			found.append((4, entry))
	return [entry for _rank, entry in sorted(found, key=lambda pair: pair[0])]


# ---------------------------------------------------------------- categories


def categories(text=None):
	"""The categories of our shops that fit the words typed; without words, all of them by name."""
	rows = frappe.get_list(
		CATEGORY,
		filters={"enabled": 1, "is_group": 0},
		fields=["name", "category_name", "parent_pim_category", "google_category"],
		order_by="category_name asc",
		limit=0,
	)
	groups = _names(CATEGORY, "category_name", {entry.parent_pim_category for entry in rows})
	paths = _names(GOOGLE, "path", {entry.google_category for entry in rows}) if cstr(text).strip() else {}

	def more(entry):
		# Google's top level says too little: "garden" would bring everything of Home & Garden.
		below = cstr(paths.get(entry.google_category)).partition(SEPARATOR)[2]
		return f"{groups.get(entry.parent_pim_category, '')} {below}"

	found = _ranked(rows, text, lambda entry: cstr(entry.category_name), more)
	if search_words(text):
		had = {entry.name for entry in found}
		found = found + [entry for entry in _of_the_kinds(rows, paths, text) if entry.name not in had]
	return with_more(
		[row(entry.name, entry.category_name, groups.get(entry.parent_pim_category)) for entry in found],
		MOST_SHOWN,
	)


def _names(doctype, field, names):
	"""``{name: text}`` for records a row already points to."""
	wanted = sorted(filter(None, names))
	if not wanted:
		return {}
	return dict(
		frappe.get_all(
			doctype, filters={"name": ["in", wanted]}, fields=["name", field], as_list=True, limit=0
		)
	)


def _of_the_kinds(rows, paths, text):
	"""Categories whose goods belong to a ready-made kind that is known by the words typed."""
	words = search_words(text)
	wanted = {
		code
		for code, kind in product_kinds.kinds().items()
		if has_all(words, plain(f"{kind['name']} {kind['words']}"), whole=True)
	}
	if not wanted:
		return []
	kind_of = product_kinds.kinds_for_paths(set(paths.values()))
	return [entry for entry in rows if kind_of.get(paths.get(entry.google_category)) in wanted]


def category_of_its_name(doc):
	"""The category that this product's Google category or its own name says: (code, label, why) or None."""
	rows = frappe.get_all(
		CATEGORY,
		filters={"enabled": 1, "is_group": 0},
		fields=["name", "category_name", "google_category"],
		limit=0,
	)
	same = [entry for entry in rows if doc.google_category and entry.google_category == doc.google_category]
	if len(same) == 1:
		return same[0].name, same[0].category_name, _("It is the one for the product's Google category.")
	best = {}
	for entry in rows:
		said = _says(doc.product_name, entry.category_name)
		if said:
			best.setdefault(said, []).append(entry)
	# Two that fit equally well are for a person to tell apart.
	if best and len(best[max(best)]) == 1:
		entry = best[max(best)][0]
		return entry.name, entry.category_name, _("The product's name says so.")
	return None


def _one(word):
	"""A word without its plural: brushes and brush, batteries and battery, laptops and laptop."""
	if len(word) > 4 and word.endswith("ies"):
		return word[:-3] + "y"
	if len(word) > 4 and re.search(r"(ch|sh|x|ss|z)es$", word):
		return word[:-2]
	return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def _says(product_name, category_name):
	"""How many words of the category end the product's name; 0 when they do not.

	What a thing is stands last, before "for", a comma or a bracket: a "Bicycle pump" is no bicycle, a
	"Phone case for iPhone" is a phone case. A category such as "Lighters and matches" has two names.
	"""
	head = re.split(r"\s(?:for|with|by|in)\s|[,(;:/]|\s-\s", plain(product_name), maxsplit=1)[0]
	words = [_one(word) for word in re.findall(r"[^\W_]+", head)]
	best = 0
	for name in re.split(r"\s(?:and|or)\s|\s?&\s?|,|\(", plain(category_name)):
		its = [_one(word) for word in re.findall(r"[^\W_]+", name)]
		if its and words[-len(its) :] == its:
			best = max(best, len(its))
	return best


# ---------------------------------------------------------------- kinds of product


def kinds(text=None):
	"""The kinds of product in use here that fit the words typed, then the ready-made ones that are not.

	A ready-made one has ``ready``: it is no family yet, so choosing it adds it first (a PIM Manager)
	or asks for it. A page that does not know the mark shows it as a row that cannot be chosen.
	"""
	rows = frappe.get_list(
		FAMILY,
		filters={"enabled": 1},
		fields=["name", "family_name", "description"],
		order_by="family_name asc",
		limit=0,
	)
	ready = product_kinds.kinds()
	found = _ranked(
		rows,
		text,
		lambda entry: cstr(entry.family_name),
		lambda entry: cstr((ready.get(entry.name) or {}).get("words")),
	)
	shown = with_more([row(entry.name, entry.family_name, entry.description) for entry in found], MOST_SHOWN)
	if search_words(text):
		there = frappe.get_all(FAMILY, fields=["name", "family_name"], limit=0)
		held = {entry.name for entry in there} | {plain(entry.family_name) for entry in there}
		new = [
			kind
			for kind in product_kinds.known_by(text)
			if kind["code"] not in held and plain(kind["name"]) not in held
		]
		hint = _("Ready-made, not in use here yet")
		shown = shown + [
			row(kind["code"], kind["name"], hint, disabled=True, ready=True) for kind in new[:MOST_READY]
		]
	return shown
