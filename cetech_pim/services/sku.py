# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""PIM SKU enrichment.

The ERPNext Item named by `erp_item` is authoritative for item code, stock UOM,
stock ledger, valuation, price, and accounting. This module only reads that
Item so the PIM record can show a read-only snapshot. It must not save the
Item or post stock or ledger documents.
"""

import frappe
from frappe import _

ITEM_SNAPSHOT_FIELDS = ("item_code", "item_name", "stock_uom")


def validate_sku(doc):
	_validate_product_model(doc)
	item = _read_item(doc.erp_item)
	# Copy the operational identity onto the PIM row. This does not write the Item.
	doc.item_code = item.item_code
	doc.item_name = item.item_name
	doc.stock_uom = item.stock_uom
	_reject_duplicate_active_mapping(doc)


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
		frappe.throw(_("ERPNext Item is required."), frappe.ValidationError)
	item = frappe.db.get_value("Item", erp_item, ["name", *ITEM_SNAPSHOT_FIELDS], as_dict=True)
	if not item:
		frappe.throw(_("ERPNext Item {0} does not exist.").format(erp_item), frappe.ValidationError)
	return item


def _reject_duplicate_active_mapping(doc):
	if not doc.enabled:
		return
	existing = frappe.db.get_value(
		"PIM SKU",
		{"erp_item": doc.erp_item, "enabled": 1},
		"name",
	)
	if existing and existing != doc.name:
		frappe.throw(
			_("ERPNext Item {0} is already linked to active PIM SKU {1}.").format(doc.erp_item, existing),
			frappe.ValidationError,
		)
