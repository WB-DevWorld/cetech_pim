# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Products taken in from a store as they were there ("take in as imported").

A store app may bring a store's whole catalogue into the PIM as draft products, with the
store's own name, text, pictures and choices. Such a product carries a mark that nobody has
worked on it yet:

- **Imported, not yet refined**: set by `mark_imported`, never typed on the form;
- **Refined after import**: when the product is first sent for review. The mark is not set
  back by a later step, and a person cannot type it.

Each of its items is linked to the ERPNext Item that already has the store's code for it
(`take_in_item`). Linking writes nothing to the Item. Only where no Item has that code does the
PIM make one, through `services/items.py`, as for any other new item (decision D14).

The PIM names no store here: the store is a PIM External Instance, as everywhere else.
"""

import frappe
from frappe import _
from frappe.utils import cint, now_datetime

MODEL = "PIM Product Model"
SKU = "PIM SKU"
IMPORTED = "Imported, not yet refined"
REFINED = "Refined after import"
MARK_FIELDS = ("imported_state", "imported_from", "imported_on")
# Set on a product's flags by `mark_imported` alone, so that the save keeps what it wrote.
MARK_FLAG = "pim_imported_mark"


class ItemNotTakenIn(frappe.ValidationError):
	"""An item could not be added to an imported product. The message says why, in words."""


def apply_imported_mark(doc):
	"""Keep the mark as stored, and end it when the product is first sent for review.

	Called from the product's own validate. The three fields are read-only on the form; a value
	sent from a form or a sheet is replaced by the stored one.
	"""
	if not frappe.get_meta(MODEL).has_field("imported_state"):
		return
	if not doc.flags.get(MARK_FLAG):
		if doc.is_new():
			for fieldname in MARK_FIELDS:
				doc.set(fieldname, None)
		else:
			stored = frappe.db.get_value(MODEL, doc.name, MARK_FIELDS, as_dict=True) or {}
			for fieldname in MARK_FIELDS:
				doc.set(fieldname, stored.get(fieldname))
	if doc.get("imported_state") != IMPORTED or doc.is_new():
		return
	previous = doc.get_doc_before_save()
	before = (previous.editorial_state if previous else None) or "Draft"
	if doc.editorial_state == "Ready for Review" and before != "Ready for Review":
		doc.imported_state = REFINED


def mark_imported(product_model, external_instance):
	"""Mark a product as taken in from this store and not yet refined.

	Written straight to the record: it is not a change of the product's facts, so it makes no
	new revision. Needs the right to change the product.
	"""
	if not product_model or not frappe.db.exists(MODEL, product_model):
		frappe.throw(
			_("Product {0} does not exist any more. Load the list again.").format(product_model),
			frappe.ValidationError,
		)
	if not frappe.has_permission(MODEL, "write", doc=product_model):
		frappe.throw(
			_("Your login may not change this product. Ask a PIM Manager if it should."),
			frappe.PermissionError,
		)
	if external_instance and not frappe.db.exists("PIM External Instance", external_instance):
		frappe.throw(
			_("Store {0} does not exist. Choose one of the stores under PIM External Instance.").format(
				external_instance
			),
			frappe.ValidationError,
		)
	frappe.db.set_value(
		MODEL,
		product_model,
		{
			"imported_state": IMPORTED,
			"imported_from": external_instance or None,
			"imported_on": now_datetime(),
		},
		update_modified=False,
	)


def is_not_yet_refined(product_model):
	"""True while nobody has sent this imported product for review."""
	return frappe.db.get_value(MODEL, product_model, "imported_state") == IMPORTED


# The kind of evidence the store's present text is, for `services.evidence.add_evidence`.
STORE_TEXT_EVIDENCE = "Shop text"


def add_store_text_as_evidence(product_model, text, source=None):
	"""Keep the store's present text as evidence on the product, where this PIM keeps evidence.

	Evidence (`services/evidence.py`) comes with the AI write-ups, which may not be on this site
	yet: it is looked for each time. Returns True when the text was kept, False when this PIM has
	no evidence, or the text is empty.
	"""
	if not (text or "").strip():
		return False
	try:
		from cetech_pim.services import evidence
	except ImportError:
		return False
	add = getattr(evidence, "add_evidence", None)
	if not callable(add):
		return False
	kind = getattr(evidence, "SHOP_TEXT", None) or STORE_TEXT_EVIDENCE
	add(product_model, kind, text=text, source=source)
	return True


def exact_item(code):
	"""The ERPNext Item whose code is exactly `code`, or None. Reads only.

	The database compares codes without regard to capitals or a space at the end, so the code it
	returns is compared again here: "abc" is not the Item "ABC".
	"""
	code = (code or "").strip()
	if not code:
		return None
	row = frappe.db.get_value("Item", code, ["name", "item_name", "disabled"], as_dict=True)
	if not row:
		return None
	row.exact = row.name == code
	return row


def take_in_item(product_model, item_codes, variant_values=None, variant_label=None, enabled=1):
	"""Add one item to an imported product, with the store's codes for it tried in order.

	- The first code that is exactly an ERPNext Item's code links the item to that Item. Nothing
	  is written to the Item. When that Item is already the item of another product, nothing is
	  added and `ItemNotTakenIn` says which.
	- A code that differs from an Item's code only in capitals or spaces is not taken for it:
	  nothing is added, and `ItemNotTakenIn` names both, so that no second Item is made for the
	  same thing.
	- When no Item has any of the codes, the PIM makes the Item with the item's own PIM code
	  (`services.items.create_sku_with_item`), if PIM Settings allows it.

	``variant_values`` are as for `create_sku_with_item`. Returns ``{"sku", "sku_code",
	"erp_item", "how", "code"}``, where ``how`` is "linked" or "made" and ``code`` is the code
	that found the Item. On any refusal nothing is left behind.
	"""
	from cetech_pim.services.items import create_sku_with_item

	if not product_model or not frappe.db.exists(MODEL, product_model):
		frappe.throw(
			_("Product {0} does not exist any more. Load the list again.").format(product_model),
			frappe.ValidationError,
		)
	codes = []
	for code in item_codes or ():
		code = str(code or "").strip()
		if code and code not in codes:
			codes.append(code)
	for code in codes:
		row = exact_item(code)
		if not row:
			continue
		if not row.exact:
			raise ItemNotTakenIn(
				_(
					"The store's code {0} is written differently from the ERPNext Item {1} (capitals or spaces), so the item was not linked to it. If they are the same thing, correct the code at the store or link the item by hand."
				).format(code, row.name)
			)
		other = frappe.db.get_value(
			SKU, {"erp_item": row.name, "enabled": 1}, ["name", "sku_code", "product_model"], as_dict=True
		)
		if other:
			product = frappe.db.get_value(MODEL, other.product_model, "product_name") or other.product_model
			raise ItemNotTakenIn(
				_(
					"ERPNext Item {0} is already item {1} of the product {2}, so it was not linked a second time. Decide which product it belongs to."
				).format(row.name, other.sku_code or other.name, product)
			)
		return _linked(product_model, row, code, variant_values, variant_label, enabled)
	made = create_sku_with_item(
		product_model,
		variant_values=variant_values or None,
		variant_label=variant_label,
		enabled=enabled,
	)
	return {**made, "how": "made", "code": None}


def _linked(product_model, row, code, variant_values, variant_label, enabled):
	from cetech_pim.services.bulk_items import _value_rows
	from cetech_pim.services.variants import product_variant_dimensions

	if not frappe.has_permission(SKU, "create"):
		frappe.throw(
			_("Your login may not add items to a product. Ask a PIM Manager if it should."),
			frappe.PermissionError,
		)
	dimensions = {d.attribute: d for d in product_variant_dimensions(product_model)}
	sku = frappe.get_doc(
		{
			"doctype": SKU,
			"product_model": product_model,
			"erp_item": row.name,
			"variant_label": variant_label or None,
			"enabled": cint(enabled),
			"variant_values": _value_rows(dict(variant_values or {}), dimensions),
		}
	)
	sku.insert()
	return {
		"sku": sku.name,
		"sku_code": sku.sku_code,
		"erp_item": sku.erp_item,
		"how": "linked",
		"code": code,
		"item_disabled": cint(row.disabled),
	}


def remove_imported_item(sku):
	"""Take away an item an import added: the PIM SKU, and its ERPNext Item only if the PIM made it.

	For a store app's undo. An Item the PIM linked to is never touched. An Item the PIM made is
	removed by `services.items.remove_item_made_by_pim`, which refuses when anything in ERPNext
	uses it. Returns the Item that was removed, or None.
	"""
	from cetech_pim.services.items import check_item_can_go, remove_item_made_by_pim

	row = frappe.db.get_value(SKU, sku, ["name", "erp_item", "item_made_by_pim"], as_dict=True)
	if not row:
		return None
	made = cint(row.item_made_by_pim) and row.erp_item and frappe.db.exists("Item", row.erp_item)
	if made:
		# Before anything is removed, so that a refusal leaves the item as it was.
		check_item_can_go(row.erp_item)
	frappe.delete_doc(SKU, row.name)
	if cint(row.item_made_by_pim) and row.erp_item:
		return remove_item_made_by_pim(row.erp_item)
	return None
