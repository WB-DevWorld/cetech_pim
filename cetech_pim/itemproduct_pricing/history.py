# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Price History: one line for every change of a selling price or a landed cost (D71).

The lines are written here and nowhere else, are never changed, and stay when the Item is deleted.
"""

from contextlib import contextmanager

import frappe
from frappe import _
from frappe.utils import cint, flt, now_datetime

RECORD = "Price History"
PRICE = "Price"
COST = "Landed cost"


@contextmanager
def because(reason):
	"""Say why the prices saved inside this block change."""
	before = frappe.flags.itemproduct_price_reason
	frappe.flags.itemproduct_price_reason = reason
	try:
		yield
	finally:
		frappe.flags.itemproduct_price_reason = before


def write(kind, item_code, old, new, **values):
	if flt(old, 6) == flt(new, 6) or frappe.flags.in_install or not frappe.db.exists("DocType", RECORD):
		return
	doc = frappe.new_doc(RECORD)
	doc.update(
		{
			"item_code": item_code,
			"item_name": frappe.db.get_value("Item", item_code, "item_name"),
			"kind": kind,
			"old_value": flt(old),
			"new_value": flt(new),
			"changed_by": frappe.session.user,
			"changed_on": now_datetime(),
			"reason": frappe.flags.itemproduct_price_reason
			or _("Set by a person, a sheet or another programme"),
			**values,
		}
	)
	doc.insert(ignore_permissions=True)


def _price_values(doc):
	return {
		"price_list": doc.price_list,
		"customer": doc.get("customer"),
		"currency": doc.get("currency"),
		"uom": doc.get("uom"),
	}


def price_saved(doc, method=None):
	"""Item Price on_update (a new one included)."""
	if not cint(doc.get("selling")):
		return
	before = doc.get_doc_before_save()
	write(
		PRICE,
		doc.item_code,
		before.price_list_rate if before else 0,
		doc.price_list_rate,
		**_price_values(doc),
	)


def price_deleted(doc, method=None):
	"""Item Price on_trash."""
	if cint(doc.get("selling")):
		with because(_("The price was deleted")):
			write(PRICE, doc.item_code, doc.price_list_rate, 0, **_price_values(doc))
