# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""PIM SKU enrichment.

The ERPNext Item named by `erp_item` is authoritative for item code, stock UOM,
stock ledger, valuation, price, and accounting. This module only reads that
Item so the PIM record can show a read-only snapshot. It must not save the
Item or post stock or ledger documents.

The one exception is `services/items.py`: when PIM Settings allows it, a new SKU
saved without an Item gets one made for it there (D14, 18 Nov 2026).
"""

import frappe
from frappe import _

ITEM_SNAPSHOT_FIELDS = ("item_code", "item_name", "stock_uom")


def validate_sku(doc):
	_validate_product_model(doc)
	from cetech_pim.services.variants import validate_variant_values

	validate_variant_values(doc)
	from cetech_pim.services.items import make_item_for_sku

	_keep_item_made_by_pim(doc)
	# Only when the switch is on and the SKU names no Item. It gives the PIM code first.
	make_item_for_sku(doc)
	item = _read_item(doc.erp_item)
	_reject_template(doc)
	# Copy the operational identity onto the PIM row. This does not write the Item.
	doc.item_code = item.item_code
	doc.item_name = item.item_name
	doc.stock_uom = item.stock_uom
	_reject_duplicate_active_mapping(doc)
	doc.active_item_key = active_item_key_for(doc.erp_item, doc.enabled)
	# Last, so a save refused above does not take a number.
	from cetech_pim.services.sku_codes import assign_sku_code

	assign_sku_code(doc)


def _keep_item_made_by_pim(doc):
	"""The mark says the PIM made the Item. It is set by `make_item_for_sku` only, never entered."""
	if doc.is_new():
		doc.item_made_by_pim = 0
		return
	doc.item_made_by_pim = frappe.db.get_value("PIM SKU", doc.name, "item_made_by_pim") or 0


def copy_item_snapshot(doc):
	"""Put the Item's own code, name, and stock unit on the SKU, if the Item exists.

	The three fields are derived, never entered. The controller calls this before
	Frappe checks links, so a typed or forged value is replaced and is not itself
	validated. A missing Item is left for the link check and `validate_sku` to report.
	"""
	if not doc.erp_item:
		return
	item = frappe.db.get_value("Item", doc.erp_item, ITEM_SNAPSHOT_FIELDS, as_dict=True)
	if not item:
		return
	for fieldname in ITEM_SNAPSHOT_FIELDS:
		doc.set(fieldname, item.get(fieldname))


def active_item_key_for(erp_item, enabled):
	"""The Item while the SKU is enabled, otherwise NULL so disabled SKUs can repeat.

	The column is unique. The check above gives the friendly message; this key makes
	the database refuse the second row when two saves race past that check.
	"""
	if not erp_item or not int(enabled or 0):
		return None
	return erp_item


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def item_link_query(doctype, txt, searchfield, start, page_len, filters):
	"""Items for the SKU form's ERPNext Item box: the code and the name, nothing else.

	Catalogue staff cannot list Items, so this lookup reads the two identifying
	columns directly. It takes no filter and no sort from the caller, so it cannot
	be used to ask a question about cost or price. An exact code is listed first,
	which is how Frappe confirms a typed value. A template (an Item that only groups its variants) is
	not offered: it is never stocked or sold, so it cannot be the item of a SKU.
	"""
	del doctype, searchfield, filters
	if not frappe.has_permission("PIM SKU", "read"):
		return []
	text = (txt or "").strip()
	return frappe.db.sql(
		"""
		select name, item_name
		from `tabItem`
		where (name like %(like)s or item_name like %(like)s) and has_variants = 0
		order by (name = %(exact)s) desc, item_name asc, name asc
		limit %(start)s, %(page_len)s
		""",
		{
			"like": f"%{text}%",
			"exact": text,
			"start": int(start or 0),
			"page_len": int(page_len or 20),
		},
	)


@frappe.whitelist()
def read_item_snapshot(erp_item=None):
	"""Code, name, and stock unit of one Item, shown on the SKU form before it is saved."""
	if not frappe.has_permission("PIM SKU", "read"):
		frappe.throw(
			_("Your login may not open PIM SKUs. Ask a PIM Manager if it should."), frappe.PermissionError
		)
	if not erp_item:
		return {}
	row = frappe.db.get_value("Item", erp_item, ITEM_SNAPSHOT_FIELDS, as_dict=True)
	return dict(row) if row else {}


def _validate_product_model(doc):
	if not doc.product_model:
		frappe.throw(_("Product Model is required."), frappe.ValidationError)
	model = frappe.db.get_value("PIM Product Model", doc.product_model, ["name", "enabled"], as_dict=True)
	if not model:
		frappe.throw(
			_("Product Model {0} does not exist.").format(doc.product_model),
			frappe.ValidationError,
		)
	previous = doc.get_doc_before_save()
	model_changed = doc.is_new() or (previous and previous.product_model != doc.product_model)
	if model_changed and not model.enabled:
		frappe.throw(
			_("Product Model {0} is disabled and cannot be assigned to a new SKU.").format(doc.product_model),
			frappe.ValidationError,
		)


def _read_item(erp_item):
	if not erp_item:
		frappe.throw(
			_(
				"Choose the ERPNext Item for this item. If it is not offered, ask whoever looks after ERPNext Items."
			),
			frappe.ValidationError,
		)
	item = frappe.db.get_value("Item", erp_item, ["name", *ITEM_SNAPSHOT_FIELDS], as_dict=True)
	if not item:
		frappe.throw(_("ERPNext Item {0} does not exist.").format(erp_item), frappe.ValidationError)
	return item


def _reject_template(doc):
	"""Refuse an ERPNext template as the item of a SKU. A link saved before this rule is let through."""
	if not doc.has_value_changed("erp_item"):
		return
	if frappe.db.get_value("Item", doc.erp_item, "has_variants"):
		frappe.throw(
			_(
				"ERPNext Item {0} only groups its variants and is never stocked or sold itself. Choose the variant, such as the size or colour, instead."
			).format(doc.erp_item),
			frappe.ValidationError,
		)


def _reject_duplicate_active_mapping(doc):
	if not doc.enabled:
		return
	existing = frappe.db.get_value(
		"PIM SKU",
		{"erp_item": doc.erp_item, "enabled": 1},
		"name",
	)
	if existing and existing != doc.name:
		code, product = frappe.db.get_value("PIM SKU", existing, ["sku_code", "product_model"])
		frappe.throw(
			_(
				"ERPNext Item {0} is already item {1} of the product {2}. Use that item, or choose another ERPNext Item."
			).format(
				doc.erp_item,
				code or existing,
				frappe.db.get_value("PIM Product Model", product, "product_name") or product,
			),
			frappe.ValidationError,
		)
