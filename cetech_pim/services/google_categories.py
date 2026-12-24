# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Google's product categories, and the Google category of each product.

Google publishes its list of product categories as two text files, one line per category:
``632 - Hardware`` and ``1167 - Hardware > Tools``, after a first line naming the
version. The PIM keeps a copy of version 2021-09-21 in English and in French under
``cetech_pim/data/google_product_taxonomy/``, fetched once from Google; nothing here calls
Google. The install and every migrate load that copy into PIM Google Category, and do nothing
when the version and the count already match.

Each product (PIM Product Model) has one Google category, ``google_category``, with its
status: proposed, or confirmed by a person. A proposal comes from the category map (the
Google category a PIM Category gives its products) or from an AI proposal (``propose``, which
the AI write-up calls). A PIM Editor or Manager confirms it (``confirm``), on the product or for
ticked products in the list; a person who chooses one on the form confirms it at once. Only a
confirmed category goes into the catalogue snapshot, and changing it is a change of the product
like any other: it needs the product in Draft or Enrichment and makes an approval out of date.

Which categories may be chosen (D58). An end category, one with no category below it, is the rule
for everybody: person, category map and AI. A broader one is an exception: a person gives a reason
and a note, and a PIM Manager confirms it; the 21 at the top of the list are never taken. "No
category fits" is an answer of its own, so that it is not mistaken for "nobody has looked". A
broader category is not in the catalogue snapshot, so nothing about it holds up checking, approval
or sale. What a product already had before the rule stays until somebody changes it. Every way of
choosing goes through ``checked_choice``.
"""

import os
import re

import frappe
from frappe import _
from frappe.utils import cint, cstr, now

DOCTYPE = "PIM Google Category"
TAXONOMY_VERSION = "2021-09-21"
CATEGORY_COUNT = 5595
# How many of them have categories below them.
PARENT_COUNT = 876
DATA_FOLDER = ("data", "google_product_taxonomy")
FILES = {"en": "taxonomy-with-ids.en-US.txt", "fr": "taxonomy-with-ids.fr-FR.txt"}
SEPARATOR = " > "
_HEADER = re.compile(r"^#\s*Google_Product_Taxonomy_Version:\s*(\S+)\s*$")
_LINE = re.compile(r"^(\d+) - (.+)$")
LOADING_FLAG = "pim_loading_google_categories"


def data_file(language, folder=None):
	# Not through get_app_path for the file itself: it would turn the dashes of the name into underscores.
	return os.path.join(folder or frappe.get_app_path("cetech_pim", *DATA_FOLDER), FILES[language])


def read_taxonomy_file(path):
	"""Return the version named on the first line and ``{id: path}`` for every category line."""
	with open(path, encoding="utf-8") as handle:
		lines = handle.read().splitlines()
	if not lines:
		frappe.throw(_("Google's category file {0} is empty.").format(path), frappe.ValidationError)
	header = _HEADER.match(lines[0].strip())
	if not header:
		frappe.throw(
			_("Google's category file {0} does not start with the version of the list.").format(path),
			frappe.ValidationError,
		)
	rows = {}
	for number, line in enumerate(lines[1:], start=2):
		text = line.strip()
		if not text:
			continue
		match = _LINE.match(text)
		if not match:
			frappe.throw(
				_("Line {0} of Google's category file {1} cannot be read: {2}").format(number, path, text),
				frappe.ValidationError,
			)
		google_id = int(match.group(1))
		if google_id in rows:
			frappe.throw(
				_("Google's category file {0} has the number {1} twice.").format(path, google_id),
				frappe.ValidationError,
			)
		rows[google_id] = match.group(2).strip()
	return header.group(1), rows


def taxonomy_rows(folder=None):
	"""Google's list in both languages, checked: one version, the same numbers, every parent there.

	Read from the app's own copy, or from another ``folder`` with the same two file names.
	"""
	version, english = read_taxonomy_file(data_file("en", folder))
	version_fr, french = read_taxonomy_file(data_file("fr", folder))
	if version != version_fr:
		frappe.throw(
			_("Google's English and French category files are of different versions: {0} and {1}.").format(
				version, version_fr
			),
			frappe.ValidationError,
		)
	if set(english) != set(french):
		frappe.throw(
			_("Google's English and French category files do not hold the same categories."),
			frappe.ValidationError,
		)
	by_path = {path: google_id for google_id, path in english.items()}
	rows = []
	for google_id in sorted(english):
		path = english[google_id]
		parts = path.split(SEPARATOR)
		parent = None
		if len(parts) > 1:
			parent = by_path.get(SEPARATOR.join(parts[:-1]))
			if parent is None:
				frappe.throw(
					_("Google's category {0} ({1}) has no category above it in the file.").format(
						google_id, path
					),
					frappe.ValidationError,
				)
		path_fr = french[google_id]
		rows.append(
			{
				"name": str(google_id),
				"google_id": google_id,
				"path": path,
				"name_en": parts[-1],
				"path_fr": path_fr,
				"name_fr": path_fr.split(SEPARATOR)[-1],
				"parent_google_category": str(parent) if parent is not None else None,
				"level": len(parts),
				"has_children": 0,
				"taxonomy_version": version,
				"in_current_list": 1,
			}
		)
	above = {row["parent_google_category"] for row in rows}
	for row in rows:
		row["has_children"] = int(row["name"] in above)
	return version, rows


LOADED_FIELDS = (
	"google_id",
	"path",
	"name_en",
	"path_fr",
	"name_fr",
	"parent_google_category",
	"level",
	"has_children",
	"taxonomy_version",
	"in_current_list",
)


def google_categories_loaded(version=TAXONOMY_VERSION, count=CATEGORY_COUNT, parents=PARENT_COUNT):
	"""True when exactly this version is loaded, with this many categories in its current list.

	``parents`` are those with categories below them. A site that had the list before the PIM kept
	that has none marked, and is brought in line at its next migrate.
	"""
	if not frappe.db.table_exists(DOCTYPE):
		return False
	current = frappe.db.count(DOCTYPE, {"in_current_list": 1})
	of_version = frappe.db.count(DOCTYPE, {"in_current_list": 1, "taxonomy_version": version})
	above = frappe.db.count(DOCTYPE, {"in_current_list": 1, "has_children": 1})
	return current == count and of_version == count and above == parents


def ensure_google_categories():
	"""Load Google's categories when they are not loaded yet. Safe to run again: called at install and migrate."""
	if not frappe.db.exists("DocType", DOCTYPE):
		return {"changed": False}
	if google_categories_loaded():
		return {"changed": False}
	return load_google_categories()


def load_google_categories():
	"""Bring PIM Google Category in line with the two files.

	A category that is missing is added, one whose words differ is corrected, and one that is no
	longer in Google's list stays (products may have it) with In Google's Current List unticked.
	Returns the counts, and ``changed`` when anything was written.
	"""
	version, rows = taxonomy_rows()
	existing = {row.name: row for row in frappe.get_all(DOCTYPE, fields=["name", *LOADED_FIELDS])}
	stamp = now()
	user = frappe.session.user or "Administrator"
	missing = [row for row in rows if row["name"] not in existing]
	changed = []
	for row in rows:
		stored = existing.get(row["name"])
		if stored and any(_differs(stored.get(field), row[field]) for field in LOADED_FIELDS):
			changed.append(row)
	in_file = {row["name"] for row in rows}
	withdrawn = [
		name for name, stored in existing.items() if name not in in_file and int(stored.in_current_list or 0)
	]
	token = frappe.flags.get(LOADING_FLAG)
	frappe.flags[LOADING_FLAG] = True
	try:
		if missing:
			fields = [
				"name",
				"creation",
				"modified",
				"modified_by",
				"owner",
				"docstatus",
				"idx",
				*LOADED_FIELDS,
			]
			frappe.db.bulk_insert(
				DOCTYPE,
				fields,
				[
					[row["name"], stamp, stamp, user, user, 0, 0, *(row[field] for field in LOADED_FIELDS)]
					for row in missing
				],
			)
		for row in changed:
			frappe.db.set_value(
				DOCTYPE, row["name"], {field: row[field] for field in LOADED_FIELDS}, update_modified=True
			)
		for name in withdrawn:
			frappe.db.set_value(DOCTYPE, name, "in_current_list", 0, update_modified=True)
	finally:
		frappe.flags[LOADING_FLAG] = token
	return {
		"changed": bool(missing or changed or withdrawn),
		"version": version,
		"count": len(rows),
		"added": len(missing),
		"corrected": len(changed),
		"withdrawn": len(withdrawn),
	}


def compare_google_list(folder=None):
	"""What a newer list from Google would change here. Nothing is written.

	Run before a new list is put into the app, with the folder that holds Google's two new files::

	        bench --site <site> execute cetech_pim.services.google_categories.compare_google_list --args '["/folder"]'

	Returns the categories added, renamed, moved and withdrawn, the end categories that now have
	categories below them (``became_parents``) and the other way round (``became_ends``), and
	``products``: those whose own Google category was withdrawn or is no longer an end category.
	"""
	version, rows = taxonomy_rows(folder)
	fields = ["name", "path", "name_en", "parent_google_category", "has_children", "in_current_list"]
	stored = {row.name: row for row in frappe.get_all(DOCTYPE, fields=fields, limit=0)}
	answer = {key: [] for key in ("added", "renamed", "moved", "withdrawn", "became_parents", "became_ends")}
	for row in rows:
		old = stored.get(row["name"])
		if not old or not cint(old.in_current_list):
			answer["added"].append({"id": row["name"], "path": row["path"]})
			continue
		change = {"id": row["name"], "path": row["path"], "before": old.path}
		if (old.parent_google_category or None) != row["parent_google_category"]:
			answer["moved"].append(change)
		if old.name_en != row["name_en"]:
			answer["renamed"].append(change)
		if row["has_children"] and not cint(old.has_children):
			answer["became_parents"].append(change)
		if cint(old.has_children) and not row["has_children"]:
			answer["became_ends"].append(change)
	kept = {row["name"] for row in rows}
	answer["withdrawn"] = [
		{"id": name, "path": old.path}
		for name, old in stored.items()
		if name not in kept and cint(old.in_current_list)
	]
	look = [row["id"] for row in answer["withdrawn"] + answer["became_parents"]]
	answer["products"] = (
		frappe.get_all(
			PRODUCT,
			filters={"google_category": ["in", look]},
			fields=["name", "product_name", "google_category"],
			order_by="product_name asc",
			limit=0,
		)
		if look
		else []
	)
	answer["version"] = version
	return answer


def _differs(stored, wanted):
	if stored in (None, "") and wanted in (None, ""):
		return False
	if isinstance(wanted, int):
		try:
			return int(stored or 0) != wanted
		except TypeError, ValueError:
			return True
	return str(stored) != str(wanted)


# ---------------------------------------------------------------------------
# The Google category of a product
# ---------------------------------------------------------------------------

PRODUCT = "PIM Product Model"
CATEGORY = "PIM Category"
PROPOSED = "Proposed"
CONFIRMED = "Confirmed"
# A person looked and Google's list has nothing for it; the box is empty on purpose.
NO_CATEGORY_FITS = "No category fits"
# A PIM Manager did not take a broader category; somebody chooses again.
SENT_BACK = "Sent back"
EXACT = "Exact"
BROADER = "Broader"
REASONS = (
	"Google has no category for this kind of thing",
	"A set of several kinds, with no category for the set",
)
LONGEST_NOTE = 200
SOURCE_MAP = "Category map"
SOURCE_AI = "AI proposal"
SOURCE_PERSON = "Chosen by a person"
# What `propose` accepts as its source, written any of these ways (case, spaces, - and _ aside).
_SOURCES = {"category map": SOURCE_MAP, "map": SOURCE_MAP, "ai proposal": SOURCE_AI, "ai": SOURCE_AI}
CONFIRM_ROLES = frozenset({"PIM Editor", "PIM Manager", "System Manager"})
# Who confirms a broader category.
EXCEPTION_ROLES = frozenset({"PIM Manager", "System Manager"})
# Set by `confirm` on the product it saves, so that the rules for a person's own choice on the
# form are not applied to it.
SERVICE_FLAG = "pim_google_category_service"
# Set by `choose` on the product it saves: the person answered that no category fits.
NONE_FITS_FLAG = "pim_google_category_none_fits"
STATE_FIELDS = (
	"google_category_state",
	"google_category_fit",
	"google_category_source",
	"google_category_before",
	"google_category_proposed_by",
	"google_category_proposed_on",
	"google_category_confirmed_by",
	"google_category_confirmed_on",
)
# What a person gives with a broader category, or with "no category fits".
REASON_FIELDS = ("google_category_reason", "google_category_note")
# How many ticked products one step from the product list confirms.
PRODUCTS_AT_ONCE = 100


def has_google_category_field():
	return frappe.get_meta(PRODUCT).has_field("google_category")


def confirmed_google_category(doc):
	"""The product's Google category when a person has confirmed it, else None. What the snapshot carries.

	One confirmed as broader (D58) is not carried: Google is better told nothing than something
	vague, and a PIM Manager can then confirm it at any stage without a new approval. A parent
	confirmed before D58 has no such mark and is still carried, so no approval changed with the rule.
	"""
	if not doc or not doc.get("google_category"):
		return None
	if doc.get("google_category_state") != CONFIRMED or doc.get("google_category_fit") == BROADER:
		return None
	return doc.get("google_category")


def google_category_name(category_id, *, current=True):
	"""The record name of a Google category given by its number (632 or "632").

	A number that is not in Google's list is refused, and so, when ``current``, is one Google has
	taken out of its list.
	"""
	text = str(category_id if category_id is not None else "").strip()
	if not text.isdigit():
		frappe.throw(
			_(
				"{0} is not a Google category number. Give Google's number of the category, a whole number such as 632."
			).format(text or _("An empty value")),
			frappe.ValidationError,
		)
	name = str(int(text))
	row = frappe.db.get_value(DOCTYPE, name, ["name", "in_current_list"], as_dict=True)
	if not row:
		frappe.throw(
			_(
				"Google's list has no category {0}. Choose one from Google's list under Setup > Google Category."
			).format(name),
			frappe.ValidationError,
		)
	if current and not int(row.in_current_list or 0):
		frappe.throw(
			_(
				"Google has taken the category {0} out of its list, so it cannot be chosen any more. Choose another one."
			).format(name),
			frappe.ValidationError,
		)
	return name


def checked_choice(category_id, reason=None, note=None, *, exceptions=True):
	"""The one rule for which Google category may be chosen (D58), for every way of choosing.

	Returns ``{"category", "fit", "reason", "note"}``. An end category is taken as it is. One with
	categories below it is refused, unless ``exceptions`` and a reason and a note come with it. One
	at the top of Google's list is always refused.
	"""
	name = google_category_name(category_id)
	row = frappe.db.get_value(DOCTYPE, name, ["path", "level", "has_children"], as_dict=True)
	if not cint(row.has_children):
		return {"category": name, "fit": EXACT, "reason": None, "note": None}
	if cint(row.level) <= 1:
		frappe.throw(
			_(
				"{0} is at the top of Google's list and holds many different kinds of products. Choose one of the categories below it."
			).format(row.path),
			frappe.ValidationError,
		)
	if not exceptions:
		frappe.throw(
			_("{0} has more exact categories below it. Choose one of those.").format(row.path),
			frappe.ValidationError,
		)
	if cstr(reason).strip() not in REASONS:
		frappe.throw(
			_("Choose one of the categories below {0}, or say why none of them fits.").format(row.path),
			frappe.ValidationError,
		)
	return {"category": name, "fit": BROADER, "reason": cstr(reason).strip(), "note": _note(note)}


def _note(note):
	text = " ".join(cstr(note).split())
	if not text:
		frappe.throw(
			_("Say in a few words what the product is, so that a PIM Manager can check it."),
			frappe.ValidationError,
		)
	if len(text) > LONGEST_NOTE:
		frappe.throw(
			_("Keep the note under {0} letters. It has {1}.").format(LONGEST_NOTE, len(text)),
			frappe.ValidationError,
		)
	return text


def normalise_source(source):
	key = " ".join(str(source or "").strip().lower().replace("-", " ").replace("_", " ").split())
	if key in _SOURCES:
		return _SOURCES[key]
	frappe.throw(
		_(
			"A Google category is proposed by the category map or by an AI proposal, not by {0}. Give one of those two as the source."
		).format(source or _("an empty value")),
		frappe.ValidationError,
	)


def map_default(category):
	"""The Google category the category map gives a PIM Category, or None.

	A broader one, put into the map before D58, is not given to products.
	"""
	if not category or not frappe.get_meta(CATEGORY).has_field("google_category"):
		return None
	google = frappe.db.get_value(CATEGORY, category, "google_category")
	if not google or not is_end_category(google):
		return None
	return google


def is_end_category(name):
	"""True for a category in Google's current list with none below it."""
	row = frappe.db.get_value(DOCTYPE, name, ["has_children", "in_current_list"], as_dict=True)
	return bool(row and cint(row.in_current_list) and not cint(row.has_children))


def apply_google_category(doc):
	"""On every save of a product: keep the status honest, and propose from the category map.

	The status, its source and who confirmed it are set by the PIM only; values sent from a form
	are replaced by the stored ones. A Google category chosen or changed on the form is a
	person's own choice and is confirmed in that person's name (the review rules then decide
	whether the product may change at all). Emptying the box clears the status with it. A new
	product, or one whose primary category changes, is given the category map's Google
	category as a proposal when it has none, or when what it has is the map's proposal.
	"""
	if not frappe.get_meta(doc.doctype).has_field("google_category"):
		return
	if doc.flags.get(SERVICE_FLAG):
		return
	previous = doc.get_doc_before_save()
	given = {field: doc.get(field) for field in REASON_FIELDS}
	for field in (*STATE_FIELDS, *REASON_FIELDS):
		doc.set(field, previous.get(field) if previous else None)
	before = (previous.get("google_category") if previous else None) or None
	if doc.flags.get(NONE_FITS_FLAG):
		_set_none_fits(doc, before, given["google_category_note"])
		return
	chosen = doc.get("google_category") or None
	if chosen != before or (chosen and _gives_missing_reason(doc, given)):
		if chosen:
			_set_chosen(doc, checked_choice(chosen, *given.values()), before)
		else:
			_clear(doc, before)
		return
	primary_changed = not previous or (previous.get("primary_category") or None) != (
		doc.get("primary_category") or None
	)
	if not primary_changed or doc.get("google_category_state") in (CONFIRMED, NO_CATEGORY_FITS):
		return
	from_map = doc.get("google_category_source") == SOURCE_MAP
	if doc.get("google_category") and not from_map:
		return
	default = map_default(doc.get("primary_category"))
	if default:
		if default != doc.get("google_category"):
			_clear(doc, before)
			doc.google_category = default
			doc.google_category_state = PROPOSED
			doc.google_category_fit = EXACT
			doc.google_category_source = SOURCE_MAP
			doc.google_category_proposed_on = now()
	elif doc.get("google_category"):
		_clear(doc, before)


def _gives_missing_reason(doc, given):
	"""A reason for a broader category the product had before one was asked for, or a changed reason."""
	if not given["google_category_reason"] or doc.get("google_category_fit") == EXACT:
		return False
	return any((doc.get(field) or None) != (value or None) for field, value in given.items())


def _set_chosen(doc, choice, before):
	"""A person's own choice: an end category is confirmed with it, a broader one waits for a Manager."""
	user = frappe.session.user
	_clear(doc, before)
	doc.google_category = choice["category"]
	doc.google_category_fit = choice["fit"]
	doc.google_category_source = SOURCE_PERSON
	doc.google_category_reason = choice["reason"]
	doc.google_category_note = choice["note"]
	if choice["fit"] == BROADER:
		doc.google_category_proposed_by = user
		doc.google_category_proposed_on = now()
		if not may_confirm_exceptions(user):
			doc.google_category_state = PROPOSED
			return
	_set_confirmed(doc, user)


def _set_none_fits(doc, before, note):
	_clear(doc, before)
	doc.google_category_note = _note(note)
	doc.google_category_source = SOURCE_PERSON
	_set_confirmed(doc, frappe.session.user)
	doc.google_category_state = NO_CATEGORY_FITS


def _set_confirmed(doc, user):
	doc.google_category_state = CONFIRMED
	doc.google_category_confirmed_by = user
	doc.google_category_confirmed_on = now()


def _clear(doc, before=None):
	"""Empty the box and everything said about it, and keep what was in it before."""
	kept = before or doc.get("google_category_before")
	doc.google_category = None
	for field in (*STATE_FIELDS, *REASON_FIELDS):
		doc.set(field, None)
	doc.google_category_before = kept


def propose(product, category_id, source, *, ignore_permissions=False):
	"""Give a product a Google category as a proposal, for a person to confirm.

	``category_id`` is Google's number (632 or "632"); ``source`` is "Category map" or "AI
	proposal" (also "map" or "ai"). A product whose Google category a person has confirmed keeps
	it: the proposal is not taken, and the answer says so (``changed`` False, ``state``
	Confirmed). Only an end category can be proposed (D58). A proposal takes the place of an earlier proposal. A proposal is not a change of
	the product: it makes no approval out of date and is allowed at every stage, since only a
	confirmed category goes into the snapshot. The signed-in person must be allowed to change the
	product, unless ``ignore_permissions``.

	Returns ``{"product", "google_category", "state", "source", "changed"}``.
	"""
	name = _product_name(product)
	category = checked_choice(category_id, exceptions=False)["category"]
	source = normalise_source(source)
	if not ignore_permissions and not frappe.has_permission(PRODUCT, "write", doc=name):
		frappe.throw(
			_("Your login may not change this product. Ask a PIM Editor or a PIM Manager."),
			frappe.PermissionError,
		)
	row = frappe.db.get_value(
		PRODUCT,
		name,
		["google_category", "google_category_state", "google_category_source"],
		as_dict=True,
		for_update=True,
	)
	answer = {"product": name, "changed": False}
	if row.google_category_state == NO_CATEGORY_FITS and source == SOURCE_MAP:
		answer.update(google_category=None, state=NO_CATEGORY_FITS, source=row.google_category_source)
		return answer
	if row.google_category_state == CONFIRMED and row.google_category:
		answer.update(google_category=row.google_category, state=CONFIRMED, source=row.google_category_source)
		return answer
	answer.update(google_category=category, state=PROPOSED, source=source)
	if (
		row.google_category == category
		and row.google_category_state == PROPOSED
		and row.google_category_source == source
	):
		return answer
	frappe.db.set_value(
		PRODUCT,
		name,
		{
			"google_category": category,
			"google_category_state": PROPOSED,
			"google_category_fit": EXACT,
			"google_category_source": source,
			"google_category_before": row.google_category or None,
			"google_category_reason": None,
			"google_category_note": None,
			"google_category_proposed_by": frappe.session.user,
			"google_category_proposed_on": now(),
			"google_category_confirmed_by": None,
			"google_category_confirmed_on": None,
		},
		update_modified=True,
	)
	answer["changed"] = True
	return answer


def may_confirm(user=None):
	user = user or frappe.session.user
	if user == "Administrator":
		return True
	return bool(CONFIRM_ROLES.intersection(frappe.get_roles(user)))


def may_confirm_exceptions(user=None):
	user = user or frappe.session.user
	return user == "Administrator" or bool(EXCEPTION_ROLES.intersection(frappe.get_roles(user)))


def require_exception_confirmer(user=None):
	if not may_confirm_exceptions(user):
		frappe.throw(
			_("This category is broader than the rule allows, so a PIM Manager decides on it."),
			frappe.PermissionError,
		)


def require_confirmer(user=None):
	if not may_confirm(user):
		frappe.throw(
			_(
				"Only a PIM Editor or a PIM Manager can confirm a Google category. Ask one of them to confirm it."
			),
			frappe.PermissionError,
		)


def confirm(product, user=None, *, one_of_many=False):
	"""Confirm the product's proposed Google category in the name of ``user`` (the signed-in person).

	Only a PIM Editor or a PIM Manager may. Confirming is a change of the product, like a change
	of its brand: it is refused while the product is with a Reviewer or approved (the message says
	to reopen it), and it moves the product's revision, so an approval goes out of date. A product
	that is already confirmed is left as it is. A broader category (D58) needs its reason and a PIM
	Manager, one product at a time; it is not in the snapshot, so it is confirmed at every stage.
	Returns ``{"product", "google_category", "changed"}``.
	"""
	user = user or frappe.session.user
	require_confirmer(user)
	name = _product_name(product)
	doc = frappe.get_doc(PRODUCT, name)
	if not doc.get("google_category"):
		frappe.throw(
			_(
				"This product has no Google category to confirm. Choose one under Google Category on the product, or give its primary category one in the category map."
			),
			frappe.ValidationError,
		)
	answer = {"product": name, "google_category": doc.google_category, "changed": False}
	if doc.get("google_category_state") == CONFIRMED:
		return answer
	choice = checked_choice(
		doc.google_category, doc.get("google_category_reason"), doc.get("google_category_note")
	)
	if choice["fit"] == BROADER:
		require_exception_confirmer(user)
		if one_of_many:
			frappe.throw(
				_(
					"It has a broader category with a reason. Open the product, read the reason and confirm it there."
				),
				frappe.ValidationError,
			)
	doc.google_category_fit = choice["fit"]
	_set_confirmed(doc, user)
	doc.flags[SERVICE_FLAG] = True
	doc.save()
	answer["changed"] = True
	return answer


@frappe.whitelist(methods=["POST"])
def confirm_google_category(product):
	"""The button Confirm Google category on a product."""
	return confirm(product)


@frappe.whitelist(methods=["POST"])
def choose_google_category(product, category=None, reason=None, note=None, none_fits=0):
	"""The person's own choice from the chooser: a category, or that none fits, with a note."""
	require_confirmer()
	doc = frappe.get_doc(PRODUCT, _product_name(product))
	doc.check_permission("write")
	if cint(none_fits):
		doc.flags[NONE_FITS_FLAG] = True
	elif category and doc.google_category == cstr(category) and doc.google_category_state == PROPOSED:
		choice = checked_choice(category, reason, note)
		if choice["fit"] == EXACT:
			confirm(doc.name)
			return
	else:
		doc.google_category = category or None
	doc.google_category_reason = reason or None
	doc.google_category_note = note or None
	doc.save()


@frappe.whitelist(methods=["POST"])
def send_back_google_category(product, note):
	"""A PIM Manager does not take a broader category: the box is emptied and the note says why."""
	require_exception_confirmer()
	doc = frappe.get_doc(PRODUCT, _product_name(product))
	doc.check_permission("write")
	if doc.google_category_state != PROPOSED or doc.google_category_fit != BROADER:
		frappe.throw(
			_("This product has no broader category waiting any more. Reload the page."),
			frappe.ValidationError,
		)
	text = " ".join(cstr(note).split())
	if not text or len(text) > LONGEST_NOTE:
		frappe.throw(
			_("Say in a few words what to choose instead, in at most {0} letters.").format(LONGEST_NOTE),
			frappe.ValidationError,
		)
	asked = doc.google_category_proposed_by
	_clear(doc, doc.google_category)
	doc.google_category_state = SENT_BACK
	doc.google_category_note = text
	doc.google_category_proposed_by = asked
	doc.flags[SERVICE_FLAG] = True
	doc.save()


@frappe.whitelist(methods=["POST"])
def confirm_google_categories(products):
	"""Confirm the proposed Google category of each ticked product, each on its own.

	A product that cannot be confirmed is left out with the reason and does not stop the others.
	"""
	require_confirmer()
	names = frappe.parse_json(products) if isinstance(products, str) else products
	if not isinstance(names, list | tuple) or not names:
		frappe.throw(_("Tick the products whose Google category to confirm first."), frappe.ValidationError)
	cleaned = []
	for name in names:
		if not isinstance(name, str) or not name.strip():
			frappe.throw(
				_("Tick the products whose Google category to confirm first."), frappe.ValidationError
			)
		if name not in cleaned:
			cleaned.append(name)
	if len(cleaned) > PRODUCTS_AT_ONCE:
		frappe.throw(
			_("Confirm at most {0} products in one step. {1} are ticked.").format(
				PRODUCTS_AT_ONCE, len(cleaned)
			),
			frappe.ValidationError,
		)
	rows = []
	for name in cleaned:
		row = {"product": name, "title": _product_title(name), "ok": False, "already": False, "message": ""}
		try:
			result = confirm(name, one_of_many=True)
		except (frappe.ValidationError, frappe.PermissionError) as exc:
			frappe.clear_messages()
			row["message"] = " ".join(frappe.utils.strip_html(str(exc)).split())
		else:
			row.update(ok=True, already=not result["changed"])
		rows.append(row)
	done = [row for row in rows if row["ok"]]
	return {
		"rows": rows,
		"counts": {
			"products": len(rows),
			"confirmed": sum(1 for row in done if not row["already"]),
			"already_confirmed": sum(1 for row in done if row["already"]),
			"left_out": len(rows) - len(done),
		},
	}


@frappe.whitelist(methods=["POST"])
def propose_from_category_map():
	"""Propose the category map's Google category for every product that has none yet.

	For a PIM Editor or Manager, from the product list. Returns how many products were given a
	proposal, and how many are still without a Google category because their primary category
	has none in the map (or they have no primary category).
	"""
	if not may_confirm():
		# This step proposes; it confirms nothing (checker's W30, 30 Nov 2026).
		frappe.throw(
			_("Only a PIM Editor or a PIM Manager can propose Google categories. Ask one of them."),
			frappe.PermissionError,
		)
	return propose_missing_from_map()


def propose_missing_from_map():
	"""The bulk proposal: one statement for all products without a Google category."""
	stamp = now()
	# A person's "no category fits" is an answer, and a broader category in the map is not given on.
	wanted = """
		`tabPIM Product Model` product
		join `tabPIM Category` category on category.name = product.primary_category
		join `tabPIM Google Category` google on google.name = category.google_category
			and google.has_children = 0 and google.in_current_list = 1
	"""
	empty = """
		ifnull(product.google_category, '') = '' and ifnull(product.google_category_state, '') != %(none_fits)s
	"""
	values = {
		"proposed": PROPOSED,
		"none_fits": NO_CATEGORY_FITS,
		"exact": EXACT,
		"source": SOURCE_MAP,
		"stamp": stamp,
		"user": frappe.session.user,
	}
	proposed = frappe.db.sql(f"select count(*) from {wanted} where {empty}", values)[0][0]
	if proposed:
		frappe.db.sql(
			f"""
			update {wanted}
			set product.google_category = category.google_category,
				product.google_category_state = %(proposed)s,
				product.google_category_fit = %(exact)s,
				product.google_category_reason = null,
				product.google_category_note = null,
				product.google_category_proposed_by = %(user)s,
				product.google_category_source = %(source)s,
				product.google_category_proposed_on = %(stamp)s,
				product.google_category_confirmed_by = null,
				product.google_category_confirmed_on = null,
				product.modified = %(stamp)s,
				product.modified_by = %(user)s
			where {empty}
			""",
			values,
		)
	return {"proposed": int(proposed), "without": counts()["without"]}


def apply_category_map_change(category_doc):
	"""When a category's Google category changes, its products follow where only the map spoke.

	Products whose primary category this is, and that have no Google category or have the map's
	proposal, are given the new one as a proposal; with the map's entry emptied, the map's
	proposals are taken away. What a person confirmed, and an AI proposal, stay as they are.
	"""
	if not frappe.get_meta(CATEGORY).has_field("google_category") or not has_google_category_field():
		return
	previous = category_doc.get_doc_before_save()
	before = (previous.get("google_category") if previous else None) or None
	after = category_doc.get("google_category") or None
	if before == after:
		return
	values = {
		"category": category_doc.name,
		"proposed": PROPOSED,
		"source": SOURCE_MAP,
		"google": after,
		"exact": EXACT,
		"none_fits": NO_CATEGORY_FITS,
		"stamp": now(),
		"user": frappe.session.user,
	}
	if after:
		frappe.db.sql(
			"""
			update `tabPIM Product Model`
			set google_category = %(google)s, google_category_state = %(proposed)s,
				google_category_fit = %(exact)s, google_category_reason = null, google_category_note = null,
				google_category_source = %(source)s, google_category_proposed_on = %(stamp)s,
				google_category_proposed_by = %(user)s, google_category_confirmed_by = null, google_category_confirmed_on = null,
				modified = %(stamp)s, modified_by = %(user)s
			where primary_category = %(category)s
				and ((ifnull(google_category, '') = '' and ifnull(google_category_state, '') != %(none_fits)s)
					or (google_category_state = %(proposed)s and google_category_source = %(source)s))
			""",
			values,
		)
	else:
		frappe.db.sql(
			"""
			update `tabPIM Product Model`
			set google_category = null, google_category_state = null, google_category_source = null,
				google_category_fit = null, google_category_proposed_by = null,
				google_category_proposed_on = null, modified = %(stamp)s, modified_by = %(user)s
			where primary_category = %(category)s
				and google_category_state = %(proposed)s and google_category_source = %(source)s
			""",
			values,
		)


def validate_category_map(doc):
	"""A category's Google category must be an end category of Google's current list when it is chosen."""
	if not doc.get("google_category"):
		return
	previous = doc.get_doc_before_save()
	if previous and previous.get("google_category") == doc.get("google_category"):
		return
	doc.google_category = checked_choice(doc.google_category, exceptions=False)["category"]


# Where a product stands with Google's list, each product in exactly one, in the order looked at.
# `product` and `google` are the two tables; the words are those of Catalogue Health.
ANSWERS = {
	"No category fits": "ifnull(product.google_category, '') = '' and product.google_category_state = 'No category fits'",
	"Not chosen": "ifnull(product.google_category, '') = ''",
	"Taken out of Google's list": "ifnull(google.in_current_list, 0) = 0",
	"Broad, with no reason": "google.has_children = 1 and ifnull(product.google_category_reason, '') = ''",
	"Broad, waiting for a Manager": "google.has_children = 1 and product.google_category_state = 'Proposed'",
	"Broad, confirmed": "google.has_children = 1",
	"Proposed": "product.google_category_state = 'Proposed'",
	"Confirmed": "1 = 1",
}


def answer_sql():
	"""The SQL that says which of ANSWERS a product is in. Fixed words only, nothing from a person."""
	cases = " ".join(
		f"when {condition} then {frappe.db.escape(answer)}" for answer, condition in ANSWERS.items()
	)
	return f"case {cases} end"


def answers():
	"""How many products are in each of ANSWERS."""
	found = dict(
		frappe.db.sql(
			f"""
			select {answer_sql()} answer, count(*)
			from `tabPIM Product Model` product
			left join `tabPIM Google Category` google on google.name = product.google_category
			group by answer
			"""
		)
	)
	return {answer: cint(found.get(answer)) for answer in ANSWERS}


def counts():
	"""Products nobody has given a Google category, those with one only proposed, and confirmed."""
	if not has_google_category_field():
		return {"without": 0, "proposed": 0, "confirmed": 0}
	row = frappe.db.sql(
		"""
		select
			sum(case when ifnull(google_category, '') = '' and ifnull(google_category_state, '') != %s
				then 1 else 0 end),
			sum(case when ifnull(google_category, '') != '' and google_category_state = %s then 1 else 0 end),
			sum(case when ifnull(google_category, '') != '' and google_category_state = %s then 1 else 0 end)
		from `tabPIM Product Model`
		""",
		(NO_CATEGORY_FITS, PROPOSED, CONFIRMED),
	)[0]
	return {"without": int(row[0] or 0), "proposed": int(row[1] or 0), "confirmed": int(row[2] or 0)}


def broad_google_categories(ids):
	"""Those of these Google category numbers that have categories below them, as a set of numbers.

	For whoever writes a file for Google from a sealed copy: such a one is better left out (D58).
	"""
	names = [str(cint(value)) for value in ids or [] if cint(value)]
	if not names:
		return set()
	return {
		cint(name)
		for name in frappe.get_all(DOCTYPE, filters={"name": ["in", names], "has_children": 1}, pluck="name")
	}


def _product_name(product):
	name = product.name if hasattr(product, "name") else product
	if not isinstance(name, str) or not name or not frappe.db.exists(PRODUCT, name):
		frappe.throw(_("This product does not exist any more. Reload the page."), frappe.ValidationError)
	return name


def _product_title(name):
	if not frappe.has_permission(PRODUCT, "read", doc=name):
		return name
	return frappe.db.get_value(PRODUCT, name, "product_name") or name
