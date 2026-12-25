# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The products a customer may also need with this one (D51).

A gas regulator needs a hose, clips and leak spray. A person picks them on the product, in the order
a shop shows them; the PIM never guesses one. It goes one way: the regulator names the hose, and the
hose says nothing of the regulator unless somebody picks it there too.

It is a suggestion beside the product and says nothing about the product itself, so a change needs no
new approval and it is not in the sealed copy. Other apps ask ``cetech_pim.api.goes_with``.
"""

import frappe
from frappe import _
from frappe.utils import cint

from cetech_pim.services.shop_media import may_choose

# A product no longer sold is not suggested. It stays on the list, for a person to replace.
from cetech_pim.services.where_sold import RETIRED

DOCTYPE = "PIM Product Goes With"
PRODUCT = "PIM Product Model"
MOST = 12


def goes_with(products):
	"""``{product: [product codes]}``, in the order a person gave them.

	Without the ones that are switched off, discontinued or archived. A product named here may not be
	in the shop that asks: a store app or a shop leaves out what it does not have.
	"""
	return {
		product: [row.goes_with for row in _rows(product) if _in_use(row)] for product in products if product
	}


def _rows(product):
	"""The products picked, in their order, each with what is needed to show it and to leave it out."""
	picked = frappe.get_all(
		DOCTYPE,
		filters={"parent": product, "parenttype": PRODUCT},
		fields=["goes_with"],
		order_by="idx asc",
	)
	found = {
		row.name: row
		for row in frappe.get_all(
			PRODUCT,
			filters={"name": ["in", [row.goes_with for row in picked] or [""]]},
			fields=["name", "product_name", "brand", "enabled", "lifecycle_status"],
		)
	}
	return [row.update(found[row.goes_with]) for row in picked if row.goes_with in found]


def _in_use(row):
	return bool(cint(row.enabled)) and row.lifecycle_status not in RETIRED


def validate_goes_with(doc):
	"""PIM Product Model: each product once, never the product itself, and not more than a shop can show."""
	picked = [row.goes_with for row in doc.get("goes_with") or []]
	before = doc.get_doc_before_save()
	if before and picked == [row.goes_with for row in before.get("goes_with") or []]:
		return
	if before and not may_choose(doc.name):
		frappe.throw(
			_(
				"Your login may not change Goes Well With on this product now. A PIM Manager can at any time, and a PIM Editor while it is a draft."
			),
			frappe.PermissionError,
		)
	if len(picked) > MOST:
		frappe.throw(
			_("Pick at most {0} products under Goes Well With. A customer reads only the first few.").format(
				MOST
			),
			frappe.ValidationError,
		)
	seen = set()
	for name in picked:
		if name == doc.name:
			frappe.throw(_("A product cannot go with itself. Pick another one."), frappe.ValidationError)
		if name in seen:
			frappe.throw(
				_("{0} is already under Goes Well With.").format(
					frappe.db.get_value(PRODUCT, name, "product_name") or name
				),
				frappe.ValidationError,
			)
		seen.add(name)


def forget_product(product):
	"""A product is being deleted: take it off every other product's list, or the delete is refused."""
	frappe.db.delete(DOCTYPE, {"goes_with": product})


# ---------------------------------------------------------------- the product page


def for_page(doc):
	"""The list as the product page shows it, and whether this person may change it."""
	from cetech_pim.services.simple import _main_pictures

	rows = _rows(doc.name)
	pictures = _main_pictures([row.goes_with for row in rows])
	return {
		"rows": [
			{
				"name": row.goes_with,
				"product_name": row.product_name,
				"brand": row.brand or "",
				"picture": pictures.get(row.goes_with, ""),
				"in_use": _in_use(row),
			}
			for row in rows
		],
		"can_choose": may_choose(doc.name) and bool(doc.has_permission("write")),
		"full": len(rows) >= MOST,
	}


@frappe.whitelist(methods=["POST"])
def choose(name, products):
	"""Keep the whole list, in its order, and give the page back as it now stands."""
	from cetech_pim.services.simple import product

	doc = frappe.get_doc(PRODUCT, name, for_update=True)
	doc.check_permission("write")
	doc.set("goes_with", [{"goes_with": row} for row in frappe.parse_json(products) or []])
	doc.save()
	return product(name)
