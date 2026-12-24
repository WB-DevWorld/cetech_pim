# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Names in another language (decision D20): specifications, their groups (D50), choices, units and offers.

The English name stays on the record itself: a PIM Attribute's name, a PIM Attribute Option's
label, a UOM's name (the unit in full, as staff read it on the store, D23) and an offer's name.
A PIM Name Translation holds the name of one of those records in one other language, French
first. `translated_name` returns the name in a language and falls back to English where there
is none, and says so; the catalogue snapshot of a listing in that language carries the names
it found and lists the ones that fell back (publication contract 1.4).

Who may write one: the person who may change the English name. For a specification, a choice
and a unit that is a PIM Manager (Editors read those records only); for an offer, whoever may
change the offer, a PIM Editor or Manager. The name of an offer is shown with its listings, so a
change to an offer's name in a language makes the approval of the offer's listings in that
language out of date, as a change to its English name does for every listing. The other names
are set-up words, like their English names: a change reaches the next catalogue snapshot without
a new approval.
"""

import frappe
from frappe import _

from cetech_pim.services.locales import assert_assignable_locale, primary_locale

DOCTYPE = "PIM Name Translation"
# Each record type that can be named in another language, and the field that holds its English name.
NAME_FIELDS = {
	"PIM Attribute": "attribute_name",
	"PIM Attribute Group": "group_name",
	"PIM Attribute Option": "option_label",
	"UOM": "uom_name",
	"PIM Sellable Offer": "display_label",
}
# Their English names are changed by a PIM Manager only, and so are their names in another language.
MANAGER_KINDS = frozenset({"PIM Attribute", "PIM Attribute Group", "PIM Attribute Option", "UOM"})
MANAGER_ROLES = frozenset({"PIM Manager", "System Manager"})


def translation_key(record_type, record_name, language):
	return f"{record_type}|{record_name}|{language}"


def english_name(record_type, record_name):
	"""The record's own name, which is the English one. For a choice without a label, its code."""
	field = NAME_FIELDS.get(record_type)
	if not field or not record_name:
		return None
	row = frappe.db.get_value(record_type, record_name, ["name", field], as_dict=True)
	if not row:
		return None
	text = (row.get(field) or "").strip()
	if not text and record_type == "PIM Attribute Option":
		text = (frappe.db.get_value(record_type, record_name, "option_code") or "").strip()
	return text or record_name


def language_candidates(language):
	"""fr-FR is looked up as fr-FR, then as fr; fr as fr."""
	if not language:
		return ()
	base = language.split("-", 1)[0]
	return (language,) if base == language else (language, base)


def find_translation(record_type, record_name, language):
	"""The PIM Name Translation for this record in this language (or its base language), or None."""
	if not record_name or not frappe.db.table_exists(DOCTYPE):
		return None
	for candidate in language_candidates(language):
		name = frappe.db.get_value(
			DOCTYPE,
			{"record_type": record_type, "record_name": record_name, "language": candidate},
			"name",
			order_by="modified desc",
		)
		if name:
			return name
	return None


def translated_name(record_type, record_name, language, english=None):
	"""The name of a record in a language: ``(text, fell_back)``.

	In the catalogue's main language the record's own name is the answer and nothing fell back.
	In another language it is that language's name where one is written, else the English name
	with ``fell_back`` True.
	"""
	english = english if english is not None else english_name(record_type, record_name)
	if record_type == "UOM":
		english = unit_word(record_name) or english
	if not language or language == primary_locale():
		return english, False
	name = find_translation(record_type, record_name, language)
	if name:
		text = (frappe.db.get_value(DOCTYPE, name, "translated_name") or "").strip()
		if text:
			return text, False
	return english, True


def name_in(record_type, record_name, language, english=None):
	"""Only the text of `translated_name`."""
	return translated_name(record_type, record_name, language, english=english)[0]


def unit_word(uom):
	"""The word customers read for a unit in the catalogue's main language (D23), or None.

	Some ERPNext unit names are not customer words (``Nos``) or use another spelling
	(``Millimeter``). A PIM Manager writes the customer's word as a PIM Name Translation of the
	unit in the main language; the unit itself, its ERPNext name, is never changed. Only units
	may have such a word: a specification, a choice or an offer is renamed on the record itself.
	"""
	if not uom:
		return None
	name = find_translation("UOM", uom, primary_locale())
	if not name:
		return None
	return (frappe.db.get_value(DOCTYPE, name, "translated_name") or "").strip() or None


def validate_name_translation(doc):
	if doc.record_type not in NAME_FIELDS:
		frappe.throw(
			_(
				"A name in another language is kept for a specification, a group of specifications, a choice, a unit or an offer only. Choose one of these under Name Of."
			),
			frappe.ValidationError,
		)
	if not doc.record_name or not frappe.db.exists(doc.record_type, doc.record_name):
		frappe.throw(
			_("Choose the {0} this name is for under Which One.").format(_kind(doc.record_type)),
			frappe.ValidationError,
		)
	previous = doc.get_doc_before_save()
	language_changed = not previous or previous.language != doc.language
	assert_assignable_locale(doc.language, newly_assigned=doc.is_new() or language_changed)
	if doc.language == primary_locale() and doc.record_type != "UOM":
		frappe.throw(
			_(
				"The English name is the one on the {0} itself; change it there. Here choose another language, such as fr for French."
			).format(_kind(doc.record_type)),
			frappe.ValidationError,
		)
	doc.translated_name = " ".join((doc.translated_name or "").split())
	if not doc.translated_name:
		frappe.throw(_("Write the name in this language."), frappe.ValidationError)
	_require_writer(doc)
	if previous and previous.record_type in NAME_FIELDS and previous.record_name:
		if (previous.record_type, previous.record_name) != (doc.record_type, doc.record_name):
			_require_writer(previous)
	doc.english_name = english_name(doc.record_type, doc.record_name)
	doc.translation_key = translation_key(doc.record_type, doc.record_name, doc.language)
	existing = frappe.db.get_value(
		DOCTYPE, {"translation_key": doc.translation_key}, ["name", "translated_name"], as_dict=True
	)
	if existing and existing.name != doc.name:
		frappe.throw(
			_("{0} already has a name in the language {1}: {2}. Open that one and change it there.").format(
				doc.english_name, doc.language, existing.translated_name
			),
			frappe.ValidationError,
		)


def _kind(record_type):
	return {
		"PIM Attribute": _("specification"),
		"PIM Attribute Group": _("group of specifications"),
		"PIM Attribute Option": _("choice"),
		"UOM": _("unit"),
		"PIM Sellable Offer": _("offer"),
	}.get(record_type, _("record"))


def _require_writer(doc):
	if frappe.session.user == "Administrator":
		return
	if doc.record_type in MANAGER_KINDS:
		if MANAGER_ROLES.intersection(frappe.get_roles()):
			return
		frappe.throw(
			_(
				"The name of a specification, a group, a choice or a unit in another language is written by a PIM Manager, as its English name is. Ask a PIM Manager to write it."
			),
			frappe.PermissionError,
		)
	if not frappe.has_permission(doc.record_type, "write", doc=doc.record_name):
		frappe.throw(
			_(
				"Your login may not change this offer, so it may not name it in another language either. Ask a PIM Editor or a PIM Manager."
			),
			frappe.PermissionError,
		)


def after_change(doc, deleting=False):
	"""An offer's name in a language is shown with its listings in that language: their approval goes out of date."""
	from cetech_pim.services.review import bump_listing_revision

	if not frappe.db.exists("DocType", "PIM Listing"):
		return
	targets = set()
	previous = None if deleting else doc.get_doc_before_save()
	if (
		not deleting
		and previous
		and (previous.translated_name or "") == (doc.translated_name or "")
		and (
			previous.record_type,
			previous.record_name,
			previous.language,
		)
		== (doc.record_type, doc.record_name, doc.language)
	):
		return
	for row in (doc, previous):
		if row and row.record_type == "PIM Sellable Offer" and row.record_name and row.language:
			targets.add((row.record_name, row.language))
	out_of_date = []
	for offer, language in sorted(targets):
		for listing in frappe.get_all(
			"PIM Listing",
			filters={"sellable_offer": offer, "locale": ["in", list(_languages_using(language))]},
			fields=["name", "listing_title", "editorial_state", "approval_current"],
		):
			bump_listing_revision(listing.name)
			if listing.editorial_state == "Approved" and listing.approval_current:
				if not frappe.db.get_value("PIM Listing", listing.name, "approval_current"):
					out_of_date.append(listing.listing_title or listing.name)
	if not out_of_date:
		return
	message = listings_out_of_date_message(out_of_date)
	if deleting:
		frappe.msgprint(message, title=_("Approved, then changed"), indicator="orange")
	else:
		# Shown at the top of the form once the save is back (pim_name_translations.js). A message box
		# opened by the save of a new record is emptied by Frappe as the page moves to the saved
		# record's address (seen on lane5.localhost, 30 Nov 2026), so the form carries it instead.
		# Frappe empties the record's onload data after the save and then runs `onload` again
		# (frappe/desk/form/save.py, savedocs), so the sentence waits on the record's flags.
		doc.flags[OUT_OF_DATE_KEY] = message


# Where the sentence travels back to the form with the saved record.
OUT_OF_DATE_KEY = "listings_out_of_date"


def carry_out_of_date_message(doc):
	"""From the controller's onload: hand the sentence of this save to the form, once."""
	message = doc.flags.get(OUT_OF_DATE_KEY)
	if message:
		doc.set_onload(OUT_OF_DATE_KEY, message)


def listings_out_of_date_message(titles):
	"""Which approved listings this name put out of date, and who acts (checker's W28, 30 Nov 2026).

	In the words the listing's own panel uses: approved, then changed; a PIM Manager reopens it.
	"""
	titles = sorted({frappe.utils.escape_html(title) for title in titles})
	if len(titles) == 1:
		message = _(
			"The approved listing {0} uses the offer's name in this language, so it was approved, then changed. A PIM Manager reopens it with Actions → Reopen, so that it is reviewed and approved again."
		).format(titles[0])
	else:
		message = _(
			"{0} approved listings use the offer's name in this language, so each was approved, then changed: {1}. A PIM Manager reopens each with Actions → Reopen, so that it is reviewed and approved again."
		).format(len(titles), ", ".join(titles))
	return message


def _languages_using(language):
	"""A name written for fr is used by listings in fr and in fr-FR, fr-CA and so on."""
	codes = {language}
	if "-" not in language:
		codes.update(frappe.get_all("Language", filters={"name": ["like", f"{language}-%"]}, pluck="name"))
	return codes


def delete_translations_of(record_type, record_name):
	"""When a record is deleted, its names in other languages go with it."""
	if not record_name or not frappe.db.table_exists(DOCTYPE):
		return
	for name in frappe.get_all(
		DOCTYPE, filters={"record_type": record_type, "record_name": record_name}, pluck="name"
	):
		frappe.delete_doc(DOCTYPE, name, ignore_permissions=True, force=True)


def delete_unit_translations(doc, method=None):
	"""Hook on UOM: a unit deleted in ERPNext takes its names in other languages with it."""
	delete_translations_of("UOM", doc.name)


class NameBook:
	"""The names a catalogue snapshot uses, in the listing's language, and the ones that fell back.

	Built once for each payload. In the catalogue's main language every name is the record's own
	and nothing falls back.
	"""

	def __init__(self, language, read=None):
		self.language = language
		self.primary = primary_locale()
		self.read = read
		self._fell_back = {}

	@property
	def translating(self):
		return bool(self.language) and self.language != self.primary

	def _name(self, record_type, record_name, english, entry):
		if not self.translating or not record_name:
			return english
		name = find_translation(record_type, record_name, self.language)
		if name:
			row = self.read(DOCTYPE, name) if self.read else frappe.get_doc(DOCTYPE, name)
			text = ((row.translated_name if row else "") or "").strip()
			if text:
				return text
		entry = dict(entry, name=english)
		self._fell_back[tuple(sorted((key, str(value)) for key, value in entry.items()))] = entry
		return english

	def attribute(self, meta):
		return self._name(
			"PIM Attribute",
			meta.name,
			meta.attribute_name,
			{"kind": "attribute", "code": meta.attribute_code},
		)

	def option(self, option, attribute_code, english):
		if not option or english is None:
			return english
		return self._name(
			"PIM Attribute Option",
			option.name,
			english,
			{"kind": "option", "code": option.option_code, "attribute_code": attribute_code},
		)

	def unit(self, uom):
		"""The unit's name in the listing's language; in the main language the customer's word (D23)."""
		if not uom:
			return None
		english = self._unit_word(uom) or uom
		return self._name("UOM", uom, english, {"kind": "unit", "code": uom})

	def _unit_word(self, uom):
		name = find_translation("UOM", uom, self.primary)
		if not name:
			return None
		row = self.read(DOCTYPE, name) if self.read else frappe.get_doc(DOCTYPE, name)
		return ((row.translated_name if row else "") or "").strip() or None

	def offer(self, offer):
		return self._name(
			"PIM Sellable Offer", offer.name, offer.display_label, {"kind": "offer", "code": offer.offer_code}
		)

	def summary(self):
		"""The `names` part of the payload."""
		fell_back = sorted(
			self._fell_back.values(),
			key=lambda entry: (
				entry["kind"],
				entry.get("attribute_code") or "",
				str(entry.get("code") or ""),
			),
		)
		return {"language": self.language, "fallback_language": self.primary, "fell_back": fell_back}
