# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Ready-made kinds of product: a PIM Manager picks one and staff are asked the right questions (D52).

``cetech_pim/data/product_kinds/`` holds two lists that ship with the PIM:

- ``details.json``: every detail a product can have, with its type, units or choices, and the
  line staff read under the box.
- ``kinds.json``: every kind of product, the Google categories it stands for, which details it
  must have, which are good to have, what its versions differ by, and what to watch for.

Together the kinds stand for every category in Google's list. Nothing of them is on a site until a
Manager adds one: that makes a PIM Product Family with its specifications and choices. From then on
they are ordinary records, changed like any other, and a later release of the lists never touches them.
The family remembers which kind and which edition of the list it came from, so that a Manager can
compare it with a newer one (`compare_with_newest`, D56).

A specification the site already has is used as it is. Only units and choices it lacks are added.
One with the same code but another type is left alone, and the kind is made without it: the preview
says so before anything is saved. There is one exception (D69): a specification that is a text here and
a list of choices in the newest list is used as the text it is, because products hold values in it.
"""

import json
import os
from functools import lru_cache

import frappe
from frappe import _
from frappe.utils import cint, cstr

from cetech_pim.services.attributes import SELECT_TYPES
from cetech_pim.services.google_categories import SEPARATOR
from cetech_pim.services.same_moment import back_to

DATA_FOLDER = ("data", "product_kinds")
CONDITION = "condition"
# Where staff write what they meant by the choice Other, for every list at once (D69).
FURTHER_DETAILS = "further_details"
OTHER = "other"
SAVEPOINT = "pim_product_kind"


@lru_cache(maxsize=2)
def _read(filename):
	path = os.path.join(frappe.get_app_path("cetech_pim", *DATA_FOLDER), filename)
	with open(path, encoding="utf-8") as handle:
		return json.load(handle)


def detail_groups():
	return _read("details.json")["groups"]


def details():
	"""``{code: detail}`` for every detail in the list."""
	return {row["code"]: row for row in _read("details.json")["details"]}


def edition():
	"""The date of the list of kinds, raised by whoever changes what a kind asks (test_product_kinds)."""
	return _read("kinds.json")["edition"]


def kinds():
	"""``{code: kind}`` for every ready-made kind."""
	return {row["code"]: row for row in _read("kinds.json")["kinds"]}


def kind_for_google_path(path, id_by_path):
	"""The kind that stands for a Google category: its own, or that of the nearest category above it."""
	owners = {google_id: kind["code"] for kind in kinds().values() for google_id in kind["google"]}
	while path:
		owner = owners.get(id_by_path.get(path))
		if owner:
			return owner
		path = path.rpartition(SEPARATOR)[0]
	return None


def kind_details(kind, used=False):
	"""The kind's details in order: ``[{code, required, variant_dimension}]``, each one once."""
	required = list(kind["required"])
	recommended = [*kind["recommended"], *kind["versions"]]
	if used and kind.get("used"):
		# What is sold used has to say so. The rest is asked for, not demanded.
		required = [CONDITION, *required]
		recommended = [*recommended, *kind["used"]]
	rows, seen = [], set()
	for code in [*required, *recommended]:
		if code in seen:
			continue
		seen.add(code)
		rows.append(
			{
				"code": code,
				"required": cint(code in required),
				"variant_dimension": cint(code in kind["versions"]),
			}
		)
	return rows


def _stays_text(attribute, detail):
	"""A text on this site that the list now gives choices for. It stays a text: values may be held in it."""
	return attribute.data_type == "Text" and detail["type"] in SELECT_TYPES


def _require_manager():
	roles = set(frappe.get_roles())
	if frappe.session.user != "Administrator" and not roles.intersection({"PIM Manager", "System Manager"}):
		frappe.throw(
			_("Only a PIM Manager can use the ready-made kinds. Ask a PIM Manager."), frappe.PermissionError
		)


def _kind(code):
	kind = kinds().get(cstr(code))
	if not kind:
		frappe.throw(
			_("This kind of product is not in the ready-made list. Search for it again."),
			frappe.ValidationError,
		)
	return kind


@frappe.whitelist()
def search_kinds(text=None):
	"""Ready-made kinds that fit the words typed, best first. Without words, all of them by name."""
	_require_manager()
	added = set(frappe.get_all("PIM Product Family", pluck="name"))
	return [
		{"code": kind["code"], "name": kind["name"], "added": kind["code"] in added}
		for kind in known_by(text)
	]


def known_by(text=None):
	"""The ready-made kinds that fit the words typed, best first. Without words, all of them by name."""
	words = cstr(text).lower().split()
	found = []
	for kind in kinds().values():
		rank = _rank(kind, words)
		if rank is not None:
			found.append((rank, kind["name"], kind))
	if words:
		by_category = _kinds_by_google_words(words)
		known = {kind["code"] for _rank_, _name, kind in found}
		found.extend((3, kinds()[code]["name"], kinds()[code]) for code in by_category if code not in known)
	found.sort(key=lambda row: row[:2])
	return [kind for _rank_, _name, kind in found]


def _rank(kind, words):
	name = kind["name"].lower()
	if all(word in name for word in words):
		return 0
	text = f"{name} {kind['words']}".lower()
	if all(word in text for word in words):
		return 1
	# Staff type "drills" where the list has "drill".
	if all(word.rstrip("s") in text for word in words):
		return 2
	return None


def _kinds_by_google_words(words):
	"""Kinds whose Google categories hold all the words, for what the kind's own words do not name."""
	table = frappe.qb.DocType("PIM Google Category")
	query = frappe.qb.from_(table).select(table.path).limit(200)
	for word in words:
		query = query.where(table.path.like(f"%{word.rstrip('s')}%"))
	paths = [row[0] for row in query.run()]
	if not paths:
		return []
	return list(dict.fromkeys(filter(None, kinds_for_paths(paths).values())))


def kinds_for_paths(paths):
	"""``{path: code}`` of the kind that stands for each of these Google categories, or None."""
	above = {
		SEPARATOR.join(path.split(SEPARATOR)[:depth])
		for path in paths
		for depth in range(1, path.count(SEPARATOR) + 2)
	}
	ids = {
		row.path: cint(row.google_id)
		for row in frappe.get_all(
			"PIM Google Category",
			filters={"path": ["in", list(above) or [""]]},
			fields=["path", "google_id"],
			limit=0,
		)
	}
	return {path: kind_for_google_path(path, ids) for path in paths}


@frappe.whitelist()
def preview_kind(kind, used=0):
	"""What adding this kind would make. Saves nothing."""
	_require_manager()
	kind = _kind(kind)
	plan = _plan(kind, cint(used))
	return {
		"code": kind["code"],
		"name": kind["name"],
		"added": bool(frappe.db.exists("PIM Product Family", kind["code"])),
		"can_be_used": bool(kind.get("used")),
		"note": kind.get("note") or "",
		"photos": kind.get("photos") or [],
		"details": [
			{
				"label": row["label"],
				"help": row["detail"]["help"],
				"required": row["required"],
				"variant_dimension": row["variant_dimension"],
				"state": row["state"],
				"adds": row["adds"],
				"stays_text": row["stays_text"],
			}
			for row in plan["rows"]
		],
		"left_out": plan["left_out"],
		"missing_units": plan["missing_units"],
	}


def _plan(kind, used):
	"""What is there already, what will be made, and what has to be left out."""
	catalogue = details()
	rows = kind_details(kind, used)
	codes = [row["code"] for row in rows]
	existing = {
		row.name: row
		for row in frappe.get_all(
			"PIM Attribute",
			filters={"name": ["in", codes]},
			fields=["name", "attribute_name", "data_type", "enabled"],
		)
	}
	units = {unit for code in codes for unit in catalogue[code].get("units") or []}
	known_units = set(
		frappe.get_all("UOM", filters={"name": ["in", list(units) or [""]], "enabled": 1}, pluck="name")
	)
	plan = {"rows": [], "left_out": [], "missing_units": sorted(units - known_units)}
	for row in rows:
		detail = catalogue[row["code"]]
		wanted_units = [unit for unit in detail.get("units") or [] if unit in known_units]
		attribute = existing.get(row["code"])
		stays_text = bool(attribute) and _stays_text(attribute, detail)
		fits = attribute and (attribute.data_type == detail["type"] or stays_text)
		if attribute and not (fits and cint(attribute.enabled)):
			plan["left_out"].append(
				{
					"label": attribute.attribute_name,
					"reason": _("It is switched off here.")
					if fits
					else _("It is filled in another way here."),
				}
			)
			continue
		if not attribute and detail.get("units") and not wanted_units:
			# Without one of its units the box would take any unit at all.
			plan["left_out"].append({"label": detail["name"], "reason": _("Its units are not in ERPNext.")})
			continue
		options, adds = [] if stays_text else detail.get("options") or [], []
		if attribute:
			wanted_units = _lacking_units(row["code"], wanted_units)
			options = _lacking_options(row["code"], options)
			adds = [*wanted_units, *(label for _code, label in options)]
		plan["rows"].append(
			{
				**row,
				"detail": detail,
				"label": attribute.attribute_name if attribute else detail["name"],
				"state": "used" if attribute else "new",
				"units": wanted_units,
				"options": options,
				"adds": adds,
				"stays_text": stays_text,
			}
		)
	return plan


def _lacking_units(attribute, wanted):
	held = frappe.get_all(
		"PIM Attribute Unit", filters={"parent": attribute, "parenttype": "PIM Attribute"}, pluck="uom"
	)
	# No units named means every unit is allowed already.
	return [unit for unit in wanted if unit not in held] if held else []


def _lacking_options(attribute, wanted):
	held = frappe.get_all(
		"PIM Attribute Option", filters={"attribute": attribute}, fields=["option_code", "option_label"]
	)
	codes = {row.option_code for row in held}
	labels = {cstr(row.option_label).strip().casefold() for row in held}
	return [(code, label) for code, label in wanted if code not in codes and label.casefold() not in labels]


@frappe.whitelist(methods=["POST"])
def add_kind(kind, used=0):
	"""Make the family with its specifications and choices. All of it, or nothing."""
	_require_manager()
	kind = _kind(kind)
	if frappe.db.exists("PIM Product Family", kind["code"]):
		frappe.throw(
			_("{0} is here already. Open it in Product Families to change it.").format(
				frappe.db.get_value("PIM Product Family", kind["code"], "family_name")
			),
			frappe.ValidationError,
		)
	frappe.db.savepoint(SAVEPOINT)
	try:
		plan = _plan(kind, cint(used))
		for row in plan["rows"]:
			_ensure_attribute(row)
		family = _make_family(kind, plan["rows"])
	except Exception as exc:
		back_to(SAVEPOINT, exc)
		raise
	return {
		"family": family.name,
		"name": family.family_name,
		"details": len(plan["rows"]),
		"made": sum(1 for row in plan["rows"] if row["state"] == "new"),
		"left_out": plan["left_out"],
	}


def _ensure_attribute(row):
	detail = row["detail"]
	if row["state"] == "new":
		frappe.get_doc(
			{
				"doctype": "PIM Attribute",
				"attribute_code": detail["code"],
				"attribute_name": detail["name"],
				"attribute_group": _ensure_group(detail["group"]),
				"data_type": detail["type"],
				"description": detail["help"],
				"enabled": 1,
				"allowed_units": [{"uom": unit} for unit in row["units"]],
			}
		).insert()
	elif row["units"]:
		attribute = frappe.get_doc("PIM Attribute", detail["code"])
		for unit in row["units"]:
			attribute.append("allowed_units", {"uom": unit})
		attribute.save()
	if detail["type"] in SELECT_TYPES and row["options"]:
		order = cint(
			frappe.db.get_value(
				"PIM Attribute Option",
				{"attribute": detail["code"]},
				"sort_order",
				order_by="sort_order desc",
			)
		)
		for code, label in row["options"]:
			order += 10
			frappe.get_doc(
				{
					"doctype": "PIM Attribute Option",
					"attribute": detail["code"],
					"option_code": code,
					"option_label": label,
					"sort_order": order,
					"enabled": 1,
				}
			).insert()


def _ensure_group(code):
	if not frappe.db.exists("PIM Attribute Group", code):
		order = [group["code"] for group in detail_groups()].index(code)
		frappe.get_doc(
			{
				"doctype": "PIM Attribute Group",
				"group_code": code,
				"group_name": detail_groups()[order]["name"],
				"sort_order": (order + 1) * 10,
				"enabled": 1,
			}
		).insert()
	return code


def _make_family(kind, rows):
	return frappe.get_doc(
		{
			"doctype": "PIM Product Family",
			"family_code": kind["code"],
			"family_name": kind["name"],
			"description": _description(kind),
			"enabled": 1,
			"ready_made_kind": kind["code"],
			"ready_made_edition": edition(),
			"logistics_profile": kind.get("logistics"),
			# A tick makes the answer Yes. What the list does not tick stays unanswered, never No (D55).
			"fragile": cint(kind.get("fragile")),
			"contains_battery": cint(kind.get("contains_battery")),
			"flammable": cint(kind.get("flammable")),
			"sent_abroad": kind.get("sent_abroad"),
			"family_attributes": [
				{
					"attribute": row["code"],
					"required": row["required"],
					"variant_dimension": row["variant_dimension"],
					"sort_order": index * 10,
				}
				for index, row in enumerate(rows, start=1)
			],
		}
	).insert()


def _description(kind):
	parts = [kind.get("note") or ""]
	if kind.get("photos"):
		parts.append(_("Also photograph: {0}.").format("; ".join(kind["photos"])))
	return "\n".join(part for part in parts if part)


@frappe.whitelist()
def compare_with_newest(family):
	"""What the newest list asks for this family's kind, beside what the family asks now. Saves nothing.

	``state`` is "same" when the family was added from the newest list, "gone" when its kind is no
	longer in the list, else "newer" with what is different. What the Manager took away or added by
	hand is among the differences: the family does not remember who asked for what.
	"""
	_require_manager()
	doc = frappe.get_doc("PIM Product Family", family)
	doc.check_permission("read")
	if not doc.get("ready_made_kind") or not doc.get("ready_made_edition"):
		frappe.throw(
			_("The PIM does not know which ready-made kind this family came from, so it cannot compare it."),
			frappe.ValidationError,
		)
	result = {"added_from": doc.ready_made_edition, "newest": edition(), "state": "same"}
	if result["added_from"] == result["newest"]:
		return result
	kind = kinds().get(doc.ready_made_kind)
	if not kind:
		return {**result, "state": "gone"}
	asked = {row.attribute: cint(row.required) for row in doc.family_attributes}
	# Used goods were ticked when the family was added, if it asks for the condition.
	wanted = {row["code"]: row["required"] for row in kind_details(kind, used=CONDITION in asked)}
	names = {code: detail["name"] for code, detail in details().items() if code in wanted}
	here = frappe.get_all(
		"PIM Attribute",
		filters={"name": ["in", [*asked, *wanted]]},
		fields=["name", "attribute_name", "data_type"],
	)
	names.update({row.name: row.attribute_name for row in here})
	texts = {row.name for row in here if row.name in wanted and _stays_text(row, details()[row.name])}
	both = [code for code in wanted if code in asked]
	return {
		**result,
		"state": "newer",
		"must_have": [names[code] for code in wanted if code not in asked and wanted[code]],
		"good_to_have": [names[code] for code in wanted if code not in asked and not wanted[code]],
		"now_must_have": [names[code] for code in both if wanted[code] and not asked[code]],
		"now_good_to_have": [names[code] for code in both if asked[code] and not wanted[code]],
		"not_asked": [names[code] for code in asked if code not in wanted],
		"stays_text": [names[code] for code in both if code in texts],
	}
