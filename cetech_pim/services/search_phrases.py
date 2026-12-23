# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""What people really type when they look for goods: PIM Search Phrase (D38).

The AI must not make up what is searched for, so every phrase is read somewhere by a person (Google
Keyword Planner, Search Console, the shop's own search box) and kept with its language, country,
source and date. The PIM never estimates a number: a source that gives none leaves nought.
(Learned from Matlao's keyword records.)

A phrase fits a product when nearly all of its words, apart from words such as "price" and "buy"
and the names of countries, are in the product's name, family, category, brand or model.
"""

import re
import unicodedata

import frappe
from frappe import _
from frappe.utils import cint, cstr, getdate

DOCTYPE = "PIM Search Phrase"
MOST_LINES = 2000
MOST_FOR_ONE_PRODUCT = 12
LONGEST = 100
FITS_FROM = 0.6
# Words that say something about the search and nothing about the goods.
PASSING_WORDS = frozenset(
	"a an and at best buy buying cheap cheapest cost for from in near me of on online or price prices "
	"sale sell shop shops store the to where with "
	"acheter au aux avec boutique cher chez de des du en et la le les magasin ou où pas pour prix sur "
	"un une vente".split()
)


def words_of(text):
	"""The words of a text to compare by: no accents, no capitals, no plural s."""
	text = unicodedata.normalize("NFKD", cstr(text).lower())
	text = "".join(ch for ch in text if not unicodedata.combining(ch))
	return {_one(word) for word in re.findall(r"[^\W_]+", text)}


def _one(word):
	return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


_PASSING = frozenset().union(*(words_of(word) for word in PASSING_WORDS))


def validate_phrase(doc):
	doc.phrase = " ".join(cstr(doc.phrase).split())
	if not words_of(doc.phrase):
		frappe.throw(_("Write the phrase as people type it."), frappe.ValidationError)
	if len(doc.phrase) > LONGEST:
		frappe.throw(_("A phrase can have at most {0} characters.").format(LONGEST), frappe.ValidationError)
	doc.source = " ".join(cstr(doc.source).split())
	if doc.read_on and getdate(doc.read_on) > getdate():
		frappe.throw(_("Read On cannot be a day still to come."), frappe.ValidationError)
	other = _held(doc.phrase, doc.language, doc.country)
	if other and other != doc.name:
		frappe.throw(
			_("{0} is already there for this language and country. Change that one.").format(
				frappe.bold(frappe.utils.escape_html(doc.phrase))
			),
			frappe.DuplicateEntryError,
		)


def _held(phrase, language, country):
	return frappe.db.get_value(
		DOCTYPE,
		{"phrase": phrase, "language": language, "country": country or ["is", "not set"]},
		"name",
	)


# ---------------------------------------------------------------- pasting many


def read_lines(text):
	"""The phrases in pasted lines, and how many lines were not one.

	A line is a phrase alone, or cells as a sheet pastes them (between tabs, or semicolons): the
	phrase first, then the searches a month in the first cell that is a number or a range
	("1K - 10K" is kept as 1,000, the least it can be).
	"""
	found, skipped = {}, 0
	for line in cstr(text).splitlines():
		if not line.strip():
			continue
		cells = [cell.strip().strip('"') for cell in re.split(r"[\t;]", line)]
		phrase = " ".join(cells[0].split())
		if phrase.lower() in ("keyword", "keywords", "query", "phrase", "top queries"):
			continue
		if not words_of(phrase) or len(phrase) > LONGEST:
			skipped += 1
			continue
		number = next((n for n in map(_searches, cells[1:]) if n is not None), 0)
		key = phrase.lower()
		found[key] = (phrase, max(number, found.get(key, ("", 0))[1]))
	return list(found.values()), skipped


def _searches(cell):
	"""A whole number, or the lower end of a range. None for anything else, a price included."""
	number = r"(\d{1,3}(?:[ ,\u00a0\u202f]\d{3})+|\d+(?:\.\d+)?(?=\s?[kKmM])|\d+)\s?([kKmM]?)"
	match = re.fullmatch(number + rf"(?:\s*[-\u2013\u2014]\s*{number})?", cell)
	if not match:
		return None
	value = float(re.sub(r"[ ,\u00a0\u202f]", "", match.group(1)))
	return int(value * {"k": 1000, "m": 1000000}.get(match.group(2).lower(), 1))


@frappe.whitelist(methods=["POST"])
def add_many(lines, language, source, read_on, country=None):
	"""Keep pasted phrases. One that is already there gets the new number, source and date."""
	frappe.has_permission(DOCTYPE, "create", throw=True)
	phrases, skipped = read_lines(lines)
	if not phrases:
		frappe.throw(_("Paste at least one phrase, one on each line."), frappe.ValidationError)
	if len(phrases) > MOST_LINES:
		frappe.throw(
			_("At most {0} phrases can be added at once; {1} were pasted.").format(MOST_LINES, len(phrases)),
			frappe.ValidationError,
		)
	# Typed and not picked, the box can hold the language's name in place of its code.
	if not frappe.db.exists("Language", language):
		language = frappe.db.get_value("Language", {"language_name": language}, "name") or language
	added = changed = 0
	for phrase, searches in phrases:
		name = _held(phrase, language, country)
		doc = frappe.get_doc(DOCTYPE, name) if name else frappe.new_doc(DOCTYPE)
		if not name:
			doc.update({"phrase": phrase, "language": language, "country": country or None})
		doc.update({"searches": searches, "source": source, "read_on": read_on})
		doc.save()
		if name:
			changed += 1
		else:
			added += 1
	return {"added": added, "changed": changed, "skipped": skipped}


# ---------------------------------------------------------------- for one product


def for_product(product, language, country=None, most=MOST_FOR_ONE_PRODUCT):
	"""The phrases that fit a product, the most searched first. A country's own and those of every
	country; without a country asked about, those of all."""
	names = _product_words(product)
	places = _country_words()
	# "en" fits a text in en-GH and the other way round: where people are is said by the country.
	base = cstr(language).split("-")[0]
	spoken = frappe.get_all("Language", filters={"name": ["like", f"{base}%"]}, pluck="name")
	spoken = [name for name in spoken if name.split("-")[0] == base]
	rows = frappe.get_all(
		DOCTYPE,
		filters={"enabled": 1, "language": ["in", spoken or [language]]},
		or_filters=[["country", "=", country], ["country", "is", "not set"]] if country else None,
		fields=["phrase", "country", "searches"],
		order_by="searches desc, phrase asc",
	)
	result, seen = [], set()
	for row in rows:
		about = words_of(row.phrase) - _PASSING - places
		key = row.phrase.lower()
		if not about or key in seen or len(about & names) / len(about) < FITS_FROM:
			continue
		seen.add(key)
		result.append(frappe._dict(phrase=row.phrase, country=row.country, searches=cint(row.searches)))
		if len(result) == most:
			break
	return result


def _product_words(product):
	row = frappe.db.get_value(
		"PIM Product Model",
		product,
		["product_name", "product_family", "brand", "manufacturer_model", "primary_category"],
		as_dict=True,
	)
	if not row:
		return set()
	texts = [row.product_name, row.brand, row.manufacturer_model]
	texts.append(frappe.db.get_value("PIM Product Family", row.product_family, "family_name"))
	if row.primary_category:
		texts.append(frappe.db.get_value("PIM Category", row.primary_category, "category_name"))
	# A phrase in another language is compared with the product's title in that language as well.
	texts += frappe.get_all("PIM Localized Content", filters={"product_model": product}, pluck="title")
	return set().union(*(words_of(text) for text in texts))


def _country_words():
	countries = set(
		frappe.get_all(DOCTYPE, filters={"country": ["is", "set"]}, pluck="country", distinct=True)
	)
	return set().union(*(words_of(name) for name in countries)) if countries else set()


def lines_for_ai(product, languages):
	"""The lines a write-up is given, for its languages. Empty where nothing fits."""
	lines = []
	for language in languages:
		found = for_product(product, language)
		if found:
			lines.append(f"- {language}: " + "; ".join(row.phrase for row in found))
	return lines
