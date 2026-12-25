# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Enter many items of one product at once, and list all its offers at once.

A paint in three volumes and three colours is nine items. Entered one form at
a time that is nine SKU forms, nine offer forms and nine listing forms. Here
the Editor fills one table for the items and answers one question for the
listings.

Every record is still created the ordinary way, one document at a time, under
the signed-in person's own permissions and with every rule the single forms
apply: the Item must exist and be free, the variant values must be complete
and not repeat, a measurement must use an allowed unit. A line that breaks a
rule is not saved and is reported with the reason; the other lines are.

Nothing here reads a price. Nothing here writes an ERPNext Item either: where
PIM Settings lets the PIM make Items, a line may leave the Item empty, and the
item's own save has `services/items.py` make it, exactly as the SKU form does.
"""

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt, strip_html

from cetech_pim.services.attributes import allowed_units, choice_named
from cetech_pim.services.items import may_make_items, unit_for_new_item
from cetech_pim.services.items import settings as item_settings
from cetech_pim.services.number_reader import read_detail
from cetech_pim.services.variants import product_variant_dimensions

MAX_ROWS = 60
# Units of one single thing. Any other unit is named in the offer: 1 Meter, 1 Pair.
SINGLE_UNITS = frozenset({"nos", "no", "unit", "units", "piece", "pieces", "pcs", "pc", "each"})
# How each kind of variant value is entered in the table. Other kinds (dates, links, several
# options at once) are entered on the SKU form.
TABLE_TYPES = ("Text", "Integer", "Decimal", "Boolean", "Select", "Measurement")
ROW_ERRORS = (
	frappe.ValidationError,
	frappe.DuplicateEntryError,
	frappe.DoesNotExistError,
)


@frappe.whitelist()
def read_item_table(product_model):
	"""What the table needs to draw itself: the product's variant dimensions and how each is entered."""
	product = _readable_product(product_model)
	making = bool(frappe.has_permission("PIM SKU", "create")) and may_make_items()
	dimensions = []
	for dimension in product_variant_dimensions(product.name):
		if not dimension.enabled:
			continue
		units = allowed_units(dimension.attribute) if dimension.data_type == "Measurement" else []
		dimensions.append(
			{
				"attribute": dimension.attribute,
				"attribute_name": dimension.attribute_name,
				"data_type": dimension.data_type,
				"required": cint(dimension.required),
				"in_table": dimension.data_type in TABLE_TYPES,
				"units": units,
			}
		)
	return {
		"product_model": product.name,
		"product_name": product.product_name,
		"dimensions": dimensions,
		"can_create_items": bool(frappe.has_permission("PIM SKU", "create")),
		"can_create_offers": bool(frappe.has_permission("PIM Sellable Offer", "create")),
		"can_create_listings": bool(frappe.has_permission("PIM Listing", "create")),
		"max_rows": MAX_ROWS,
		# A line may leave the ERPNext Item empty only for someone the PIM makes Items for.
		"may_make_items": making,
		"new_item_stock_uom": (item_settings().stock_uom or "") if making else "",
	}


@frappe.whitelist()
def create_items(product_model, rows, offer_label=None):
	"""Create one PIM SKU for each line, and with ``offer_label`` a one-unit offer for each.

	``rows`` is a list of ``{"erp_item": ..., "values": {attribute: value}}``. A value is the
	option's name for a Select, ``{"value": number, "uom": unit}`` for a Measurement, and the
	plain value otherwise. Returns what happened to each line.

	A line with values and no ``erp_item`` counts only for someone the PIM makes Items for
	(`services.items.may_make_items`): the item's save then makes its ERPNext Item. For everyone
	else such a line is left out, as before 0.16.
	"""
	product = _readable_product(product_model)
	if not frappe.has_permission("PIM SKU", "create"):
		frappe.throw(
			_("Your login may not add items to a product. Ask a PIM Manager if it should."),
			frappe.PermissionError,
		)
	offer_label = (offer_label or "").strip()
	if offer_label and not frappe.has_permission("PIM Sellable Offer", "create"):
		frappe.throw(
			_("Your login may not add offers. Ask a PIM Manager if it should."), frappe.PermissionError
		)
	making = may_make_items()
	rows = [row for row in _rows(rows) if _is_filled(row, making)]
	if not rows:
		frappe.throw(
			_(
				"Add at least one line. Pick its ERPNext Item, or leave that box empty and fill the other columns: the PIM then makes the Item."
			)
			if making
			else _("Add at least one line with an ERPNext Item."),
			frappe.ValidationError,
		)
	if len(rows) > MAX_ROWS:
		frappe.throw(
			_("That is {0} lines. Add at most {1} at a time.").format(len(rows), MAX_ROWS),
			frappe.ValidationError,
		)
	dimensions = {d.attribute: d for d in product_variant_dimensions(product.name)}
	results = []
	for index, row in enumerate(rows, start=1):
		results.append(_one_item(product, row, dimensions, offer_label, index))
	summary = _summary(results)
	# Items saved without an offer cannot be listed. Team 1's overall (23 Nov 2026) was saved so,
	# with the offer box left empty, and nothing said it; the page now says it and what to do.
	summary["without_offer"] = sum(1 for row in results if row["ok"] and not row.get("offer"))
	return summary


@frappe.whitelist()
def create_offers(product_model, offer_label):
	"""Give each enabled item of the product that has no offer for one unit such an offer, called ``offer_label``.

	For items that were saved without one: Add several items gives an offer only to the items it
	creates, and refuses an ERPNext Item that is already an item of the product. Each offer is made
	the ordinary way, under the person's own rights, with every rule the offer form applies.
	"""
	product = _readable_product(product_model)
	if not frappe.has_permission("PIM Sellable Offer", "create"):
		frappe.throw(
			_("Your login may not add offers. Ask a PIM Manager if it should."), frappe.PermissionError
		)
	offer_label = (offer_label or "").strip()
	if not offer_label:
		frappe.throw(_("Give the offer a name, for example 1 piece or 1 bucket."), frappe.ValidationError)
	skus = frappe.get_all(
		"PIM SKU",
		filters={"product_model": product.name, "enabled": 1},
		fields=["name", "sku_code", "variant_label"],
		order_by="creation asc",
	)
	if not skus:
		frappe.throw(
			_("This product has no items yet. Add them with Items > Add several items."),
			frappe.ValidationError,
		)
	results = []
	for index, sku in enumerate(skus, start=1):
		label = " ".join(part for part in (sku.sku_code, sku.variant_label) if part)
		if _has_one_unit_offer(sku.name):
			results.append({"row": index, "ok": True, "skipped": True, "label": label})
			continue
		point = f"pim_bulk_offer_{index}"
		frappe.db.savepoint(point)
		try:
			offer = frappe.get_doc(
				{
					"doctype": "PIM Sellable Offer",
					"display_label": offer_label,
					"sku": sku.name,
					"quantity": 1,
					"enabled": 1,
				}
			).insert()
			results.append(
				{"row": index, "ok": True, "label": label, "offer": offer.name, "store_sku": offer.store_sku}
			)
		except ROW_ERRORS as exc:
			frappe.db.rollback(save_point=point)
			frappe.clear_messages()
			results.append({"row": index, "ok": False, "label": label, "message": _plain(exc)})
	return _summary(results)


def offer_name(units):
	"""What the customer buys, for goods counted in these units: 1 piece, or 1 Meter."""
	units = {cstr(unit) for unit in units}
	unit = units.pop() if len(units) == 1 else ""
	return _("1 piece") if not unit or unit.casefold() in SINGLE_UNITS else f"1 {_(unit)}"


def _has_one_unit_offer(sku):
	"""An enabled offer of one unit of the item, whatever it is called: the item itself (D21)."""
	for offer in frappe.get_all(
		"PIM Sellable Offer", filters={"sku": sku, "enabled": 1}, fields=["quantity", "pack_unit"]
	):
		if flt(offer.quantity) == 1:
			return True
	return False


@frappe.whitelist()
def create_listings(product_model, sales_surface=None, locale=None, audiences=None, sales_surfaces=None):
	"""Create a listing on each chosen sales surface for every enabled offer of the product that has none there.

	``sales_surfaces`` is a list of surfaces: the web store and the shop counter in one step.
	``sales_surface`` is one surface, as before. Each listing is created the ordinary way,
	under the person's own rights, starts in Draft and goes through review on its own.
	"""
	product = _readable_product(product_model)
	if not frappe.has_permission("PIM Listing", "create"):
		frappe.throw(
			_("Your login may not add listings. Ask a PIM Manager if it should."), frappe.PermissionError
		)
	surfaces = []
	for name in [*_rows(sales_surfaces), sales_surface]:
		name = name.strip() if isinstance(name, str) else ""
		if name and name not in surfaces:
			surfaces.append(name)
	if not surfaces:
		frappe.throw(_("Choose a sales surface."), frappe.ValidationError)
	for name in surfaces:
		if not frappe.db.exists("PIM Sales Surface", name):
			frappe.throw(
				_("Sales surface {0} does not exist. Choose one from the list.").format(name),
				frappe.ValidationError,
			)
	from cetech_pim.services.locales import primary_locale

	locale = (locale or "").strip() or primary_locale()
	chosen = [name for name in _rows(audiences) if isinstance(name, str) and name.strip()]
	skus = frappe.get_all(
		"PIM SKU",
		filters={"product_model": product.name, "enabled": 1},
		pluck="name",
		order_by="creation asc",
	)
	offers = (
		frappe.get_all(
			"PIM Sellable Offer",
			filters={"sku": ["in", skus], "enabled": 1},
			fields=["name", "display_label", "store_sku"],
			order_by="creation asc",
		)
		if skus
		else []
	)
	if not offers:
		frappe.throw(
			_(
				"This product has no enabled offer yet, so there is nothing to list. Give its items an offer "
				"first, with Items > Add an offer to each item, then add the listings."
			)
			if skus
			else _(
				"This product has no items yet. Add them with Items > Add several items, then the listings."
			),
			frappe.ValidationError,
		)
	results = []
	for surface in surfaces:
		_listings_on_surface(surface, offers, locale, chosen, len(surfaces) > 1, results)
	return _summary(results)


def _listings_on_surface(surface, offers, locale, audiences, name_the_surface, results):
	"""One sales surface: a listing for each offer that has none there in this language."""
	if not audiences:
		# Each place has its own audiences; with none chosen, a listing takes those of its place.
		audiences = frappe.get_all(
			"PIM Surface Audience",
			filters={"parent": surface, "parenttype": "PIM Sales Surface"},
			pluck="audience",
			order_by="idx asc",
		)
	listed = set(
		frappe.get_all(
			"PIM Listing",
			filters={
				"sellable_offer": ["in", [offer.name for offer in offers]],
				"sales_surface": surface,
				"locale": locale,
			},
			pluck="sellable_offer",
		)
	)
	surface_name = frappe.db.get_value("PIM Sales Surface", surface, "surface_name") or surface
	for offer in offers:
		index = len(results) + 1
		label = " ".join(part for part in (offer.store_sku, offer.display_label) if part)
		if name_the_surface:
			label = f"{label} ({surface_name})"
		if offer.name in listed:
			results.append(
				{"row": index, "ok": True, "skipped": True, "label": label, "sales_surface": surface}
			)
			continue
		point = f"pim_bulk_listing_{index}"
		frappe.db.savepoint(point)
		try:
			listing = frappe.get_doc(
				{
					"doctype": "PIM Listing",
					"sellable_offer": offer.name,
					"sales_surface": surface,
					"locale": locale,
					"enabled": 1,
					"listing_audiences": [{"audience": audience} for audience in audiences],
				}
			).insert()
			results.append(
				{"row": index, "ok": True, "label": label, "listing": listing.name, "sales_surface": surface}
			)
		except ROW_ERRORS as exc:
			frappe.db.rollback(save_point=point)
			frappe.clear_messages()
			results.append(
				{"row": index, "ok": False, "label": label, "message": _plain(exc), "sales_surface": surface}
			)


def _is_filled(row, making):
	"""A line with an ERPNext Item. For someone the PIM makes Items for, also one with any value."""
	if not isinstance(row, dict):
		return False
	if (row.get("erp_item") or "").strip():
		return True
	if not making:
		return False
	values = row.get("values") or {}
	return any(_has_value(value) for value in values.values())


def _has_value(value):
	if isinstance(value, dict):
		value = value.get("value")
	return value not in (None, "")


def _one_item(product, row, dimensions, offer_label, index):
	item = (row.get("erp_item") or "").strip()
	# A line without an Item has no code to be called by until it is saved.
	label = item or _("Line {0}").format(index)
	point = f"pim_bulk_item_{index}"
	frappe.db.savepoint(point)
	try:
		sku = frappe.get_doc(
			{
				"doctype": "PIM SKU",
				"product_model": product.name,
				"erp_item": item or None,
				"stock_uom": None if item else unit_for_new_item(),
				"enabled": 1,
				"variant_values": _value_rows(row.get("values") or {}, dimensions),
			}
		).insert()
		result = {
			"row": index,
			"ok": True,
			"label": item or sku.sku_code,
			"sku": sku.name,
			"sku_code": sku.sku_code,
			"erp_item": sku.erp_item,
			"item_made": bool(cint(sku.get("item_made_by_pim"))),
			"variant_label": sku.variant_label or "",
		}
		if offer_label:
			offer = frappe.get_doc(
				{
					"doctype": "PIM Sellable Offer",
					"display_label": offer_label,
					"sku": sku.name,
					"quantity": 1,
					"enabled": 1,
				}
			).insert()
			result["offer"] = offer.name
			result["store_sku"] = offer.store_sku
		return result
	except ROW_ERRORS as exc:
		# Everything this line did goes back, its PIM code included, and the next line starts clean.
		frappe.db.rollback(save_point=point)
		frappe.clear_messages()
		return {"row": index, "ok": False, "label": label, "message": _plain(exc)}


def _value_rows(values, dimensions):
	rows = []
	for attribute, value in values.items():
		dimension = dimensions.get(attribute)
		if not dimension:
			frappe.throw(
				_(
					"Items of this product do not differ by {0}. Leave it out, or ask a PIM Manager to mark it as a variant dimension on the family."
				).format(attribute),
				frappe.ValidationError,
			)
		row = _typed(dimension, value)
		if row:
			rows.append({"attribute": attribute, **row})
	return rows


def _typed(dimension, value):
	kind = dimension.data_type
	if kind == "Measurement":
		value = value if isinstance(value, dict) else {"value": value}
		if value.get("value") in (None, "") and not value.get("uom"):
			return None
		if value.get("value") in (None, ""):
			return None
		return {
			"measurement_value": read_detail(
				dimension.attribute, value.get("value"), value.get("uom"), dimension.attribute_name
			),
			"measurement_uom": (value.get("uom") or "").strip(),
		}
	if value in (None, ""):
		return None
	if kind == "Select":
		return {"value_option": choice_named(dimension.attribute, value)}
	if kind == "Integer":
		number = read_detail(dimension.attribute, value, label=dimension.attribute_name)
		if number != int(number):
			frappe.throw(
				_("{0}: {1} is not a whole number. Write a number such as 4.").format(
					dimension.attribute_name, value
				),
				frappe.ValidationError,
			)
		return {"value_integer": int(number)}
	if kind == "Decimal":
		return {"value_decimal": read_detail(dimension.attribute, value, label=dimension.attribute_name)}
	if kind == "Boolean":
		return {"value_boolean": 1 if cint(value) else 0}
	if kind == "Text":
		return {"value_text": str(value).strip()}
	frappe.throw(
		_(
			"{0} cannot be entered in this table. Enter it on the item's SKU form after the item is created."
		).format(dimension.attribute_name),
		frappe.ValidationError,
	)


def _readable_product(product_model):
	if not product_model or not frappe.db.exists("PIM Product Model", product_model):
		frappe.throw(_("Save the product first."), frappe.ValidationError)
	if not frappe.has_permission("PIM Product Model", "read", doc=product_model):
		frappe.throw(
			_("Your login may not open this product. Ask a PIM Manager if it should."), frappe.PermissionError
		)
	return frappe.db.get_value("PIM Product Model", product_model, ["name", "product_name"], as_dict=True)


def _rows(value):
	if isinstance(value, str):
		value = frappe.parse_json(value) if value.strip() else []
	return list(value or [])


def _plain(exc):
	return " ".join(strip_html(str(exc)).split())


def _summary(results):
	return {
		"created": sum(1 for row in results if row["ok"] and not row.get("skipped")),
		"skipped": sum(1 for row in results if row.get("skipped")),
		"failed": sum(1 for row in results if not row["ok"]),
		"rows": results,
	}
