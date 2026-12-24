# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Whether a product has reached each shop, as the store apps tell it.

The PIM sends nothing and does not know. A store app that does answers the hook `pim_product_in_shops`
with a method that takes a PIM Product Model's name and gives, for each shop, `shop`, `title`, `key`, `label`
(staff words, shown as they are), `tone` (green, blue, orange or gray) and `note` (what to do, or
empty). It gives nothing to a person who may not see its records.
"""

import frappe

HOOK = "pim_product_in_shops"
TONES = frozenset({"green", "blue", "orange", "gray"})


def in_shops(product):
	"""The rows of every store app. One that fails is logged and left out: the page still opens."""
	rows = []
	for method in frappe.get_hooks(HOOK):
		try:
			answer = frappe.get_attr(method)(product) or []
			rows.extend(_row(row) for row in answer if row.get("label"))
		except Exception:
			frappe.log_error(title="PIM: a store app could not say where a product is")
	return rows


def _row(row):
	tone = row.get("tone")
	return {
		"key": str(row.get("key") or ""),
		"title": str(row.get("title") or row.get("shop") or ""),
		"label": str(row["label"]),
		"tone": tone if tone in TONES else "gray",
		"note": str(row.get("note") or ""),
	}
