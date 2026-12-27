# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Whether a product has reached each shop, as the store apps tell it.

The PIM sends nothing and does not know. A store app that does answers the hook `pim_product_in_shops`
with a method that takes a PIM Product Model's name and gives, for each shop, `shop`, `title`, `key`, `label`
(staff words, shown as they are), `tone` (green, blue, orange or gray) and `note` (what to do, or
empty). It gives nothing to a person who may not see its records.

A store app may also say how far the product has come at the shop (D81): `stage`, the steps `stages`
(each `key`, `label`, `number`, `state`, `note`), `last` (the last thing known for certain: `result`,
`when`), `who` puts it right, the shop's sales surfaces `surfaces`, and `retry` (`label`, `method`,
`args`, `confirm`, and `helps`: sending it again is the thing to do) for a login that may try again.
`sellers` names the companies that sell in each of those surfaces: `{surface: [names]}`.
`go` (`label`, `address` on this site) is where a person says whether an update arrived. A row without
`stage` is passed on as before.
The PIM draws what it is told and adds nothing: it never says a shop shows a product on its own.
"""

import frappe
from frappe.utils import cint

from cetech_pim.services import asked_for

HOOK = "pim_product_in_shops"
TONES = frozenset({"green", "blue", "orange", "gray"})
# The states of one step, as the shared strip of steps draws them (public/js/pim_journey.js).
STATES = frozenset({"done", "todo", "waiting", "blocked", "open"})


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
	shown = {
		"key": str(row.get("key") or ""),
		"title": str(row.get("title") or row.get("shop") or ""),
		"label": str(row["label"]),
		"tone": tone if tone in TONES else "gray",
		"note": str(row.get("note") or ""),
	}
	if row.get("stage"):
		shown.update(_reach(row))
	return shown


def _way(go):
	"""A label and an address on this site, or nothing."""
	go = go if isinstance(go, dict) else {}
	label, address = asked_for.words(go, "label"), asked_for.address(go.get("address"))
	return {"label": label, "address": address} if label and address else None


def _sellers(told):
	"""``{surface: [company names]}``, without what is empty or of another shape."""
	found = {}
	for surface, names in (told if isinstance(told, dict) else {}).items():
		names = [str(name) for name in names if name] if isinstance(names, list | tuple) else []
		if names:
			found[str(surface)] = names
	return found


def _reach(row):
	"""How far it has come at one shop, in the shapes the page draws. Anything else is left out."""
	last = row.get("last") if isinstance(row.get("last"), dict) else {}
	retry = row.get("retry") if isinstance(row.get("retry"), dict) else {}
	args = retry.get("args") if isinstance(retry.get("args"), dict) else {}
	return {
		"shop": str(row.get("shop") or ""),
		"surfaces": [str(code) for code in row.get("surfaces") or []],
		"sellers": _sellers(row.get("sellers")),
		"stage": str(row["stage"]),
		"stages": [
			{
				"key": str(step.get("key") or ""),
				"label": str(step["label"]),
				"number": cint(step.get("number")),
				"state": step.get("state") if step.get("state") in STATES else "todo",
				"note": str(step.get("note") or ""),
			}
			for step in row.get("stages") or []
			if isinstance(step, dict) and step.get("label")
		],
		"last": {"result": str(last["result"]), "when": str(last.get("when") or "")}
		if last.get("result")
		else None,
		"who": str(row.get("who") or ""),
		"retry": {
			"label": str(retry.get("label") or ""),
			"method": retry["method"],
			"args": {str(key): str(value) for key, value in args.items()},
			"confirm": str(retry.get("confirm") or ""),
			"helps": bool(retry.get("helps")),
		}
		if isinstance(retry.get("method"), str) and retry["method"]
		else None,
		"go": _way(row.get("go")),
	}
