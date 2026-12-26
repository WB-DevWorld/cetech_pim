# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Is a suggested value really in the source it names? (D72)

Plain code, no AI. The words of a suggested specification are looked for in the text of the
evidence the AI named for it. Capitals, spacing and punctuation are forgiven, a comma in a number
is read as a point, and a number is found whatever its unit is written as ("18 Volt" in "18V").
Where the words are in none of the named sources, the pages that show the suggestion say
"Not found in the source: check it yourself."

It never drops or changes a value, and it decides nothing: the person still presses Use or Leave
out. It can only look into words: a note, the shop's text, the source text, and a picture or a
document that the AI has read into a note (`read_from`). When one of the named sources is a
picture or a document nobody has had read, the value may be on it, so there is no mark.
"""

import re
import unicodedata

import frappe
from frappe.utils import cstr

from cetech_pim.services import evidence as evidence_service

# A yes or a no is an answer to a question, not words printed on a pack.
_ANSWERS = {"yes", "no", "true", "false"}
_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def plain(text):
	"""Words as they are compared: small letters without accents, numbers apart from their units."""
	text = unicodedata.normalize("NFKD", cstr(text))
	text = "".join(letter for letter in text if not unicodedata.combining(letter)).casefold()
	# 1,5 is 1.5; 1,250 would be read the same way on both sides, so it still compares.
	text = re.sub(r"(?<=\d),(?=\d)", ".", text)
	text = re.sub(r"(?<=\d)(?=[^\W\d_])|(?<=[^\W\d_])(?=\d)", " ", text)
	text = re.sub(r"[^\w.]+|_+", " ", text)
	text = re.sub(r"(?<!\d)\.|\.(?!\d)", " ", text)
	return " ".join(text.split())


_GROUPED = re.compile(r"(?<![\d.,])\d{1,3}(?:[ ,.]\d{3})+(?![\d.,])")


def _numbers(words):
	return [number.rstrip("0").rstrip(".") if "." in number else number for number in _NUMBER.findall(words)]


def _grouped(raw):
	"""1,250 and 1 250 are also 1250."""
	return [re.sub(r"\D", "", number) for number in _GROUPED.findall(cstr(raw))]


def found(value, text):
	"""Whether the words of ``value`` are in ``text``.

	A value with a number is found by its numbers, since the unit is written in many ways. Any
	other value is found when each of its words is there.
	"""
	words = plain(value)
	if not words or words in _ANSWERS:
		return True
	there = plain(text)
	numbers = _numbers(words)
	if numbers:
		printed = set(_numbers(there)) | set(_grouped(text))
		whole = _grouped(value)
		return all(number in printed for number in numbers) or bool(
			whole and all(number in printed for number in whole)
		)
	printed = set(there.split())
	return all(word in printed for word in words.split())


def texts_of(names):
	"""The words of each named piece of evidence, or None for one that cannot be looked into."""
	names = [name for name in names if name]
	if not names:
		return {}
	rows = frappe.get_all(
		evidence_service.DOCTYPE,
		filters={"name": ["in", names]},
		fields=["name", "kind", "text", "summary", "source"],
	)
	read = {
		row.read_from: row.text
		for row in frappe.get_all(
			evidence_service.DOCTYPE,
			filters={"read_from": ["in", names], "kind": evidence_service.NOTE},
			fields=["read_from", "text"],
		)
	}
	texts = {}
	for row in rows:
		if row.kind in evidence_service.TEXT_KINDS:
			texts[row.name] = cstr(row.text)
		else:
			texts[row.name] = read.get(row.name)
	return texts


def not_found(value, names, texts):
	"""True when every named source could be looked into and the value's words are in none of them."""
	sources = [texts.get(name) for name in names if name in texts]
	if not sources or any(text is None for text in sources):
		return False
	return not any(found(value, _words(text)) for text in sources)


def _words(text):
	"""A source text is kept formatted; its tags are not words."""
	from cetech_pim.services.description_html import has_tags
	from cetech_pim.services.source_text import as_plain

	return as_plain(text) if has_tags(text) else text
