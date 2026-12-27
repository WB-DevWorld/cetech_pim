# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Approved products that a shop did not take, on My Work of whoever may send them again (D81 point 18).

The PIM does not send anything: a store app does, and it alone knows how a sending went. It answers one
hook, and the PIM never imports it. The hook may be missing, and one that fails is logged and left out:

- `pim_products_not_taken`: ``fn()`` gives, for this login, rows of ``product`` (the name of a PIM
  Product Model), ``shops`` (the names of the shops that did not take it) and ``unsure`` (those whose
  answer never came). It gives nothing to a login that may not send a product again.

What went wrong, and the press that sends it again, are on the product's page (`pim_product_in_shops`).
"""

from frappe.utils import cstr

from cetech_pim.services import asked_for

HOOK = "pim_products_not_taken"
LOG = "PIM: a store app could not say which products a shop did not take"


def products():
	"""``{product: {"shops": [names], "unsure": [names]}}``, in the order the store app gives."""
	found = {}
	for answer in asked_for.answers(HOOK, title=LOG):
		if not isinstance(answer, list | tuple):
			continue
		for row in answer:
			name = cstr(row.get("product")) if isinstance(row, dict) else ""
			at = {key: _names(row.get(key)) for key in ("shops", "unsure")} if name else {}
			if any(at.values()):
				mine = found.setdefault(name, {"shops": [], "unsure": []})
				for key, names in at.items():
					mine[key] += names
	return found


def _names(values):
	names = [" ".join(cstr(value).split()) for value in values] if isinstance(values, list | tuple) else []
	return [name for name in names if name]
