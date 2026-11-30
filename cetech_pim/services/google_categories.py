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
"""

import os
import re

import frappe
from frappe import _
from frappe.utils import now

DOCTYPE = "PIM Google Category"
TAXONOMY_VERSION = "2021-09-21"
CATEGORY_COUNT = 5595
DATA_FOLDER = ("data", "google_product_taxonomy")
FILES = {"en": "taxonomy-with-ids.en-US.txt", "fr": "taxonomy-with-ids.fr-FR.txt"}
SEPARATOR = " > "
_HEADER = re.compile(r"^#\s*Google_Product_Taxonomy_Version:\s*(\S+)\s*$")
_LINE = re.compile(r"^(\d+) - (.+)$")
LOADING_FLAG = "pim_loading_google_categories"


def data_file(language):
	# Not through get_app_path for the file itself: it would turn the dashes of the name into underscores.
	return os.path.join(frappe.get_app_path("cetech_pim", *DATA_FOLDER), FILES[language])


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


def taxonomy_rows():
	"""Google's list in both languages, checked: one version, the same numbers, every parent there."""
	version, english = read_taxonomy_file(data_file("en"))
	version_fr, french = read_taxonomy_file(data_file("fr"))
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
				"taxonomy_version": version,
				"in_current_list": 1,
			}
		)
	return version, rows


LOADED_FIELDS = (
	"google_id",
	"path",
	"name_en",
	"path_fr",
	"name_fr",
	"parent_google_category",
	"level",
	"taxonomy_version",
	"in_current_list",
)


def google_categories_loaded(version=TAXONOMY_VERSION, count=CATEGORY_COUNT):
	"""True when exactly this version is loaded, with this many categories in its current list."""
	if not frappe.db.table_exists(DOCTYPE):
		return False
	current = frappe.db.count(DOCTYPE, {"in_current_list": 1})
	of_version = frappe.db.count(DOCTYPE, {"in_current_list": 1, "taxonomy_version": version})
	return current == count and of_version == count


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


def _differs(stored, wanted):
	if stored in (None, "") and wanted in (None, ""):
		return False
	if isinstance(wanted, int):
		try:
			return int(stored or 0) != wanted
		except (TypeError, ValueError):
			return True
	return str(stored) != str(wanted)


# ---------------------------------------------------------------------------
# The Google category of a product
# ---------------------------------------------------------------------------

PRODUCT = "PIM Product Model"
CATEGORY = "PIM Category"
PROPOSED = "Proposed"
CONFIRMED = "Confirmed"
SOURCE_MAP = "Category map"
SOURCE_AI = "AI proposal"
SOURCE_PERSON = "Chosen by a person"
# What `propose` accepts as its source, written any of these ways (case, spaces, - and _ aside).
_SOURCES = {"category map": SOURCE_MAP, "map": SOURCE_MAP, "ai proposal": SOURCE_AI, "ai": SOURCE_AI}
CONFIRM_ROLES = frozenset({"PIM Editor", "PIM Manager", "System Manager"})
# Set by `confirm` on the product it saves, so that the rules for a person's own choice on the
# form are not applied to it.
SERVICE_FLAG = "pim_google_category_service"
STATE_FIELDS = (
	"google_category_state",
	"google_category_source",
	"google_category_proposed_on",
	"google_category_confirmed_by",
	"google_category_confirmed_on",
)
# How many ticked products one step from the product list confirms.
PRODUCTS_AT_ONCE = 100


def has_google_category_field():
	return frappe.get_meta(PRODUCT).has_field("google_category")


def confirmed_google_category(doc):
	"""The product's Google category when a person has confirmed it, else None. What the snapshot carries."""
	if not doc or not doc.get("google_category"):
		return None
	if doc.get("google_category_state") != CONFIRMED:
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
	"""The Google category the category map gives a PIM Category, or None."""
	if not category or not frappe.get_meta(CATEGORY).has_field("google_category"):
		return None
	return frappe.db.get_value(CATEGORY, category, "google_category") or None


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
	for field in STATE_FIELDS:
		doc.set(field, previous.get(field) if previous else None)
	before = (previous.get("google_category") if previous else None) or None
	chosen = doc.get("google_category") or None
	if chosen != before:
		if chosen:
			doc.google_category = google_category_name(chosen)
			_set_confirmed(doc, frappe.session.user, SOURCE_PERSON)
		else:
			_clear(doc)
		return
	primary_changed = not previous or (previous.get("primary_category") or None) != (
		doc.get("primary_category") or None
	)
	if not primary_changed or doc.get("google_category_state") == CONFIRMED:
		return
	from_map = doc.get("google_category_source") == SOURCE_MAP
	if doc.get("google_category") and not from_map:
		return
	default = map_default(doc.get("primary_category"))
	if default:
		if default != doc.get("google_category"):
			doc.google_category = default
			doc.google_category_state = PROPOSED
			doc.google_category_source = SOURCE_MAP
			doc.google_category_proposed_on = now()
	elif doc.get("google_category"):
		_clear(doc)


def _set_confirmed(doc, user, source=None):
	doc.google_category_state = CONFIRMED
	if source:
		doc.google_category_source = source
		doc.google_category_proposed_on = None
	doc.google_category_confirmed_by = user
	doc.google_category_confirmed_on = now()


def _clear(doc):
	doc.google_category = None
	for field in STATE_FIELDS:
		doc.set(field, None)


def propose(product, category_id, source, *, ignore_permissions=False):
	"""Give a product a Google category as a proposal, for a person to confirm.

	``category_id`` is Google's number (632 or "632"); ``source`` is "Category map" or "AI
	proposal" (also "map" or "ai"). A product whose Google category a person has confirmed keeps
	it: the proposal is not taken, and the answer says so (``changed`` False, ``state``
	Confirmed). A proposal takes the place of an earlier proposal. A proposal is not a change of
	the product: it makes no approval out of date and is allowed at every stage, since only a
	confirmed category goes into the snapshot. The signed-in person must be allowed to change the
	product, unless ``ignore_permissions``.

	Returns ``{"product", "google_category", "state", "source", "changed"}``.
	"""
	name = _product_name(product)
	category = google_category_name(category_id)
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
			"google_category_source": source,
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


def require_confirmer(user=None):
	if not may_confirm(user):
		frappe.throw(
			_(
				"Only a PIM Editor or a PIM Manager can confirm a Google category. Ask one of them to confirm it."
			),
			frappe.PermissionError,
		)


def confirm(product, user=None):
	"""Confirm the product's proposed Google category in the name of ``user`` (the signed-in person).

	Only a PIM Editor or a PIM Manager may. Confirming is a change of the product, like a change
	of its brand: it is refused while the product is with a Reviewer or approved (the message says
	to reopen it), and it moves the product's revision, so an approval goes out of date. A product
	that is already confirmed is left as it is. Returns ``{"product", "google_category", "changed"}``.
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
			result = confirm(name)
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
	proposed = frappe.db.sql(
		"""
		select count(*)
		from `tabPIM Product Model` product
		join `tabPIM Category` category on category.name = product.primary_category
		where ifnull(product.google_category, '') = '' and ifnull(category.google_category, '') != ''
		"""
	)[0][0]
	if proposed:
		frappe.db.sql(
			"""
			update `tabPIM Product Model` product
			join `tabPIM Category` category on category.name = product.primary_category
			set product.google_category = category.google_category,
				product.google_category_state = %(proposed)s,
				product.google_category_source = %(source)s,
				product.google_category_proposed_on = %(stamp)s,
				product.google_category_confirmed_by = null,
				product.google_category_confirmed_on = null,
				product.modified = %(stamp)s,
				product.modified_by = %(user)s
			where ifnull(product.google_category, '') = '' and ifnull(category.google_category, '') != ''
			""",
			{"proposed": PROPOSED, "source": SOURCE_MAP, "stamp": stamp, "user": frappe.session.user},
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
		"stamp": now(),
		"user": frappe.session.user,
	}
	if after:
		frappe.db.sql(
			"""
			update `tabPIM Product Model`
			set google_category = %(google)s, google_category_state = %(proposed)s,
				google_category_source = %(source)s, google_category_proposed_on = %(stamp)s,
				google_category_confirmed_by = null, google_category_confirmed_on = null,
				modified = %(stamp)s, modified_by = %(user)s
			where primary_category = %(category)s
				and (ifnull(google_category, '') = ''
					or (google_category_state = %(proposed)s and google_category_source = %(source)s))
			""",
			values,
		)
	else:
		frappe.db.sql(
			"""
			update `tabPIM Product Model`
			set google_category = null, google_category_state = null, google_category_source = null,
				google_category_proposed_on = null, modified = %(stamp)s, modified_by = %(user)s
			where primary_category = %(category)s
				and google_category_state = %(proposed)s and google_category_source = %(source)s
			""",
			values,
		)


def validate_category_map(doc):
	"""A category's Google category must be in Google's current list when it is chosen."""
	if not doc.get("google_category"):
		return
	previous = doc.get_doc_before_save()
	if previous and previous.get("google_category") == doc.get("google_category"):
		return
	doc.google_category = google_category_name(doc.google_category)


def counts():
	"""For Catalogue Health: products with no Google category, with one only proposed, and confirmed."""
	if not has_google_category_field():
		return {"without": 0, "proposed": 0, "confirmed": 0}
	row = frappe.db.sql(
		"""
		select
			sum(case when ifnull(google_category, '') = '' then 1 else 0 end),
			sum(case when ifnull(google_category, '') != '' and google_category_state = %s then 1 else 0 end),
			sum(case when ifnull(google_category, '') != '' and google_category_state = %s then 1 else 0 end)
		from `tabPIM Product Model`
		""",
		(PROPOSED, CONFIRMED),
	)[0]
	return {"without": int(row[0] or 0), "proposed": int(row[1] or 0), "confirmed": int(row[2] or 0)}


def _product_name(product):
	name = product.name if hasattr(product, "name") else product
	if not isinstance(name, str) or not name or not frappe.db.exists(PRODUCT, name):
		frappe.throw(_("This product does not exist any more. Reload the page."), frappe.ValidationError)
	return name


def _product_title(name):
	if not frappe.has_permission(PRODUCT, "read", doc=name):
		return name
	return frappe.db.get_value(PRODUCT, name, "product_name") or name
