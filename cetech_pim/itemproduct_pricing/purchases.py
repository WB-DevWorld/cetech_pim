# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The cost of the floors taken from purchases (requirement 6.1, 23 Dec 2026).

Off until ItemProduct Pricing Settings' "Cost the Floors Are Worked Out From" is set to the latest
purchase cost. Then, when a Purchase Receipt, a Purchase Invoice that updates stock, or a Landed
Cost Voucher is submitted, each line of an Item that the voucher's company owns records the cost of
one stock unit in the module's own Purchase Cost record, and the Item's floors are worked out
again. The cost is ERPNext's valuation rate on the line: the price paid, non-recoverable taxes and
the landed cost vouchers' charges, per stock unit. Recoverable VAT is not in it.

A line of a company that does not own the Item (the shop buying from its supplier, for one) is
left alone: the floors belong to the owner's cost. The Item itself is never written. A cancelled
voucher takes back the cost it recorded; the Item then uses its typed Landed Cost until it is
bought again.
"""

import frappe
from frappe.utils import flt

from cetech_pim.itemproduct_pricing import engine

RECEIPTS = ("Purchase Receipt", "Purchase Invoice")


def _in_use():
	return engine.settings().cost_source == engine.PURCHASE_COST and frappe.db.exists(
		"DocType", engine.PURCHASE_COST_RECORD
	)


def _record(item_code, company, cost, voucher_type, voucher_no, posting_date):
	name = frappe.db.exists(engine.PURCHASE_COST_RECORD, {"item_code": item_code})
	record = (
		frappe.get_doc(engine.PURCHASE_COST_RECORD, name)
		if name
		else frappe.new_doc(engine.PURCHASE_COST_RECORD)
	)
	if name and record.posting_date and posting_date and str(record.posting_date) > str(posting_date):
		# An older voucher (a late Landed Cost Voucher on an old receipt) does not replace a newer cost.
		if (record.voucher_type, record.voucher_no) != (voucher_type, voucher_no):
			return False
	record.update(
		{
			"item_code": item_code,
			"company": company,
			"cost": cost,
			"voucher_type": voucher_type,
			"voucher_no": voucher_no,
			"posting_date": posting_date,
		}
	)
	record.flags.ignore_permissions = True
	# The voucher is the one being submitted; its link is not looked up again.
	record.flags.ignore_links = True
	record.save()
	return True


def take_costs(doc):
	"""Record the cost of each owned Item on a submitted receipt or invoice. Returns the Items changed."""
	if doc.doctype == "Purchase Invoice" and not doc.get("update_stock"):
		return []
	if doc.get("is_return"):
		return []
	changed = []
	for row in doc.get("items") or []:
		if not row.get("item_code") or flt(row.get("valuation_rate")) <= 0:
			continue
		item = frappe.get_cached_doc("Item", row.item_code)
		if engine.item_company(item) != doc.company:
			continue
		if _record(
			row.item_code,
			doc.company,
			flt(row.valuation_rate, 6),
			doc.doctype,
			doc.name,
			doc.get("posting_date"),
		):
			changed.append(row.item_code)
	for code in dict.fromkeys(changed):
		engine.refresh_item_floors(code)
	return changed


def receipt_submitted(doc, method=None):
	"""Purchase Receipt / Purchase Invoice on_submit."""
	if _in_use():
		take_costs(doc)


def receipt_cancelled(doc, method=None):
	"""Purchase Receipt / Purchase Invoice on_cancel: take back the cost this voucher recorded."""
	if not frappe.db.exists("DocType", engine.PURCHASE_COST_RECORD):
		return
	for record in frappe.get_all(
		engine.PURCHASE_COST_RECORD,
		filters={"voucher_type": doc.doctype, "voucher_no": doc.name},
		fields=["name", "item_code"],
	):
		frappe.delete_doc(engine.PURCHASE_COST_RECORD, record.name, ignore_permissions=True, force=True)
		engine.refresh_item_floors(record.item_code)


def landed_cost_voucher_changed(doc, method=None):
	"""Landed Cost Voucher on_submit / on_cancel: ERPNext has just put the charges on the receipts'
	lines, so the receipts' costs are read again."""
	if not _in_use():
		return
	for row in doc.get("purchase_receipts") or []:
		if row.receipt_document_type not in RECEIPTS:
			continue
		receipt = frappe.get_doc(row.receipt_document_type, row.receipt_document)
		if receipt.docstatus == 1:
			take_costs(receipt)
