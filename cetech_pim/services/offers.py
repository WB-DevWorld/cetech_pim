# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Sellable offers for one PIM SKU.

An offer says how an existing stock identity can be presented as a package.
It reads the ERPNext Item's stock UOM and UOM Conversion Detail. It does not
save the Item, write a barcode, or post stock, price, or accounting documents.
Nothing here adds a conversion row either. Where PIM Settings has "The PIM Also
Writes the Units of Its Items" ticked (D77, off by default), `services/items.py`
adds one for a named pack of an Item the PIM made, after the offer is saved.

ERPNext v16 stores the operational conversion on Item.uoms (UOM Conversion
Detail). conversion_factor is how many stock-UOM units equal one of that UOM:
1 Box = 50 Pieces is stored as uom Box, conversion_factor 50. The stock UOM
row itself is conversion_factor 1. Barcodes live on Item Barcode.

An offer also says who it is meant for (Sold To, D77): everyone, shop customers
or trade customers. It is words for staff. No rule here or in a shop acts on it
yet, and an offer saved before D77 is for everyone.
"""

import re
from decimal import Decimal, InvalidOperation

import frappe
from frappe import _

OFFER_CODE_PATTERN = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")
OFFER_CODE_PREFIX = "PIM-OFFER-"
QUANTITY_SCALE = Decimal("0.000000001")
MAPPING_ERP = "ERP UOM"
MAPPING_PIM = "PIM Package"
# Who a way of selling is for (D77). It is words for staff: nothing in the PIM acts on it.
EVERYONE = "Everyone"
SOLD_TO = (EVERYONE, "Shop customers", "Trade customers")


def validate_offer(doc):
	_validate_code(doc)
	sku = _read_sku(doc)
	item = _read_item(sku.erp_item)
	_reject_disabled_sku_for_enabled_offer(doc, sku)
	doc.item_code = item.item_code
	doc.base_uom = item.stock_uom
	_validate_quantity(doc.quantity, "Quantity")
	_reject_fractional_indivisible_stock_uom(doc, item)
	_validate_optional_positive(doc.minimum_quantity, "Minimum Quantity")
	_validate_optional_positive(doc.multiple_of, "Multiple Of")
	if not (doc.display_label or "").strip():
		frappe.throw(
			_("Offer Name is required. Give the offer a name, for example 1 piece or Box of 200."),
			frappe.ValidationError,
		)
	_validate_sold_to(doc)
	_apply_uom_mapping(doc, item)
	_reject_duplicate_active_mapping(doc)
	# Only while PIM Settings has the PIM write the units of its Items (D77).
	from cetech_pim.services.items import refuse_second_number

	refuse_second_number(doc, doc.get_doc_before_save())
	_apply_store_sku(doc, sku)


def sold_to(offer):
	"""Who this way of selling is for, or None for everyone, which an offer from before D77 is too."""
	chosen = (offer.get("sold_to") or "").strip()
	return None if chosen in ("", EVERYONE) else chosen


def _validate_sold_to(doc):
	"""Everyone unless somebody chose otherwise, and only one of the three answers."""
	doc.sold_to = (doc.get("sold_to") or "").strip() or EVERYONE
	if doc.sold_to not in SOLD_TO:
		frappe.throw(
			_("Sold To is one of: {0}. Choose one of them.").format(", ".join(_(word) for word in SOLD_TO)),
			frappe.ValidationError,
		)


def assign_offer_code(doc):
	"""Give a new offer its record code when none was sent: PIM-OFFER-00001 and up.

	Staff do not type it and do not need it: an offer is known by its name and its Store SKU.
	A code that is sent, as older sheets and scripts do, is kept.
	"""
	if (doc.offer_code or "").strip():
		return
	from frappe.model.naming import getseries

	while True:
		code = f"{OFFER_CODE_PREFIX}{getseries(OFFER_CODE_PREFIX, 5)}"
		if not frappe.db.exists("PIM Sellable Offer", code):
			doc.offer_code = code
			return


def _validate_code(doc):
	if not doc.offer_code or not OFFER_CODE_PATTERN.match(doc.offer_code):
		frappe.throw(
			_(
				"Offer Code must be letters, digits, hyphens and underscores, starting with a letter. "
				"Leave it empty and the PIM gives one."
			),
			frappe.ValidationError,
		)
	existing = frappe.db.get_value("PIM Sellable Offer", {"offer_code": doc.offer_code}, "name")
	if existing and (doc.is_new() or existing != doc.name):
		frappe.throw(
			_("Offer Code {0} already exists.").format(doc.offer_code),
			frappe.ValidationError,
		)


def _read_sku(doc):
	if not doc.sku:
		frappe.throw(_("SKU is required."), frappe.ValidationError)
	sku = frappe.db.get_value(
		"PIM SKU",
		doc.sku,
		["name", "enabled", "erp_item", "product_model", "sku_code"],
		as_dict=True,
	)
	if not sku:
		frappe.throw(_("PIM SKU {0} does not exist.").format(doc.sku), frappe.ValidationError)
	if not sku.erp_item:
		frappe.throw(_("PIM SKU {0} has no ERPNext Item.").format(doc.sku), frappe.ValidationError)
	return sku


def _read_item(erp_item):
	item = frappe.db.get_value("Item", erp_item, ["name", "item_code", "stock_uom"], as_dict=True)
	if not item:
		frappe.throw(_("ERPNext Item {0} does not exist.").format(erp_item), frappe.ValidationError)
	if not item.stock_uom:
		frappe.throw(_("ERPNext Item {0} has no stock UOM.").format(erp_item), frappe.ValidationError)
	return item


def _reject_disabled_sku_for_enabled_offer(doc, sku):
	if not doc.enabled or sku.enabled:
		return
	previous = doc.get_doc_before_save()
	newly_enabled = doc.is_new() or not previous or not previous.enabled or previous.sku != doc.sku
	if newly_enabled or previous.sku != doc.sku:
		frappe.throw(
			_("SKU {0} is disabled and cannot receive an enabled offer.").format(doc.sku),
			frappe.ValidationError,
		)


def _validate_quantity(value, label):
	number = _decimal_or_none(value)
	if number is None or number <= 0:
		frappe.throw(_("{0} must be greater than zero.").format(label), frappe.ValidationError)


def _reject_fractional_indivisible_stock_uom(doc, item):
	"""Honor ERPNext UOM.must_be_whole_number for the stock unit.

	Piece with the flag set cannot be offered as 0.5. Yard with the flag clear
	can. The check reads the UOM master and does not change it. A mapped ERP
	conversion is still rejected when the resulting stock quantity is fractional
	and the stock UOM is indivisible.
	"""
	must_whole = frappe.db.get_value("UOM", item.stock_uom, "must_be_whole_number")
	if not int(must_whole or 0):
		return
	number = _decimal_or_none(doc.quantity).quantize(QUANTITY_SCALE)
	if number == number.to_integral_value():
		return
	frappe.throw(
		_("Offer quantity {0} {1} is fractional, but ERPNext UOM {1} must be a whole number.").format(
			format(number, "f").rstrip("0").rstrip("."), item.stock_uom
		),
		frappe.ValidationError,
	)


def _validate_optional_positive(value, label):
	number = _decimal_or_none(value)
	if number is None or number == 0:
		return
	if number < 0:
		frappe.throw(_("{0} must be greater than zero when it is set.").format(label), frappe.ValidationError)


def _apply_uom_mapping(doc, item):
	"""Copy the ERP conversion when an operational UOM is claimed.

	A blank ERP UOM is a PIM package. Nothing is written to Item.uoms.
	"""
	if not doc.erp_uom:
		doc.offer_mapping = MAPPING_PIM
		doc.erp_conversion_factor = 0
		return

	if not frappe.db.exists("UOM", doc.erp_uom):
		frappe.throw(_("UOM {0} does not exist.").format(doc.erp_uom), frappe.ValidationError)

	factor = frappe.db.get_value(
		"UOM Conversion Detail",
		{"parent": item.name, "parenttype": "Item", "parentfield": "uoms", "uom": doc.erp_uom},
		"conversion_factor",
	)
	if factor is None:
		frappe.throw(
			_(
				"ERPNext Item {0} has no UOM conversion for {1}. "
				"PIM will not create one. Leave ERP UOM empty for a catalogue-only package."
			).format(item.item_code, doc.erp_uom),
			frappe.ValidationError,
		)
	if not _same_quantity(doc.quantity, factor):
		frappe.throw(
			_(
				"ERPNext Item {0} converts 1 {1} to {2} {3}, not {4}. "
				"Use that quantity, or leave ERP UOM empty."
			).format(item.item_code, doc.erp_uom, factor, item.stock_uom, doc.quantity),
			frappe.ValidationError,
		)
	doc.offer_mapping = MAPPING_ERP
	doc.erp_conversion_factor = factor


def _reject_duplicate_active_mapping(doc):
	"""One enabled operational mapping per SKU and ERP UOM.

	Disabled offers do not collide. The wider rule, one enabled offer for each
	pack of an item whatever its name, is `_reject_same_pack`.
	"""
	if not doc.enabled or not doc.erp_uom:
		return
	existing = frappe.db.get_value(
		"PIM Sellable Offer",
		{"sku": doc.sku, "erp_uom": doc.erp_uom, "enabled": 1},
		"name",
	)
	if existing and existing != doc.name:
		frappe.throw(
			_(
				"Enabled offer {0} already maps SKU {1} to ERP UOM {2}. Use that offer, or leave ERP UOM empty on this one."
			).format(existing, doc.sku, doc.erp_uom),
			frappe.ValidationError,
		)


def _apply_store_sku(doc, sku):
	"""Write the Store SKU, and keep it once a listing of this offer has been approved.

	One stock unit carries the item's own PIM code. A pack is given a code of its own the
	first time the offer is saved as a pack, and keeps it while it stays a pack. Neither the
	Store SKU nor the fixed flag can be sent from the form. The flag is set by
	`fix_store_sku` when a listing is approved; from then on the item and the quantity stay.
	"""
	from cetech_pim.services.sku_codes import allocate_pack_code, is_plain_code, is_single_unit

	previous = doc.get_doc_before_save()
	fixed = bool(previous and int(previous.store_sku_locked or 0) and previous.store_sku)
	doc.store_sku_locked = 1 if fixed else 0
	if fixed:
		if previous.sku != doc.sku or not _same_field(previous.quantity, doc.quantity, "quantity"):
			frappe.throw(
				_(
					"The Store SKU of this offer is {0} and is fixed, because a listing of it has "
					"been approved. A different item or quantity is a different thing to buy: "
					"create a new offer for it, and disable this one if it is no longer sold."
				).format(previous.store_sku),
				frappe.ValidationError,
			)
		doc.store_sku = previous.store_sku
	elif is_single_unit(doc):
		doc.store_sku = sku.sku_code
	elif previous and not is_single_unit(previous) and is_plain_code(previous.store_sku):
		doc.store_sku = previous.store_sku
	else:
		doc.store_sku = allocate_pack_code(sku.sku_code)
	_reject_same_pack(doc, previous)


PACK_FIELDS = ("sku", "quantity", "pack_unit", "erp_uom", "enabled")


def _reject_same_pack(doc, previous):
	"""One enabled offer for each pack of an item.

	Two enabled offers of one SKU with the same quantity and the same pack unit are the same
	thing in a shop under two names, and a store plan cannot hold both. The check runs when an
	offer is created, enabled, or changed in what makes its pack. An offer saved for another
	reason is left alone, so pairs made before this rule can still be opened and corrected one
	at a time.
	"""
	if not int(doc.enabled or 0):
		return
	if previous and all(_same_field(previous.get(f), doc.get(f), f) for f in PACK_FIELDS):
		return
	other = find_enabled_offer_for_pack(doc.sku, doc, exclude=doc.name)
	if not other:
		return
	from cetech_pim.services.sku_codes import is_single_unit

	if is_single_unit(doc):
		message = _(
			"This item is already offered as one unit: {0} ({1}). Use that offer. For a pack, "
			"give a quantity other than 1. If it is the same thing under a better name, change "
			"the name of that offer instead."
		)
	else:
		message = _(
			"This item is already offered as this pack: {0} ({1}). Use that offer. If this is a "
			"different pack, give it another quantity or pack unit. If it is the same pack under "
			"a better name, change the name of that offer instead."
		)
	frappe.throw(
		message.format(other.display_label or other.name, other.store_sku or other.name),
		frappe.ValidationError,
	)


def find_enabled_offer_for_pack(sku_name, pack, exclude=None):
	"""The enabled offer of this SKU that is the same pack, if there is one.

	``pack`` is anything with ``get``: ``quantity``, ``pack_unit``, ``erp_uom``, ``base_uom``.
	"""
	from cetech_pim.services.sku_codes import pack_key

	wanted = pack_key(pack)
	rows = frappe.get_all(
		"PIM Sellable Offer",
		filters={"sku": sku_name, "enabled": 1},
		fields=["name", "display_label", "store_sku", "quantity", "pack_unit", "erp_uom", "base_uom"],
		order_by="creation asc",
	)
	for row in rows:
		if exclude and row.name == exclude:
			continue
		if pack_key(row) == wanted:
			return row
	return None


def _same_field(left, right, fieldname):
	if fieldname == "quantity":
		a, b = _decimal_or_none(left), _decimal_or_none(right)
		return a is not None and b is not None and a.quantize(QUANTITY_SCALE) == b.quantize(QUANTITY_SCALE)
	if fieldname == "enabled":
		return int(left or 0) == int(right or 0)
	return (left or "") == (right or "")


def fix_store_sku(offer_name):
	"""A listing of this offer was approved: from now on its Store SKU stays as it is."""
	if not offer_name:
		return
	row = frappe.db.get_value(
		"PIM Sellable Offer", offer_name, ["store_sku", "store_sku_locked"], as_dict=True
	)
	if row and row.store_sku and not int(row.store_sku_locked or 0):
		frappe.db.set_value("PIM Sellable Offer", offer_name, "store_sku_locked", 1, update_modified=False)


def _decimal_or_none(value):
	if value is None or value == "":
		return None
	try:
		number = Decimal(str(value))
		if not number.is_finite():
			raise ValueError
		return number
	except (InvalidOperation, ValueError):
		frappe.throw(
			_("Quantity {0} is not a number. Write digits only, such as 5 or 0.5.").format(value),
			frappe.ValidationError,
		)


def _same_quantity(left, right):
	return _decimal_or_none(left).quantize(QUANTITY_SCALE) == _decimal_or_none(right).quantize(QUANTITY_SCALE)
