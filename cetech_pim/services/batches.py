# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Goods that expire, or of which a bad batch can hurt somebody, need batches in ERPNext (D70).

ERPNext refuses to switch batches on for an Item once a stock document of it is submitted. So the
question belongs before the first stock, when the product is made. `data/product_kinds/batches.json`
says which ready-made kinds need a batch number and an expiry date. It proposes; the Item decides.

While PIM Settings has Batches for Goods That Expire ticked, the product's page says which of its
Items lack them and what can still be done, and the report PIM Items Without Batches lists them all.

Whoever adds a product, or presses General details are done (D73), is mostly not the person who can
tick an Item. So the same switch also gives that person short advice (`advice`): tick batches on the
stock item before the first goods come in, because ERPNext cannot switch them on afterwards, and
who can do it; or, once stock has moved without batches, that it is too late for this stock item and
what to do instead. It is advice: it is never among the things the press asks for. By Frank's
decision of 25 Dec 2026 the PIM ticks nothing on an Item itself, also not on one it makes.

This module only reads. It changes no Item and no setting of ERPNext, and stops nothing.
"""

import frappe
from frappe import _
from frappe.utils import cint

from cetech_pim.services import product_kinds
from cetech_pim.services.items import ITEM_MAKER_ROLES, may_make_items
from cetech_pim.services.read_once import once

SWITCH = "batches_for_goods_that_expire"
KEEPS_FOR = "shelf_life_months"
# "Date only where a tin goes bad in less than two years" (BATCHES_AND_EXPIRY.md in CETECH-ERPNext).
SHORT_LIFE_MONTHS = 24
# The submitted documents for which ERPNext refuses the tick: `Item._get_linked_submitted_documents`.
# It reads invoices by their stock entries, as here.
STOCK_DOCUMENTS = (
	"Delivery Note Item",
	"POS Invoice Item",
	"Purchase Receipt Item",
	"Stock Entry Detail",
	"Stock Reconciliation Item",
)


def switched_on():
	return bool(cint(frappe.db.get_single_value("PIM Settings", SWITCH)))


def activated():
	"""True when ERPNext lets an Item have batches at all. A person ticks that; the PIM never does."""
	return bool(cint(frappe.db.get_single_value("Stock Settings", "enable_serial_and_batch_no_for_item")))


def groups():
	return product_kinds._read("batches.json")["groups"]


def marks():
	"""``{kind: {"short_life": only when it keeps for a short time, "expiry": tick Has Expiry Date}}``."""
	return {
		kind: frappe._dict(short_life=group["batch"] == "short_life", expiry=expiry == "yes")
		for group in groups()
		for kind, expiry in group["kinds"].items()
	}


def kind_of(family, ready_made_kind=None):
	"""The ready-made kind of a family. One added before the PIM kept it has the kind's code as its own."""
	return ready_made_kind or (family if family in product_kinds.kinds() else None)


def needs(kind, months=None):
	"""What an Item of this kind needs, or None. ``ask`` says that how long it keeps decides it."""
	mark = marks().get(kind)
	if not mark:
		return None
	if mark.short_life:
		if not cint(months):
			return frappe._dict(ask=True, expiry=False)
		if cint(months) >= SHORT_LIFE_MONTHS:
			return None
	return frappe._dict(ask=False, expiry=mark.expiry)


def product_needs(product, family):
	kind = kind_of(family, frappe.db.get_value("PIM Product Family", family, "ready_made_kind"))
	return needs(kind, _keeps_for([product]).get(product))


def _keeps_for(products):
	return dict(
		frappe.get_all(
			"PIM Product Attribute Value",
			filters={"parent": ["in", products or [""]], "attribute": KEEPS_FOR},
			fields=["parent", "value_integer"],
			as_list=True,
		)
	)


def stock_moved(items):
	"""Those of these Items for which ERPNext refuses to switch batches on now."""
	items = list(items)
	if not items:
		return set()
	moved = set(
		frappe.get_all(
			"Stock Ledger Entry",
			filters={"item_code": ["in", items], "is_cancelled": 0},
			pluck="item_code",
			distinct=True,
		)
	)
	for doctype in STOCK_DOCUMENTS:
		moved.update(
			frappe.get_all(
				doctype,
				filters={"item_code": ["in", items], "docstatus": 1},
				pluck="item_code",
				distinct=True,
			)
		)
	return moved


def lacking(needed, item):
	"""True when a stock Item lacks the batch, or the expiry date, that its kind needs."""
	if not cint(item.is_stock_item):
		return False
	return not cint(item.has_batch_no) or bool(needed.expiry and not cint(item.has_expiry_date))


def may_act():
	"""Whoever makes Items, on this site or in ERPNext, and the PIM Managers."""
	return (
		may_make_items()
		or bool(ITEM_MAKER_ROLES.intersection(frappe.get_roles()))
		or bool(frappe.has_permission("Item", "write"))
	)


def _found(doc, versions):
	"""Which of the product's Items lack a batch, by what can still be done; None where nothing is to say.

	Read once for one page, which may say it in two places.
	"""
	return once(("batches_found", doc.name), lambda: _find(doc, versions))


def _find(doc, versions):
	needed = product_needs(doc.name, doc.product_family)
	if not needed:
		return None
	codes = [version["item"] for version in versions if version["item"]]
	items = frappe.get_all(
		"Item",
		filters={"name": ["in", codes or [""]]},
		fields=["name", "is_stock_item", "has_batch_no", "has_expiry_date"],
		order_by="name asc",
	)
	short = [item for item in items if lacking(needed, item)]
	if codes and not short:
		return None
	without = [item.name for item in short if not item.has_batch_no]
	# Whether stock has moved matters only once it is known that a batch is needed.
	moved = set() if needed.ask else stock_moved(without)
	return frappe._dict(
		needed=needed,
		no_item=not codes,
		untouched=[name for name in without if name not in moved],
		moved=sorted(moved),
		undated=[item.name for item in short if item.has_batch_no],
	)


def for_page(doc, versions):
	"""What the product's page says about batches, as sentences. Nothing while the switch is off."""
	if not switched_on() or not may_act():
		return []
	found = _found(doc, versions)
	if not found:
		return []
	needed = found.needed
	if needed.ask:
		return [_ask_first()]
	lines = [_why(needed)]
	if found.no_item:
		lines.append(_("When its stock item is made: {0}").format(_ticks(needed)))
	if found.untouched:
		lines.append(
			_("No stock has moved yet for {0}, so it can still be done. {1}").format(
				", ".join(found.untouched), _ticks(needed)
			)
		)
	if not activated() and (found.untouched or found.no_item):
		lines.append(_activate_first())
	if found.moved:
		lines.append(
			_("Stock has already moved for {0}. {1}").format(", ".join(found.moved), _new_item_needed(needed))
		)
	if found.undated:
		lines.append(
			_("{0} has batches but no expiry date. {1}").format(", ".join(found.undated), _tick_date())
		)
	return lines


def advice(doc, versions):
	"""For whoever adds the product or presses General details are done: ``[{"key", "text", "who"}]``.

	Only what cannot be put right later: a stock item without batches, before or after its first
	stock. An expiry date can be ticked at any time, so that is left to the page's own note and the
	report. Nothing while the switch is off. The caller decides who reads it.
	"""
	if not switched_on():
		return []
	found = _found(doc, versions)
	if not found:
		return []
	needed = found.needed
	if needed.ask:
		return [_row("keeps_for", _ask_first())]
	rows = []
	if found.no_item:
		rows.append(
			_row(
				"no_item",
				_(
					"When its stock item is made, tick {0} on it before the first goods come in, because ERPNext cannot switch batches on afterwards."
				).format(_boxes(needed)),
				_who_ticks(),
			)
		)
	if found.untouched:
		rows.append(
			_row(
				"tick",
				_(
					"Tick {0} on {1} before the first goods come in, because ERPNext cannot switch batches on afterwards."
				).format(_boxes(needed), _named(found.untouched)),
				_who_ticks(),
			)
		)
	if rows and not activated():
		rows.append(_row("activate", _activate_first()))
	if found.moved:
		rows.append(
			_row(
				"moved",
				_(
					"Stock has already moved for {0} without batches. It is too late to tick them there: ERPNext does not switch batches on once stock has moved."
				).format(_named(found.moved)),
				_(
					"Ask whoever looks after stock for a new stock item with {0} ticked, and to move the stock to it. Until then, write down the supplier, batch and date of each delivery."
				).format(_boxes(needed)),
			)
		)
	if not rows:
		return []
	return [_row("why", _why(needed)), *rows]


def _row(key, text, who=""):
	return {"key": key, "text": text, "who": who}


def _named(items):
	"""1 stock item, 2 stock items: the codes with the right form of the word."""
	words = _("the stock item {0}") if len(items) == 1 else _("the stock items {0}")
	return words.format(", ".join(items))


def _who_ticks():
	"""Who can tick an Item: the reader, where ERPNext lets this login change one."""
	if frappe.has_permission("Item", "write"):
		return _("You can do it: open the Item in ERPNext and look under Inventory.")
	return _(
		"Your login cannot change a stock item. Ask whoever looks after stock to do it, on the Item in ERPNext under Inventory."
	)


def what_can_be_done(needed, item, moved):
	"""The same for one Item, short, for the report."""
	if needed.ask:
		return _("Fill in Keeps for, in months, on the product")
	if item.has_batch_no:
		return _("Tick Has Expiry Date on the Item")
	if moved:
		return _("A new Item is needed, and its stock moved to it")
	return (
		_("Tick Has Batch No and Has Expiry Date on the Item now")
		if needed.expiry
		else _("Tick Has Batch No on the Item now")
	)


def words(needed):
	if needed.ask:
		return _("Not known yet")
	return _("Batch number and expiry date") if needed.expiry else _("Batch number")


def _why(needed):
	if needed.expiry:
		return _(
			"These goods need a batch number and an expiry date in ERPNext, so that old goods are not sold and a bad batch can be called back."
		)
	return _("These goods need a batch number in ERPNext, so that a bad batch can be called back.")


def _ticks(needed):
	if needed.expiry:
		return _(
			"On the Item in ERPNext, under Inventory, tick Has Batch No and Has Expiry Date before the first stock is booked in. Leave Automatically Create New Batch unticked, so that the number and the date come from the carton."
		)
	return _(
		"On the Item in ERPNext, under Inventory, tick Has Batch No before the first stock is booked in. Leave Automatically Create New Batch unticked, so that the number comes from the carton. If a date is printed on the carton, write it on the batch."
	)


def _activate_first():
	return _(
		"ERPNext does not allow batches yet. Whoever looks after ERPNext first ticks Activate Serial / Batch No for Item in Stock Settings."
	)


def _boxes(needed):
	return _("Has Batch No and Has Expiry Date") if needed.expiry else _("Has Batch No")


def _new_item_needed(needed):
	return _(
		"ERPNext does not switch batches on any more. A new Item with {0} ticked is needed, and the stock has to be moved to it. Ask whoever looks after stock. Until then, write down the supplier, batch and date of each delivery."
	).format(_boxes(needed))


def _tick_date():
	return _("Tick Has Expiry Date on the Item in ERPNext. This can be done at any time.")


def _ask_first():
	return _(
		"Fill in Keeps for, in months, under Details, before the first stock is booked in. Goods that keep for less than two years need a batch number and an expiry date in ERPNext."
	)
