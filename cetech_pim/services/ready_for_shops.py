# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Making an approved product ready for the shops, as part of approving it (D65).

A store app takes only the sealed copy of an approved listing (`publication/snapshots.py`). Sealing
it was a second press after the approval, which was easily forgotten. Approving now does it, unless
PIM Settings has Keep "Make It Ready" as a Separate Step ticked. It is the same work as the press,
with the approver's own rights, and nothing is sent from here: a store app that is switched on takes
a sealed copy on its next round, as it did after the press.

An approval stands whatever happens here. What could not be made ready is said on the page, with the
reason, and the button is there to try again.
"""

import frappe
from frappe import _
from frappe.utils import cint, strip_html

from cetech_pim.services.same_moment import back_to

LISTING = "PIM Listing"
PRODUCT = "PIM Product Model"
SETTING = "keep_ready_step"
# Set while the simple page approves a product and its listings: it makes them ready itself.
PAGE_FLAG = "pim_page_makes_ready"


def separate_step():
	"""True where a person still makes an approved product ready with a press of its own."""
	return bool(cint(frappe.db.get_single_value("PIM Settings", SETTING)))


def seal(listings):
	"""Seal approved listings, given by name. Returns what could not be made ready, in words."""
	from cetech_pim.publication.snapshots import LISTINGS_AT_ONCE, prepare_listing_snapshots

	problems = []
	for start in range(0, len(listings), LISTINGS_AT_ONCE):
		result = prepare_listing_snapshots(listings[start : start + LISTINGS_AT_ONCE])
		problems += [f"{row['title']}: {row['message']}" for row in result["rows"] if not row["ok"]]
	return problems


def seal_after_approval(listings):
	"""`seal`, where a failure must leave the approval standing. Only a clash with somebody else at the same
	record does not: the database undoes the approval with it (`same_moment.py`)."""
	if not listings or separate_step():
		return []
	point = "pim_ready_after_approval"
	frappe.db.savepoint(point)
	try:
		return seal(listings)
	except Exception as exc:
		# A clash undid the approval too: it goes on to the press, which is then done afresh.
		back_to(point, exc)
		frappe.clear_messages()
		frappe.log_error(title="PIM: an approved product could not be made ready for the shops")
		return [
			_(
				"It is approved, but it could not be made ready for the shops. Press Make it ready for the shops to try again."
			)
		]


def approved(doc):
	"""PIM Product Model and PIM Listing, after a save: one approved on its form or in the list.

	The copy is sealed just after, by a background job, so that a fault there cannot touch the
	approval. A product's approval brings along its listings that are approved already.
	"""
	previous = doc.get_doc_before_save()
	if (
		not previous
		or doc.editorial_state != "Approved"
		or previous.editorial_state == "Approved"
		or frappe.flags.get(PAGE_FLAG)
		or separate_step()
	):
		return
	frappe.enqueue(
		"cetech_pim.services.ready_for_shops.seal_approved",
		enqueue_after_commit=True,
		doctype_approved=doc.doctype,
		name=doc.name,
	)


def seal_approved(doctype_approved, name):
	"""The background job of `approved`, as the person who approved."""
	filters = {"product_model": name} if doctype_approved == PRODUCT else {"name": name}
	return seal_after_approval(
		frappe.get_all(
			LISTING,
			filters={**filters, "enabled": 1, "editorial_state": "Approved", "product_approval_current": 1},
			pluck="name",
			order_by="creation asc",
		)
	)


def why_not_ready(listing):
	"""Why an approved listing cannot be sealed as it stands, for the page. Empty when it can."""
	from cetech_pim.services.review import evaluate_publication_eligibility

	return [strip_html(str(reason)) for reason in evaluate_publication_eligibility(listing).reasons]
