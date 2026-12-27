# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Places product text can be written for (D37): countries, regions and cities.

A place is one record, so a new country, city or language is a row a PIM Manager adds and never a
new product, a new field or a new release. A region is in a country; a city is in a region or a
country. What is not written for a place comes from the place it is in (`services/local_text.py`).

A place is about words only. Which company sells there, the currency, the tax and the price lists
belong to ERPNext and the Commerce Bridge (Bridge Market), and nothing here says where goods are
sold or delivered.
"""

import frappe
from frappe import _
from frappe.utils import cint, cstr

from cetech_pim.services.content import normalize_slug
from cetech_pim.services.locales import FRENCH, assert_assignable_locale, primary_locale
from cetech_pim.services.read_once import once

DOCTYPE = "PIM Place"
COUNTRY = "Country"
REGION = "Region"
CITY = "City"
MAY_BE_INSIDE = {REGION: (COUNTRY,), CITY: (REGION, COUNTRY)}

# The places Frank named on 22 Dec 2026, there from the start and switched off. A PIM Manager
# switches on the ones to write for.
STARTING_PLACES = (
	{"place_name": "Ghana", "place_kind": COUNTRY, "country": "Ghana", "french": False},
	{"place_name": "Accra", "place_kind": CITY, "parent": "ghana", "french": False},
	{"place_name": "Togo", "place_kind": COUNTRY, "country": "Togo", "french": True},
	{"place_name": "Lomé", "place_kind": CITY, "parent": "togo", "french": True},
	{"place_name": "Nigeria", "place_kind": COUNTRY, "country": "Nigeria", "french": False},
	{"place_name": "Anambra", "place_kind": REGION, "parent": "nigeria", "french": False},
)
SEEDED_KEY = "cetech_pim_places_seeded"


def set_place_code(doc):
	"""The code the shops know the place by: its names from the country down, such as `togo-lome`."""
	code = normalize_slug(doc.place_name)
	if doc.place_kind != COUNTRY and doc.parent_place:
		code = f"{doc.parent_place}-{code}"
	doc.place_code = code[:140]


def validate_place(doc):
	doc.place_name = " ".join(cstr(doc.place_name).split())
	if doc.place_kind == COUNTRY:
		doc.parent_place = None
		if not doc.country:
			frappe.throw(_("Choose which country this is."), frappe.ValidationError)
	else:
		parent = frappe.db.get_value(DOCTYPE, doc.parent_place, ["place_kind", "country"], as_dict=True)
		if not parent or parent.place_kind not in MAY_BE_INSIDE.get(doc.place_kind, ()):
			frappe.throw(
				_(
					"A region is inside a country, and a city is inside a region or a country. Choose it in Inside."
				),
				frappe.ValidationError,
			)
		doc.country = parent.country
	previous = doc.get_doc_before_save()
	if previous and previous.place_kind != doc.place_kind and _inside(doc.name):
		frappe.throw(
			_("Other places are inside this one, so its kind stays. Move them first."), frappe.ValidationError
		)
	before = {row.locale for row in previous.languages} if previous else set()
	seen = set()
	for row in doc.languages or []:
		if row.locale in seen:
			frappe.throw(
				_("{0} is in the languages twice. Remove one.").format(row.locale), frappe.ValidationError
			)
		seen.add(row.locale)
		assert_assignable_locale(row.locale, newly_assigned=row.locale not in before)
	if not seen:
		frappe.throw(_("Add at least one language."), frappe.ValidationError)
	if previous and previous.country != doc.country:
		for name in _inside(doc.name):
			frappe.db.set_value(DOCTYPE, name, "country", doc.country)
			for inner in _inside(name):
				frappe.db.set_value(DOCTYPE, inner, "country", doc.country)


def validate_shop_start(doc):
	"""The country and the language a shop's words start in (D74), both optional.

	They fill in the picker on the words page and decide nothing else: which company sells where,
	the currency and the tax stay with ERPNext and the Commerce Bridge, as said above.
	"""
	previous = doc.get_doc_before_save()
	if doc.get("shop_language"):
		assert_assignable_locale(
			doc.shop_language,
			newly_assigned=not previous or previous.get("shop_language") != doc.shop_language,
		)


def _inside(name):
	return frappe.get_all(DOCTYPE, filters={"parent_place": name}, pluck="name")


def refuse_deleting_used_place(doc):
	if _inside(doc.name) or frappe.db.exists("PIM Local Text", {"place": doc.name}):
		frappe.throw(
			_("Texts or other places use {0}, so it stays. Untick Enabled to stop using it.").format(
				doc.place_name
			),
			frappe.ValidationError,
		)


def enabled_places():
	"""The places in use, each with the places it is in, widest first in the order staff read them.

	A place inside one that is switched off is out of use too.
	"""
	return [frappe._dict(row) for row in once(("enabled_places",), _read_places)]


def _read_places():
	rows = {
		row.name: row
		for row in frappe.get_all(
			DOCTYPE,
			filters={"enabled": 1},
			fields=["name", "place_name", "place_kind", "parent_place", "country"],
		)
	}
	languages = {}
	for row in frappe.get_all(
		"PIM Required Locale",
		filters={"parenttype": DOCTYPE, "parent": ["in", list(rows) or [""]]},
		fields=["parent", "locale"],
		order_by="idx asc",
	):
		languages.setdefault(row.parent, []).append(row.locale)
	places = []
	for row in rows.values():
		chain = [row]
		while chain[-1].parent_place and len(chain) < 4:
			above = rows.get(chain[-1].parent_place)
			if not above:
				break
			chain.append(above)
		if chain[-1].place_kind != COUNTRY:
			continue
		row.languages = languages.get(row.name, [])
		row.above = [step.name for step in chain[1:]]
		row.path = [step.place_name for step in reversed(chain)]
		row.label = ", ".join(row.path)
		places.append(row)
	return sorted(places, key=lambda row: [name.lower() for name in row.path])


def language_name(locale):
	"""The language as staff say it: English, French. The place already says where."""
	name = cstr(frappe.db.get_value("Language", locale, "language_name")) or locale
	if locale == FRENCH:
		return _("French")
	return name.split("(")[0].strip()


def ensure_starting_places():
	"""Put the first places there once, switched off. A place someone removed is not put back."""
	if not frappe.db.exists("DocType", DOCTYPE) or frappe.db.get_default(SEEDED_KEY):
		return
	english = primary_locale()
	for row in STARTING_PLACES:
		if row.get("country") and not frappe.db.exists("Country", row["country"]):
			# A site whose countries are not there yet gets them at a later migrate.
			return
	french = cint(frappe.db.get_value("Language", FRENCH, "enabled"))
	for row in STARTING_PLACES:
		languages = [{"locale": english}] + ([{"locale": FRENCH}] if row["french"] and french else [])
		doc = frappe.get_doc(
			{
				"doctype": DOCTYPE,
				"place_name": row["place_name"],
				"place_kind": row["place_kind"],
				"country": row.get("country"),
				"parent_place": row.get("parent"),
				"languages": languages,
				"enabled": 0,
			}
		)
		set_place_code(doc)
		if not frappe.db.exists(DOCTYPE, doc.place_code):
			doc.insert(ignore_permissions=True)
	frappe.db.set_default(SEEDED_KEY, "1")
