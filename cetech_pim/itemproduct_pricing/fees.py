# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""What a customer abroad pays for having a product sent: delivery, import duty and customs fee (D84).

Staff write one Item Country Fee for each product and country, in the currency of the business that owns the
goods. The three amounts stay apart, because the customs papers and the books need them apart, although the
customer reads one delivery charge. They are never part of the landed cost, the lowest price or a price.

- No row for a country: the product is not sold there. Never "free".
- A size or colour with a row of its own uses it; the others use the row of their product.
- An amount of 0 counts only when a person ticked that it is right.
- The country of the business itself has no row: its deliveries are priced by the shop's own steps.
- Duty and customs fee are for each piece. Delivery is for each piece too, unless there is an amount for a
  further piece: then the dearest piece of the parcel pays in full and each other one its further amount.

Nothing is sent to a shop from here. Whoever sends it reads ``fee_for`` or ``table_of``.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt

RECORD = "Item Country Fee"
AMOUNTS = ("delivery", "import_duty", "customs_fee")
FIELDS = (
	"name",
	"item_code",
	"country",
	"currency",
	"delivery",
	"further_piece",
	"import_duty",
	"customs_fee",
	"checked_on",
)


def validate_fee(doc):
	from cetech_pim.itemproduct_pricing import engine

	doc.company = engine.item_company(frappe.get_cached_doc("Item", doc.item_code))
	doc.currency = engine.company_currency(doc.company)
	if doc.country and doc.country == frappe.get_cached_value("Company", doc.company, "country"):
		frappe.throw(
			_(
				"{0} is the country of {1} itself. Deliveries there are priced by the shop, so they have no row here."
			).format(doc.country, doc.company)
		)
	same = frappe.db.get_value(
		RECORD, {"item_code": doc.item_code, "country": doc.country, "name": ["!=", doc.name or ""]}
	)
	if same:
		frappe.throw(
			_("{0} already has its fees for {1}. Change that row.").format(doc.item_code, doc.country),
			frappe.DuplicateEntryError,
		)
	for field in (*AMOUNTS, "further_piece"):
		if flt(doc.get(field)) < 0:
			frappe.throw(_("{0} cannot be below zero.").format(_(doc.meta.get_label(field))))
	if flt(doc.further_piece) > flt(doc.delivery):
		frappe.throw(_("A further piece cannot cost more to deliver than the first one."))
	empty = [_(doc.meta.get_label(field)) for field in AMOUNTS if not flt(doc.get(field))]
	if empty and not cint(doc.zero_is_right):
		frappe.throw(
			_(
				"No amount for: {0}. Write it, or tick An Amount of 0 Is Right when there really is none."
			).format(", ".join(empty))
		)


def table_of(items, countries=None):
	"""``{(Item, country): its row}`` for these Items, a version without its own row with its product's."""
	items = list(dict.fromkeys(items))
	parents = {
		row.name: row.variant_of
		for row in frappe.get_all(
			"Item", filters={"name": ["in", items or [""]]}, fields=["name", "variant_of"]
		)
	}
	wanted = {*items, *(parent for parent in parents.values() if parent)}
	filters = {"item_code": ["in", list(wanted) or [""]]}
	if countries:
		filters["country"] = ["in", list(countries)]
	rows = {
		(row.item_code, row.country): row
		for row in frappe.get_all(RECORD, filters=filters, fields=list(FIELDS))
	}
	found = {}
	for item in items:
		for (code, country), row in rows.items():
			if code == item or (code == parents.get(item) and (item, country) not in rows):
				found[(item, country)] = row
	return found


def fee_for(item_code, country):
	"""The row that counts for this Item and country, or None: then it is not sold there."""
	return table_of([item_code], [country]).get((item_code, country))
