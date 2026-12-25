# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Items whose goods expire or can hurt somebody, and that have no batches in ERPNext yet (D70).

One line for each Item, with whether stock has moved, because that decides what can still be done.
It lists nothing while PIM Settings has Batches for Goods That Expire unticked. It only reads.
"""

import frappe
from frappe import _

from cetech_pim.pim.report._queries import require_report
from cetech_pim.services import batches
from cetech_pim.services.product_kinds import kinds

FAMILIES_NAMED = 10


def execute(filters=None):
	require_report("PIM SKU")
	if not batches.switched_on():
		return (
			_columns(),
			[],
			_("Nothing is listed while Batches for Goods That Expire is not ticked in PIM Settings."),
		)
	rows = _rows()
	moved = (filters or {}).get("stock_moved")
	if moved in ("0", "1", 0, 1):
		rows = [row for row in rows if row["stock_moved"] == int(moved)]
	return _columns(), rows, _message()


def _columns():
	return [
		{"label": _("Item"), "fieldname": "item", "fieldtype": "Data", "width": 130},
		{"label": _("Item Name"), "fieldname": "item_name", "fieldtype": "Data", "width": 200},
		{"label": _("Stock Already Moved"), "fieldname": "stock_moved", "fieldtype": "Check", "width": 160},
		{"label": _("What Can Still Be Done"), "fieldname": "to_do", "fieldtype": "Data", "width": 360},
		{"label": _("Needs"), "fieldname": "needs", "fieldtype": "Data", "width": 210},
		{"label": _("Product"), "fieldname": "product_name", "fieldtype": "Data", "width": 200},
		{"label": _("Kind of Product"), "fieldname": "family_name", "fieldtype": "Data", "width": 180},
	]


def _families():
	return frappe.get_all(
		"PIM Product Family",
		filters={"enabled": 1},
		fields=["name", "family_name", "ready_made_kind"],
		order_by="family_name asc",
	)


def _rows():
	kind_by_family = {
		row.name: kind
		for row in _families()
		if (kind := batches.kind_of(row.name, row.ready_made_kind)) in batches.marks()
	}
	if not kind_by_family:
		return []
	items = frappe.db.sql(
		"""
		select sku.erp_item as item, item.item_name, item.is_stock_item, item.has_batch_no,
			item.has_expiry_date, model.name as product, model.product_name, model.product_family,
			family.family_name
		from `tabPIM SKU` sku
		join `tabItem` item on item.name = sku.erp_item
		join `tabPIM Product Model` model on model.name = sku.product_model
		join `tabPIM Product Family` family on family.name = model.product_family
		where sku.enabled = 1 and item.disabled = 0 and model.product_family in %(families)s
		order by family.family_name, model.product_name, item.name
		""",
		{"families": tuple(kind_by_family)},
		as_dict=True,
	)
	keeps = batches._keeps_for(list({item["product"] for item in items}))
	found = []
	for item in items:
		needed = batches.needs(kind_by_family[item.product_family], keeps.get(item["product"]))
		if needed and batches.lacking(needed, item):
			found.append((item, needed))
	moved = batches.stock_moved(item["item"] for item, _needed in found)
	rows = [
		{
			"item": item["item"],
			"item_name": item.item_name,
			"product": item["product"],
			"product_name": item.product_name,
			"family_name": item.family_name,
			"needs": batches.words(needed),
			"stock_moved": int(item["item"] in moved),
			"to_do": batches.what_can_be_done(needed, item, item["item"] in moved),
		}
		for item, needed in found
	]
	# What can still be put right comes first.
	rows.sort(key=lambda row: row["stock_moved"])
	return rows


def _message():
	lines = [_("The PIM reads the Items and changes none.")]
	if not batches.activated():
		lines.append(batches._activate_first())
	known = kinds()
	own = [
		row.family_name for row in _families() if batches.kind_of(row.name, row.ready_made_kind) not in known
	]
	if own:
		named = ", ".join(own[:FAMILIES_NAMED]) + (" …" if len(own) > FAMILIES_NAMED else "")
		lines.append(
			_(
				"Kinds of product that did not come from the ready-made list are not looked at, because the PIM does not know what they are ({0}): {1}. Look at their Items yourself."
			).format(len(own), frappe.utils.escape_html(named))
		)
	return " ".join(lines)
