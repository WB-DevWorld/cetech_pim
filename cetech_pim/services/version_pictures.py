# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Which version of a product a picture shows, such as Colour Red (D43).

A picture stands for every version until somebody says otherwise. One marked **Red** is what a shop
shows when a customer chooses Red, whatever the size: the mark is on the value, not on each item, so
a Red added later has its picture at once. Marks of one kind are "or" (Red or Blue); marks of two
kinds are "and" (Red, and Large).

The product's list of pictures does not change with it. The sealed copy of a listing names the ones
that show its own version, in that shop's order (``variant.pictures``), and the shop's own page does
the switching.
"""

import hashlib

import frappe
from frappe import _

from cetech_pim.services.media import PRIMARY_IMAGE_ROLE, hold_product
from cetech_pim.services.variants import _canonical, product_variant_dimensions, sku_variant_state

PLACEMENT = "PIM Product Media"
MARK = "PIM Product Media Version"
LONGEST_KEY = 140


def _key(row, data_type):
	text = _canonical(row, data_type)
	return text if len(text) <= LONGEST_KEY else hashlib.sha256(text.encode()).hexdigest()


def _values(product_model):
	"""``(dimensions, {sku: {attribute: value key}}, {(attribute, value key): label})``."""
	dimensions = [row for row in product_variant_dimensions(product_model) if row.data_type != "Multi Select"]
	_names, state = sku_variant_state(product_model)
	held, labels = {}, {}
	for sku, rows in state.items():
		held[sku] = {}
		for dimension in dimensions:
			for row in rows.get(dimension.attribute, [])[:1]:
				key = _key(row, dimension.data_type)
				if key:
					held[sku][dimension.attribute] = key
					labels.setdefault((dimension.attribute, key), (row.display_value or key)[:140])
	return dimensions, held, labels


def _marks(placements):
	"""``{placement: {attribute: {value keys}}}`` for the pictures that have a mark."""
	found = {}
	for row in frappe.get_all(
		MARK,
		filters={"parent": ["in", list(placements) or [""]], "parenttype": PLACEMENT},
		fields=["parent", "attribute", "value_option", "value_key"],
	):
		found.setdefault(row.parent, {}).setdefault(row.attribute, set()).add(
			row.value_option or row.value_key
		)
	return found


def _shows(marks, values):
	return bool(marks) and all(values.get(attribute) in keys for attribute, keys in marks.items())


# ---------------------------------------------------------------- for the shops


def codes_for(sku, product_model, media):
	"""What the marks say of the pictures among ``media`` (a sealed copy's entries) for this item.

	``pictures`` are the codes of those that show its own version, in that shop's order, and
	``pictures_of_others`` those that show only another one. Empty while no picture there is marked.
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
	values = _values(product_model)[1].get(sku, {})
	codes = dict(
		frappe.get_all(
			"PIM Media Asset",
			filters={"name": ["in", [placed[name] for name in marks]]},
			fields=["name", "asset_code"],
			as_list=True,
		)
	)
	mine = {codes[placed[name]] for name, mark in marks.items() if _shows(mark, values)}
	marked = [
		code
		for code in dict.fromkeys(row["asset_code"] for row in media if row["asset_kind"] == "Image")
		if code in codes.values()
	]
	if not marked:
		return {}
	return {
		"pictures": [code for code in marked if code in mine],
		"pictures_of_others": [code for code in marked if code not in mine],
	}


def first_version_pictures():
	"""``{PIM SKU: PIM Media Asset}``: the first shared picture that shows each item's own version.

	For other apps that show one picture for each ERPNext Item (``cetech_pim.api``). An item without
	such a picture is not in it: it shows the product's main one.
	"""
	placed = {}
	for row in frappe.db.sql(
		"""select distinct media.name, media.product_model, media.media_asset, media.media_role,
			media.sort_order, asset.asset_code
		from `tabPIM Product Media` media
		join `tabPIM Product Media Version` mark on mark.parent = media.name
		join `tabPIM Media Asset` asset on asset.name = media.media_asset and asset.enabled = 1
			and asset.asset_kind = 'Image'
		where media.enabled = 1 and media.only_where_chosen = 0""",
		as_dict=True,
	):
		placed.setdefault(row.product_model, []).append(row)
	found = {}
	for product_model, rows in placed.items():
		rows.sort(key=shared_order)
		marks = _marks([row.name for row in rows])
		for sku, values in _values(product_model)[1].items():
			first = next((row for row in rows if _shows(marks.get(row.name), values)), None)
			if first:
				found[sku] = first.media_asset
	return found


def shared_order(row):
	"""The main picture, then the order staff gave the others: what every shop shows."""
	return (
		row.media_role != PRIMARY_IMAGE_ROLE,
		int(row.sort_order or 0),
		row.media_role or "",
		row.asset_code or "",
	)


# ---------------------------------------------------------------- the rules, and the product page


def validate_marks(doc):
	"""PIM Product Media: a new mark is a value one of the product's items has."""
	rows = doc.get("shown_versions") or []
	if not rows:
		return
	before = doc.get_doc_before_save()
	old = {
		(row.attribute, row.value_option or row.value_key)
		for row in (before.get("shown_versions") if before else [])
	}
	dimensions, _held, labels = _values(doc.product_model)
	kinds = {row.attribute: row.data_type for row in dimensions}
	kept = {}
	for row in rows:
		mark = (row.attribute, row.value_option or row.value_key)
		if mark not in labels and mark not in old:
			frappe.throw(
				_("No version of this product has this value any more. Reload the page and choose again."),
				frappe.ValidationError,
			)
		kept[mark] = labels.get(mark) or row.value_label
	if frappe.db.get_value("PIM Media Asset", doc.media_asset, "asset_kind") != "Image":
		frappe.throw(_("Only a picture can be marked with the version it shows."), frappe.ValidationError)
	doc.set("shown_versions", [])
	for (attribute, key), label in kept.items():
		is_option = (
			kinds.get(attribute) or frappe.db.get_value("PIM Attribute", attribute, "data_type")
		) == "Select"
		doc.append(
			"shown_versions",
			{
				"attribute": attribute,
				"value_label": label,
				"value_option": key if is_option else None,
				"value_key": None if is_option else key,
			},
		)


def choices(product_model):
	"""What a picture can be marked with: each kind of difference with two values or more."""
	dimensions, _held, labels = _values(product_model)
	found = []
	for dimension in dimensions:
		values = [
			{"key": key, "label": label}
			for (attribute, key), label in labels.items()
			if attribute == dimension.attribute
		]
		if len(values) > 1:
			found.append(
				{"attribute": dimension.attribute, "label": dimension.attribute_name, "values": values}
			)
	return found


def marks_on(pictures):
	"""Each picture of the product page, with what it is marked with (``versions``)."""
	rows = {}
	for row in frappe.get_all(
		MARK,
		filters={
			"parent": ["in", [row["product_media"] for row in pictures] or [""]],
			"parenttype": PLACEMENT,
		},
		fields=["parent", "attribute", "value_option", "value_key", "value_label"],
		order_by="idx asc",
	):
		rows.setdefault(row.parent, []).append(
			{"attribute": row.attribute, "key": row.value_option or row.value_key, "label": row.value_label}
		)
	return [{**row, "versions": rows.get(row["product_media"], [])} for row in pictures]


@frappe.whitelist(methods=["POST"])
def mark(product_media, versions):
	"""Say which versions a picture shows: ``[{"attribute", "key"}]``. An empty list: every version."""
	from cetech_pim.services.simple import product

	doc = frappe.get_doc(PLACEMENT, product_media)
	doc.check_permission("write")
	hold_product(doc.product_model)
	kinds = {row.attribute: row.data_type for row in product_variant_dimensions(doc.product_model)}
	doc.set("shown_versions", [])
	for row in frappe.parse_json(versions) or []:
		field = "value_option" if kinds.get(row.get("attribute")) == "Select" else "value_key"
		doc.append("shown_versions", {"attribute": row.get("attribute"), field: row.get("key")})
	doc.save()
	return product(doc.product_model)


@frappe.whitelist(methods=["POST"])
def arrange(name, order):
	"""Put the product's pictures in this order, for every shop that shows the shared ones.

	``order`` is every picture on the page. The main one stays first; Make Main changes which it is.
	"""
	from cetech_pim.services.media import product_pictures
	from cetech_pim.services.simple import product

	frappe.get_doc("PIM Product Model", name).check_permission("read")
	hold_product(name)
	order = frappe.parse_json(order) or []
	now = [row["product_media"] for row in product_pictures(name)["pictures"]]
	if len(order) != len(now) or set(order) != set(now):
		frappe.throw(
			_(
				"The pictures of this product have changed since you opened it. Reload the page and try again."
			),
			frappe.ValidationError,
		)
	rows = [frappe.get_doc(PLACEMENT, placement) for placement in order]
	rows.sort(key=lambda row: row.media_role != PRIMARY_IMAGE_ROLE)
	for index, row in enumerate(rows):
		if row.sort_order != (index + 1) * 10:
			row.check_permission("write")
			row.sort_order = (index + 1) * 10
			row.save()
	return product(name)
