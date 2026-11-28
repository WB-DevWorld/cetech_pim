# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Google's product categories, and the Google category of each product.

Google publishes its list of product categories as two text files, one line per category:
``632 - Hardware`` and ``1167 - Hardware > Tools > Drills``, after a first line naming the
version. The PIM keeps a copy of version 2021-09-21 in English and in French under
``cetech_pim/data/google_product_taxonomy/``, fetched once from Google; nothing here calls
Google. The install and every migrate load that copy into PIM Google Category, and do nothing
when the version and the count already match.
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
