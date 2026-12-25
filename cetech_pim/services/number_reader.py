# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""A number as a person typed it, or as a cell of a sheet holds it (D63).

One reader for every place where typed text becomes a number, so that "1,5" is one and a half
everywhere and never fifteen. A comma with one, two or more than three figures after it is a decimal
comma. "1,250" says too little: it is 1250 to one person and 1.25 to another, so the person is asked.
Where the text itself settles it ("1,250.00", "1.250,00", "1,250,000", "1 250") it is read.
A single point is always a decimal point, because that is how the PIM and Excel write numbers.

The page has the same reader for what it works out itself (`readNumber` in `pim_home_saving.js`). Both are
held to one table, `tests/number_ways.json`.
"""

import re

import frappe
from frappe import _
from frappe.utils import cint, cstr

# What the PIM's number columns can hold: twelve figures before the point.
MOST = 1_000_000_000_000
# Spaces as people and other programs type them, and the Swiss apostrophe.
SPACES = re.compile("[\\s\u00a0\u2009\u202f'\u2019]")
SPACED = re.compile(r"[0-9]{1,3}(?: [0-9]{3})+(?:[.,][0-9]+)?")
UNCLEAR = re.compile(r"[-+\u2212]?[1-9][0-9]{0,2},[0-9]{3}")


def understood(value):
	"""``(number, problem)``: the number, or None and a sentence that says what to write instead."""
	typed = cstr(value).strip()
	if isinstance(value, float) and "e" in typed:
		typed = f"{value:.12f}"
	text = SPACES.sub(" ", typed).replace("\u2212", "-")
	sign = -1 if text.startswith("-") else 1
	text = text[1:].strip() if text[:1] in ("-", "+") else text
	if " " in text:
		if not SPACED.fullmatch(text):
			return None, _not_a_number(typed)
		text = text.replace(" ", "").replace(",", ".")
	elif is_unclear(text):
		return None, _(
			"{0} can be read in two ways, as {1} or as {2}. Write the one you mean, without a comma."
		).format(
			typed, _figures(sign * int(text.replace(",", ""))), _figures(sign * float(text.replace(",", ".")))
		)
	plain = _without_groups(text)
	if plain is None or not re.fullmatch(r"[0-9]+(\.[0-9]+)?|\.[0-9]+", plain):
		return None, _not_a_number(typed)
	number = float(plain)
	if number >= MOST:
		return None, _("{0} is too large. Count the figures again.").format(typed)
	return sign * number if number else 0.0, ""


def is_unclear(value):
	"""Whether it is written like 1,250, which is 1250 to one person and 1.25 to another."""
	return bool(UNCLEAR.fullmatch(cstr(value).strip()))


def read_number(value, label="", below_zero=False):
	"""The number, or an error in plain words that starts with ``label`` where one is given."""
	number, problem = understood(value)
	if not problem and number < 0 and not below_zero:
		problem = _("{0} is below zero. Write a number of 0 or more.").format(cstr(value).strip())
	if problem:
		frappe.throw(f"{label}: {problem}" if label else problem, frappe.ValidationError)
	return number


def read_detail(attribute, value, unit="", label=""):
	"""The number a person gave for a specification, which may be one that can be below zero."""
	number, problem = understood(value)
	if not problem and number < 0 and not may_be_below_zero(attribute, unit):
		problem = below_zero_words(value)
	if problem:
		frappe.throw(f"{label}: {problem}" if label else problem, frappe.ValidationError)
	return number


def below_zero_words(value):
	return _(
		"{0} is below zero, and this detail does not take that. If it should, a PIM Manager ticks Can Be Below Zero on the attribute."
	).format(cstr(value).strip())


def may_be_below_zero(attribute, unit=""):
	"""A temperature, or an attribute on which a PIM Manager ticked **Can Be Below Zero**."""
	if unit and frappe.db.get_value("UOM", unit, "category", cache=True) == "Temperature":
		return True
	return bool(cint(frappe.db.get_value("PIM Attribute", attribute, "can_be_below_zero")))


def _without_groups(text):
	"""The text with a point for decimals and no sign between thousands, or None where they are mixed up."""
	point, comma = text.rfind("."), text.rfind(",")
	if point >= 0 and comma >= 0:
		decimal, group = (".", ",") if point > comma else (",", ".")
		whole, _sign, rest = text.partition(decimal)
		return f"{whole.replace(group, '')}.{rest}" if _grouped(whole, group) else None
	mark = "," if comma >= 0 else "."
	if text.count(mark) > 1:
		return text.replace(mark, "") if _grouped(text, mark) else None
	return text.replace(",", ".")


def _grouped(text, mark):
	return bool(re.fullmatch(rf"[0-9]{{1,3}}(?:{re.escape(mark)}[0-9]{{3}})+", text))


def _figures(number):
	return f"{number:.3f}".rstrip("0").rstrip(".")


def _not_a_number(typed):
	return _("{0} is not a number. Write figures only, such as 4 or 2.5.").format(typed)
