# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Photos of many products at once (D44). Off until a PIM Manager switches it on in PIM Settings.

Somebody who unpacks a delivery takes all the photos first and sorts them out afterwards. The page
``pim-many-photos`` divides the photos into products and keeps each product's photos as an ordinary
check-in, through `services/check_in.py` and nothing else. This module lists the check-ins that are
waiting and makes the products a person has confirmed, several in one press, each by
`check_in.make_product`: the same checks, the same product.
"""

import frappe
from frappe import _
from frappe.utils import cint, cstr

from cetech_pim.services import check_in, simple

# Shown, and made, in one go. Each row looks for the same goods in the PIM and in ERPNext.
MOST_ROWS = 20
# Photos chosen at once: a phone holds them all in memory until they are sent.
MOST_FILES = 60


def is_on():
	return bool(cint(frappe.db.get_single_value("PIM Settings", "check_in_many")))


@frappe.whitelist()
def overview():
	"""The page: what may be done, the kinds of product, and the photos waiting to become products."""
	check_in._require_may_add()
	page = {"on": is_on(), "most_files": MOST_FILES, "most_photos": check_in.MOST_PHOTOS}
	if not page["on"]:
		return page
	page["families"] = simple.choices("family")
	page["reads"] = check_in.state()["reads"]
	return page | rows()


@frappe.whitelist()
def rows():
	"""The check-ins waiting, the person's own first, with what was read from each."""
	_require_on()
	waiting = check_in.waiting()
	result = []
	for row in waiting[:MOST_ROWS]:
		page = check_in.state(row["name"])
		read = page["read"]
		result.append(
			{
				"name": row["name"],
				"picture": row["picture"],
				"count": row["count"],
				"by": page["taken_by"],
				"read_state": page["read_state"],
				"read_message": page["read_message"],
				"product_name": read["product_name"],
				"family": read["family"],
				"brand": read["brand"],
				"manufacturer_model": read["manufacturer_model"],
				"take_again": len([photo for photo in page["photos"] if photo["take_again"]]),
				"same": page["same"][:1],
			}
		)
	return {"rows": result, "more": len(waiting) - len(result)}


@frappe.whitelist(methods=["POST"])
def make(products):
	"""Make a product of each confirmed row. One that cannot be made does not stop the others.

	``products``: ``[{"check_in", "product_name", "product_family", "brand", "manufacturer_model"}]``.
	"""
	_require_on()
	wanted = frappe.parse_json(products) if isinstance(products, str) else products
	wanted = [row for row in wanted or [] if isinstance(row, dict) and row.get("check_in")]
	if not wanted:
		frappe.throw(_("Tick at least one product."), frappe.ValidationError)
	if len(wanted) > MOST_ROWS:
		frappe.throw(
			_("That is {0} products. Make at most {1} at a time.").format(len(wanted), MOST_ROWS),
			frappe.ValidationError,
		)
	made, failed = [], []
	for index, row in enumerate(wanted, start=1):
		point = f"pim_check_in_many_{index}"
		frappe.db.savepoint(point)
		label = " ".join(cstr(row.get("product_name")).split())
		try:
			name = check_in.make_product(
				cstr(row["check_in"]),
				label,
				cstr(row.get("product_family")),
				brand=row.get("brand"),
				manufacturer_model=row.get("manufacturer_model"),
			)["name"]
			made.append({"check_in": row["check_in"], "product": name, "label": label})
		except simple.ROW_ERRORS as exc:
			frappe.db.rollback(save_point=point)
			frappe.clear_messages()
			failed.append({"check_in": row["check_in"], "label": label, "message": simple._plain(exc)})
	return {"made": made, "failed": failed}


def _require_on():
	check_in._require_may_add()
	if not is_on():
		frappe.throw(
			_(
				"Photos of many products at once is switched off. A PIM Manager switches it on in PIM Settings."
			),
			frappe.ValidationError,
		)
