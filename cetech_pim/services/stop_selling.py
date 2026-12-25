# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Stop selling this, and Sell it again: one press on the simple product page (D64).

The stop is the product's own **Not Sold Online** (``services/where_sold.py``), with why, who and when
beside it. There is no second mark. It is no part of what was approved, so it changes no revision and no
approval, at any stage of the review.

Taking goods off sale must not wait for something else on the product. The product is therefore saved
without its other checks: an old detail the family no longer has cannot hold a stop up. Everything that
follows a save still happens: the version in its history, its listings, and the store apps' own hooks.
"""

import frappe
from frappe import _
from frappe.utils import cint, cstr, escape_html, format_datetime, get_fullname

from cetech_pim.services.in_shops import in_shops
from cetech_pim.services.where_sold import PRODUCT, RETIRED, mark_not_sold_online

# Who may press it: the people who check and approve. An Editor asks one of them.
ROLES = frozenset({"PIM Manager", "PIM Reviewer", "System Manager"})
REASON_LENGTH = 500
# What a store app says of a shop that has nothing of the product.
NOT_THERE = frozenset({"not_listed", "not_sent"})


def may_stop(doc):
	if not doc.has_permission("write"):
		return False
	return frappe.session.user == "Administrator" or bool(ROLES & set(frappe.get_roles()))


def for_page(doc, shops):
	"""What the page needs for the button, its undo and the words over them. ``shops``: ``in_shops``."""
	stopped = bool(cint(doc.not_sold_online))
	may = may_stop(doc)
	sold = bool(doc.approved_on) or any(row["key"] not in NOT_THERE for row in shops)
	return {
		"stopped": stopped,
		"reason": cstr(doc.not_sold_online_reason),
		"by": get_fullname(doc.not_sold_online_by) if doc.not_sold_online_by else "",
		"on": format_datetime(doc.not_sold_online_on, "d MMM, HH:mm") if doc.not_sold_online_on else "",
		"retired": doc.lifecycle_status if doc.lifecycle_status in RETIRED else "",
		# A draft that was never approved and that no shop has needs no stop.
		"can_stop": may and not stopped and doc.lifecycle_status not in RETIRED and sold,
		"can_sell_again": may and stopped,
	}


@frappe.whitelist(methods=["POST"])
def stop_selling(name, reason):
	"""Take the product off sale in every online shop. Its approval stays as it is."""
	return _switch(name, 1, reason)


@frappe.whitelist(methods=["POST"])
def sell_again(name, reason):
	"""Take the stop away. The product is sold where it was, with the approval it has."""
	return _switch(name, 0, reason)


@frappe.whitelist()
def shops_now(name):
	"""Where the product stands at each shop now: the page asks again after a press."""
	doc = frappe.get_doc(PRODUCT, name)
	doc.check_permission("read")
	return in_shops(doc.name)


def _switch(name, stopped, reason):
	from cetech_pim.services import simple

	if not isinstance(name, str) or not frappe.db.exists(PRODUCT, name):
		frappe.throw(
			_("This product does not exist any more. Go back to your products."), frappe.DoesNotExistError
		)
	doc = frappe.get_doc(PRODUCT, name, for_update=True)
	if not may_stop(doc):
		frappe.throw(
			_(
				"Your login may not stop or start the selling of a product. Ask a PIM Reviewer or a PIM Manager."
			),
			frappe.PermissionError,
		)
	reason = cstr(reason).replace("\r\n", "\n").strip()[:REASON_LENGTH]
	if not reason:
		frappe.throw(_("Write why, so that the next person knows."), frappe.ValidationError)
	if cint(doc.not_sold_online) != stopped:
		doc.not_sold_online = stopped
		doc.not_sold_online_reason = reason if stopped else None
		mark_not_sold_online(doc)
		doc.flags.ignore_validate = True
		doc.flags.ignore_mandatory = True
		doc.flags.ignore_links = True
		doc.save()
		words = _("Stopped selling this: {0}") if stopped else _("Sold again: {0}")
		doc.add_comment("Comment", words.format(escape_html(reason)))
	return simple.product(name)
