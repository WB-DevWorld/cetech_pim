# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Products that customers asked for and the PIM does not have yet (D81 point 17).

A customer asks for something nobody has sold here. Before it can be bought it needs a product, and
a stock item in ERPNext. The PIM does not know who asked for what: a store app does. It answers
four hooks, and the PIM never imports it. Each hook may be missing, and one that fails is logged and
left out, so that no page of the PIM depends on it:

- `pim_products_asked_for`: ``fn()`` gives what waits for a product, for this login: rows of ``key``,
  ``words`` (what customers asked for, in their words), ``line`` (staff words, such as "2 customers,
  5 pieces"), ``mark`` (short, may be empty) and ``go`` (the address of the request, empty for a login
  that may not read it). The PIM asks it only for somebody who may add products.
- `pim_product_asked_for`: ``fn(product)`` gives nothing, or that customers wait for this product:
  ``line``, ``why`` (one sentence), ``state`` (one of `STATES`), ``go`` and ``label``.
- `pim_products_goods_here`: ``fn(products)`` gives those of these products whose goods have come, all of
  them or the first pieces. One question for a whole list, so that its rows can lead to the photos.
- `pim_product_added_for`: ``fn(product, key)`` is told which product it is, once it was made or once a
  person said that one the PIM has is the one asked for. It may refuse with a ``ValidationError`` in
  staff words. Any other failure is logged, and never undoes the product.

No answer carries the name of a customer: these lines are read by everybody who prepares products.
"""

import frappe
from frappe import _
from frappe.utils import cstr

from cetech_pim.services.same_moment import back_to

WAITING = "pim_products_asked_for"
OF_PRODUCT = "pim_product_asked_for"
GOODS_HERE = "pim_products_goods_here"
ADDED = "pim_product_added_for"

# The product has no stock item yet; it has some and a person chooses one on the request; the request
# has it and goes on; the goods customers waited for have come.
STATES = frozenset({"needs_item", "choose", "goes_on", "goods_here"})
COULD_NOT_SAY = "PIM: a store app could not say what customers asked for"


def waiting():
	"""What customers asked for that still needs a product, in the order the store app gives."""
	rows = []
	for answer in answers(WAITING):
		if isinstance(answer, list | tuple):
			rows += [_row(row) for row in answer if _named(row)]
	return rows


def group(most):
	"""The group of My Work with its first ``most`` rows, or None. For whoever may add products; the
	caller has looked."""
	rows = waiting()
	if not rows:
		return None
	return {
		"title": _("Customers asked for these: add the product"),
		"count": len(rows),
		"rows": rows[:most],
	}


@frappe.whitelist()
def one(key):
	"""One row of `waiting`, for the page that adds its product. None where it waits no more, or
	where this login may not add products."""
	from cetech_pim.services import simple

	if not simple._can_add():
		return None
	key = cstr(key).strip()
	return next((row for row in waiting() if row["key"] == key), None)


def of_product(product):
	"""That customers wait for this product, for its page; None where nobody said so."""
	for answer in answers(OF_PRODUCT, product):
		line = words(answer, "line")
		if line:
			state = answer.get("state")
			return {
				"line": line,
				"why": words(answer, "why"),
				"state": state if state in STATES else "",
				"go": address(answer.get("go")),
				"label": words(answer, "label"),
			}
	return None


def goods_here(products):
	"""Those of these products that customers wait for and whose goods have come."""
	if not products or not frappe.get_hooks(GOODS_HERE):
		return set()
	said = answers(GOODS_HERE, sorted(products))
	names = {
		name
		for answer in said
		if isinstance(answer, list | tuple | set)
		for name in answer
		if isinstance(name, str)
	}
	return names & set(products)


def started(product, key):
	"""Tell the store app which product it is. True when it took it.

	A ``ValidationError`` is the store app's own refusal, in staff words, and goes to the person.
	After any other failure only what the store app wrote is taken back.
	"""
	key = cstr(key).strip()
	methods = frappe.get_hooks(ADDED) if key else []
	told = bool(methods)
	for method in methods:
		said = len(frappe.local.message_log or [])
		frappe.db.savepoint("pim_added_for")
		try:
			frappe.get_attr(method)(product, key)
		except frappe.ValidationError:
			raise
		except Exception as exc:
			back_to("pim_added_for", exc)
			_log(said, "PIM: a store app could not be told of a product that customers asked for")
			told = False
	return told


@frappe.whitelist(methods=["POST"])
def same(product, key):
	"""The PIM has the product already: it is the one customers asked for.

	Gives the way to its page. Step 2 is where its stock item is, which the request needs next.
	"""
	from cetech_pim.services import simple

	doc = simple._readable(product)
	if not (simple._can_add() or doc.has_permission("write")):
		frappe.throw(
			_("Your login may not say which product customers asked for. Ask a PIM Editor to do it."),
			frappe.PermissionError,
		)
	if not cstr(key).strip():
		frappe.throw(
			_("Which request it is for is not known. Open it again from My Work."), frappe.ValidationError
		)
	return {"name": doc.name, "told": started(doc.name, key), "route": way_to(doc.name)}


def way_to(product):
	"""Where a product that customers asked for opens: its goods are not here, so at Step 2."""
	return ["product", product, "step-2"]


def answers(hook, *args, title=COULD_NOT_SAY):
	"""What each store app says. One that fails, or gives nothing, is left out."""
	found = []
	for method in frappe.get_hooks(hook):
		said = len(frappe.local.message_log or [])
		try:
			answer = frappe.get_attr(method)(*args)
		except Exception:
			_log(said, title)
			continue
		if answer:
			found.append(answer)
	return found


def _log(said, title):
	# What the failing code put up for the person is taken down: it is in the Error Log instead.
	frappe.local.message_log = (frappe.local.message_log or [])[:said]
	frappe.log_error(title=title)


def _named(row):
	return isinstance(row, dict) and words(row, "key") and words(row, "words")


def _row(row):
	shown = {key: words(row, key) for key in ("key", "words", "line", "mark")}
	return shown | {"go": address(row.get("go"))}


def words(row, key):
	return " ".join(cstr(row.get(key)).split()) if isinstance(row, dict) else ""


def address(value):
	"""An address on this site, or nothing: a link never leads elsewhere."""
	address = cstr(value).strip()
	return address if address.startswith("/") and address[1:2] not in ("/", "\\") else ""
