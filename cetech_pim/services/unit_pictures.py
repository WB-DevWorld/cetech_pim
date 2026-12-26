# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Which way of selling a picture shows, such as the Carton of 72 (D77).

A product is often sold several ways: by the piece, in a pack, by the carton, on a pallet. Each is
photographed, and a shop that sells the carton should show the carton. A picture stands for every
way the product is sold until somebody says otherwise. One marked **Carton of 72** is the picture of
that carton for every version sold so: the mark is on the pack (how many are in it and what it is
called), not on each offer, so a colour added later has its picture at once. Where the picture also
names the version it shows (D43), it is the picture of that version's carton only.

The product's list of pictures does not change with it. The sealed copy of a listing names the ones
that show its own way of selling, in that shop's order (``offer.pictures``), and the ones that show
only another (``offer.pictures_of_others``). Both are there only where a picture of the product is
marked, so a product nobody has marked keeps the sealed copy it has.

A pack that is sold online and has no picture of its own is advice on the product's page. It holds
nothing up (D65).
"""

import frappe
from frappe import _
from frappe.utils import cstr

from cetech_pim.services.media import hold_product
from cetech_pim.services.sku_codes import pack_key
from cetech_pim.services.version_pictures import _marks as version_marks
from cetech_pim.services.version_pictures import _shows, _values, shared_order
from cetech_pim.services.where_sold import IN_PERSON_KINDS

PLACEMENT = "PIM Product Media"
MARK = "PIM Product Media Unit"
OFFER = "PIM Sellable Offer"
# One stock unit of the item, whatever it is called.
ONE = "1"


def key_of(offer):
	"""The pack an offer is, as text that is compared and never shown: "1", "12 box", "72 carton"."""
	return " ".join(part for part in pack_key(offer) if part)


def _ways(product_model):
	"""``({version: [(key, offer)]}, {key: label})``: how the product is sold now, the smallest first."""
	versions = frappe.get_all("PIM SKU", filters={"product_model": product_model, "enabled": 1}, pluck="name")
	sold, labels = {}, {}
	for offer in frappe.get_all(
		OFFER,
		filters={"sku": ["in", versions or [""]], "enabled": 1},
		fields=["name", "sku", "display_label", "quantity", "pack_unit", "erp_uom", "base_uom"],
		order_by="quantity asc, creation asc",
	):
		key = key_of(offer)
		sold.setdefault(offer.sku, []).append((key, offer))
		labels.setdefault(key, (offer.display_label or key)[:140])
	return sold, labels


def _marks(placements):
	"""``{placement: {keys}}`` for the pictures that have a mark."""
	found = {}
	for row in frappe.get_all(
		MARK,
		filters={"parent": ["in", list(placements) or [""]], "parenttype": PLACEMENT},
		fields=["parent", "unit_key"],
	):
		found.setdefault(row.parent, set()).add(row.unit_key)
	return found


# ---------------------------------------------------------------- for the shops


def codes_for(offer, product_model, media, of_other_versions=()):
	"""What the marks say of the pictures among ``media`` (a sealed copy's entries) for this offer.

	``pictures`` are the codes of those that show its own way of selling, in that shop's order, and
	``pictures_of_others`` those that show only another one. A picture of the same pack of another
	version (``of_other_versions``, as `version_pictures.codes_for` names them) is in neither. Empty
	while no picture there is marked.
	"""
	placed = {
		row.name: row.media_asset
		for row in frappe.get_all(
			PLACEMENT, filters={"product_model": product_model, "enabled": 1}, fields=["name", "media_asset"]
		)
	}
	marks = _marks(placed)
	if not marks:
		return {}
	codes = dict(
		frappe.get_all(
			"PIM Media Asset",
			filters={"name": ["in", [placed[name] for name in marks]]},
			fields=["name", "asset_code"],
			as_list=True,
		)
	)
	key = key_of(offer)
	mine = {codes[placed[name]] for name, keys in marks.items() if key in keys}
	marked = [
		code
		for code in dict.fromkeys(row["asset_code"] for row in media if row["asset_kind"] == "Image")
		if code in codes.values()
	]
	if not marked:
		return {}
	return {
		"pictures": [code for code in marked if code in mine and code not in of_other_versions],
		"pictures_of_others": [code for code in marked if code not in mine],
	}


def selling_unit_pictures():
	"""``{offer code: [PIM Media Asset]}``: the shared pictures that show each way of selling.

	For other apps (``cetech_pim.api``). The pictures of an offer are the ones marked with its pack,
	without those that show only another version, in the order every shop shows the shared ones. An
	offer without such a picture is not in it: it shows the product's pictures.
	"""
	placed = {}
	for row in frappe.db.sql(
		"""select distinct media.name, media.product_model, media.media_asset, media.media_role,
			media.sort_order, asset.asset_code
		from `tabPIM Product Media` media
		join `tabPIM Product Media Unit` mark on mark.parent = media.name
		join `tabPIM Media Asset` asset on asset.name = media.media_asset and asset.enabled = 1
			and asset.asset_kind = 'Image'
		where media.enabled = 1 and media.only_where_chosen = 0""",
		as_dict=True,
	):
		placed.setdefault(row.product_model, []).append(row)
	found = {}
	for product_model, rows in placed.items():
		rows.sort(key=shared_order)
		names = [row.name for row in rows]
		units, versions = _marks(names), version_marks(names)
		values = _values(product_model)[1] if versions else {}
		for version, offers in _ways(product_model)[0].items():
			for key, offer in offers:
				mine = [
					row.media_asset
					for row in rows
					if key in units.get(row.name, ())
					and (row.name not in versions or _shows(versions[row.name], values.get(version, {})))
				]
				if mine:
					found[offer.name] = list(dict.fromkeys(mine))
	return found


# ---------------------------------------------------------------- the rules, and the product page


def validate_units(doc):
	"""PIM Product Media: a new mark is a way the product is sold now."""
	rows = doc.get("shown_units") or []
	if not rows:
		return
	before = doc.get_doc_before_save()
	old = {row.unit_key for row in (before.get("shown_units") if before else [])}
	labels = _ways(doc.product_model)[1]
	kept = {}
	for row in rows:
		if row.unit_key not in labels and row.unit_key not in old:
			frappe.throw(
				_("This product is not sold that way any more. Reload the page and choose again."),
				frappe.ValidationError,
			)
		kept[row.unit_key] = labels.get(row.unit_key) or row.unit_label
	if frappe.db.get_value("PIM Media Asset", doc.media_asset, "asset_kind") != "Image":
		frappe.throw(
			_("Only a picture can be marked with the way of selling it shows."), frappe.ValidationError
		)
	doc.set("shown_units", [])
	for key, label in kept.items():
		doc.append("shown_units", {"unit_key": key, "unit_label": label})


def still_sold(placement):
	"""The marks of a picture that are still a way its product is sold, for a copy of the picture."""
	labels = _ways(placement.product_model)[1]
	return [
		{"unit_key": row.unit_key, "unit_label": labels[row.unit_key]}
		for row in placement.get("shown_units") or []
		if row.unit_key in labels
	]


def choices(product_model):
	"""What a picture can be marked with: each way the product is sold, where there are two or more."""
	labels = _ways(product_model)[1]
	if len(labels) < 2:
		return []
	return [{"key": key, "label": label} for key, label in labels.items()]


def marks_on(pictures):
	"""Each picture of the product page, with the ways of selling it is marked with (``units``)."""
	rows = {}
	for row in frappe.get_all(
		MARK,
		filters={
			"parent": ["in", [row["product_media"] for row in pictures] or [""]],
			"parenttype": PLACEMENT,
		},
		fields=["parent", "unit_key", "unit_label"],
		order_by="idx asc",
	):
		rows.setdefault(row.parent, []).append({"key": row.unit_key, "label": row.unit_label})
	return [{**row, "units": rows.get(row["product_media"], [])} for row in pictures]


def without_a_picture(product_model):
	"""The packs of the product that are sold online and have no picture of their own, by name.

	Advice for the product's page. One piece is not asked about: a picture nobody has marked shows it.
	"""
	sold, labels = _ways(product_model)
	packs = {offer.name: key for offers in sold.values() for key, offer in offers if key != ONE}
	if not packs:
		return []
	online = frappe.get_all(
		"PIM Sales Surface",
		filters={"enabled": 1, "surface_kind": ["not in", IN_PERSON_KINDS]},
		pluck="name",
	)
	listed = {
		packs[offer]
		for offer in frappe.get_all(
			"PIM Listing",
			filters={
				"sellable_offer": ["in", list(packs)],
				"sales_surface": ["in", online or [""]],
				"enabled": 1,
			},
			pluck="sellable_offer",
		)
	}
	if not listed:
		return []
	shown = set().union(
		*_marks(
			frappe.get_all(PLACEMENT, filters={"product_model": product_model, "enabled": 1}, pluck="name")
		).values()
	)
	return [label for key, label in labels.items() if key in listed and key not in shown]


def advice(product_model):
	"""The line for the product's page, or None when every pack sold online has its picture."""
	packs = without_a_picture(product_model)
	if not packs:
		return None
	if len(packs) == 1:
		return _("Add a picture of {0}, and press Pack on it to say so").format(packs[0])
	return _("Add a picture of each of these, and press Pack on each to say so: {0}").format(", ".join(packs))


@frappe.whitelist(methods=["POST"])
def mark(product_media, units):
	"""Say which ways of selling a picture shows: a list of their keys. An empty list: every way."""
	from cetech_pim.services.simple import product

	doc = frappe.get_doc(PLACEMENT, product_media)
	doc.check_permission("write")
	hold_product(doc.product_model)
	doc.set("shown_units", [])
	for key in dict.fromkeys(cstr(key).strip() for key in frappe.parse_json(units) or []):
		if key:
			doc.append("shown_units", {"unit_key": key})
	doc.save()
	return product(doc.product_model)
