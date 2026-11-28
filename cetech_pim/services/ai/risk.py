# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Which proposed values are for a specialist.

A value is for a specialist when it states an electrical rating, something about chemicals, a
safety fact, or a certificate or approval. An Editor alone cannot accept such a value; a PIM
Manager accepts it, with a note (lane 4 brief, item 5).

Two sources mark a value, and either is enough. The provider is asked to mark it (the `risk` of
each value in the answer), and the PIM checks it again itself, so a value the provider leaves
unmarked is still caught:
- a specification by its name, its code and its unit (volt, watt, ampere, hertz and the like;
  hazard, flammable, certificate, standard and the like);
- a text (title, description, search text) by its words and by a number with an electrical unit
  ("750 W", "230V", "18 V", "2.0 Ah").

The PIM's own check can only add a mark; it never removes the provider's.
"""

import re

ELECTRICAL = "electrical"
CHEMICAL = "chemical"
SAFETY = "safety"
CERTIFICATE = "certificate"
KINDS = (ELECTRICAL, CHEMICAL, SAFETY, CERTIFICATE)
LABELS = {
	ELECTRICAL: "Electrical rating",
	CHEMICAL: "Chemicals",
	SAFETY: "Safety",
	CERTIFICATE: "Certificate or approval",
}

ELECTRICAL_UNITS = frozenset(
	{
		"volt",
		"volts",
		"v",
		"kilovolt",
		"kv",
		"millivolt",
		"watt",
		"watts",
		"w",
		"kilowatt",
		"kw",
		"megawatt",
		"ampere",
		"amp",
		"amps",
		"a",
		"milliampere",
		"ma",
		"ampere hour",
		"ah",
		"milliampere hour",
		"mah",
		"watt hour",
		"wh",
		"kilowatt hour",
		"kwh",
		"volt-ampere",
		"va",
		"kilovolt-ampere",
		"kva",
		"hertz",
		"hz",
		"ohm",
		"horsepower",
		"hp",
	}
)

_ELECTRICAL_WORDS = re.compile(
	r"\b(volt\w*|watt\w*|amp(ere)?s?|amperage|rated current|current rating|power rating|rated power|input power|output power|"
	r"frequency|hertz|insulat\w*|earth(ed|ing)?|ip\s?\d{2}|ip rating|kva|kwh?|mah|battery capacity|"
	r"breaker|fuse|cable size|single[- ]phase|three[- ]phase|horsepower)\b",
	re.IGNORECASE,
)
_ELECTRICAL_NUMBER = re.compile(
	r"\b\d+([.,]\d+)?\s?(v|vac|vdc|kv|w|kw|kva|va|a|ma|mah|ah|wh|kwh|hz|hp)\b", re.IGNORECASE
)
_CHEMICAL_WORDS = re.compile(
	r"\b(chemical\w*|solvent\w*|toxic\w*|corrosive|flammable|inflammable|combustible|hazard\w*|msds|sds|"
	r"safety data sheet|ingredient\w*|composition|voc|lead[- ]free|asbestos|acid\w*|alkali\w*|caustic|"
	r"poison\w*|irritant|fumes|cas\s?(no|number))\b",
	re.IGNORECASE,
)
_SAFETY_WORDS = re.compile(
	r"\b(safety|safe|unsafe|warning|danger\w*|caution|protective|protection|ppe|keep out of reach|"
	r"first aid|fire[- ]?(proof|resistant|retardant)|explosion|explosive|shock|injur\w*|ventilat\w*|"
	r"child[- ]?(safe|proof|resistant)|non[- ]?slip|anti[- ]?slip|reflective|high[- ]visibility|hi[- ]vis)\b",
	re.IGNORECASE,
)
_CERTIFICATE_WORDS = re.compile(
	r"\b(certif\w*|approved|approval|complies|compliance|conforms?|conformity|iso\s?\d+|en\s?\d{2,}|"
	r"bs\s?\d+|iec\s?\d+|ce[- ]mark\w*|ce[- ]certified|ul[- ]listed|soncap|gsa|ghana standards|"
	r"standards authority|fda|rohs|sabs|kebs|tested to|meets the standard|to the standard)\b",
	re.IGNORECASE,
)
_NAME_PATTERNS = (
	(ELECTRICAL, _ELECTRICAL_WORDS),
	(CHEMICAL, _CHEMICAL_WORDS),
	(CERTIFICATE, _CERTIFICATE_WORDS),
	(SAFETY, _SAFETY_WORDS),
)


def specification_risk(attribute_name="", attribute_code="", unit="", unit_symbol=""):
	"""The kind of risk a specification carries by what it is, or an empty string."""
	for value in (unit, unit_symbol):
		if value and str(value).strip().lower() in ELECTRICAL_UNITS:
			return ELECTRICAL
	name = " ".join(part for part in (attribute_name, (attribute_code or "").replace("_", " ")) if part)
	for kind, pattern in _NAME_PATTERNS:
		if pattern.search(name):
			return kind
	return ""


def text_risk(text):
	"""The kind of risk a piece of text carries by what it says, or an empty string."""
	if not text:
		return ""
	text = str(text)
	if _ELECTRICAL_NUMBER.search(text) or _ELECTRICAL_WORDS.search(text):
		return ELECTRICAL
	for kind, pattern in (
		(CHEMICAL, _CHEMICAL_WORDS),
		(CERTIFICATE, _CERTIFICATE_WORDS),
		(SAFETY, _SAFETY_WORDS),
	):
		if pattern.search(text):
			return kind
	return ""


def combined(provider_mark, own_mark):
	"""The provider's mark if it gave one of the four, else the PIM's own."""
	provider_mark = (provider_mark or "").strip().lower()
	if provider_mark in KINDS:
		return provider_mark
	return own_mark or ""


def label(kind):
	return LABELS.get(kind or "", "")
