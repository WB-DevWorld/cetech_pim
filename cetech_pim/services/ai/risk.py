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

The PIM's own check can only add a mark; it never removes the provider's. It reads English and
the plainer French words as well, and a text marked in one language marks the same text in the
other (`decisions.marked_risk`), so French safety text needs a Manager as its English does.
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
	r"breaker|fuse|cable size|single[- ]phase|three[- ]phase|horsepower|"
	# French
	r"tension nominale|puissance|fréquence|isolation|isolé\w*|monophasé\w*|triphasé\w*|disjoncteur|fusible)\b",
	re.IGNORECASE,
)
_ELECTRICAL_NUMBER = re.compile(
	r"\b\d+([.,]\d+)?\s?(v|vac|vdc|kv|w|kw|kva|va|a|ma|mah|ah|wh|kwh|hz|hp)\b", re.IGNORECASE
)
_CHEMICAL_WORDS = re.compile(
	r"\b(chemical\w*|solvent\w*|toxic\w*|corrosive|flammable|inflammable|combustible|hazard\w*|msds|sds|"
	r"safety data sheet|ingredient\w*|composition|voc|lead[- ]free|asbestos|acid\w*|alkali\w*|caustic|"
	r"poison\w*|irritant|fumes|cas\s?(no|number)|"
	# French
	r"chimique\w*|solvant\w*|toxique\w*|corrosi\w*|inflammable\w*|nocif\w*|irritant\w*|vapeurs)\b",
	re.IGNORECASE,
)
_SAFETY_WORDS = re.compile(
	r"\b(safety|safe|unsafe|warning|danger\w*|caution|protective|protection|ppe|keep out of reach|"
	r"first aid|fire[- ]?(proof|resistant|retardant)|explosion|explosive|shock|injur\w*|ventilat\w*|"
	r"child[- ]?(safe|proof|resistant)|non[- ]?slip|anti[- ]?slip|reflective|high[- ]visibility|hi[- ]vis|"
	# French
	r"sécurité|securite|protect\w*|antidérapant\w*|anti[- ]dérapant\w*|haute visibilité|"
	r"réfléchissant\w*|avertissement|ignifug\w*|blessure\w*|epi)\b",
	re.IGNORECASE,
)
_CERTIFICATE_WORDS = re.compile(
	r"\b(certif\w*|approved|approval|complies|compliance|conforms?|conformity|iso\s?\d+|en\s?\d{2,}|"
	r"bs\s?\d+|iec\s?\d+|ce[- ]mark\w*|ce[- ]certified|ul[- ]listed|soncap|gsa|ghana standards|"
	r"standards authority|fda|rohs|sabs|kebs|tested to|meets the standard|to the standard|"
	# French
	r"homologu\w*|conforme\w*|norme\w*)\b",
	re.IGNORECASE,
)
# What an Editor's own text is said to name, in the message that asks for a Manager.
NAMES = {
	ELECTRICAL: "an electrical rating",
	CHEMICAL: "something about chemicals",
	SAFETY: "a safety fact",
	CERTIFICATE: "a certificate or an approval",
}
_NAME_PATTERNS = (
	(ELECTRICAL, _ELECTRICAL_WORDS),
	(CHEMICAL, _CHEMICAL_WORDS),
	(CERTIFICATE, _CERTIFICATE_WORDS),
	(SAFETY, _SAFETY_WORDS),
)


# Details of the ready-made kinds whose name does not say that a wrong answer can hurt somebody.
_BY_CODE = {"allergens": SAFETY, "diet": CERTIFICATE}


def specification_risk(attribute_name="", attribute_code="", unit="", unit_symbol=""):
	"""The kind of risk a specification carries by what it is, or an empty string."""
	for value in (unit, unit_symbol):
		if value and str(value).strip().lower() in ELECTRICAL_UNITS:
			return ELECTRICAL
	name = " ".join(part for part in (attribute_name, (attribute_code or "").replace("_", " ")) if part)
	for kind, pattern in _NAME_PATTERNS:
		if pattern.search(name):
			return kind
	return _BY_CODE.get(attribute_code, "")


def text_risk(text):
	"""The kind of risk a piece of text carries by what it says, or an empty string."""
	return text_risk_found(text)[0]


def text_risk_found(text):
	"""(kind, the words that made it so), or ("", "") when the text names nothing for a specialist.

	The words are shown to the person whose own text was marked ("18 V"), so they know what to
	take out or why a Manager is needed.
	"""
	if not text:
		return "", ""
	text = str(text)
	for kind, pattern in (
		(ELECTRICAL, _ELECTRICAL_NUMBER),
		(ELECTRICAL, _ELECTRICAL_WORDS),
		(CHEMICAL, _CHEMICAL_WORDS),
		(CERTIFICATE, _CERTIFICATE_WORDS),
		(SAFETY, _SAFETY_WORDS),
	):
		match = pattern.search(text)
		if match:
			return kind, match.group(0).strip()
	return "", ""


def combined(provider_mark, own_mark):
	"""The provider's mark if it gave one of the four, else the PIM's own."""
	provider_mark = (provider_mark or "").strip().lower()
	if provider_mark in KINDS:
		return provider_mark
	return own_mark or ""


def label(kind):
	return LABELS.get(kind or "", "")


def named(kind):
	return NAMES.get(kind or "", "")
