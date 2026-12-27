# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Who is told, under the bell, when a product moves in its review (D65).

One note for each step, however the step was taken: on the simple page, on the full form or from the
list. The people who can take the next step are told that it waits for them, and the person who sent
the product is told how it ended. Nobody is told about what they did themselves, and nobody is told
the name of a product they may not open.

`daily_summary` is one note in the morning with how many products wait, where PIM Settings asks for it.
"""

import frappe
from frappe import _
from frappe.utils import cstr, escape_html

PRODUCT = "PIM Product Model"
REVIEWER = "PIM Reviewer"
MANAGER = "PIM Manager"
# The stage, and the role that takes the step from there (services/workflows.py).
NEXT_ROLE = {"Ready for Review": REVIEWER, "Reviewed": MANAGER}
SUMMARY_SETTING = "daily_summary"
# Set while one press takes several steps: only where the product ends up is told.
HOLD_FLAG = "pim_steps_in_one_press"


def product_moved(doc):
	"""PIM Product Model, after a save: tell whoever the new stage concerns."""
	previous = doc.get_doc_before_save()
	if not previous or previous.editorial_state == doc.editorial_state:
		return
	state = doc.editorial_state
	name = frappe.bold(escape_html(doc.product_name))
	_no_longer_so(doc)
	if state in NEXT_ROLE:
		if frappe.flags.get(HOLD_FLAG) != doc.name:
			tell_next(doc)
	elif state == "Approved":
		_tell_sender(doc, _("{0} is approved").format(name))
	elif state == "Enrichment" and previous.editorial_state in NEXT_ROLE:
		reason = escape_html(cstr(doc.changes_requested_reason).strip()[:140])
		_tell_sender(
			doc,
			_("{0} was sent back to you: {1}").format(name, reason)
			if reason
			else _("{0} was sent back to you").format(name),
		)


def _no_longer_so(doc):
	"""The notes about the stage the product has left count as read for everyone they were sent to.

	A product that waits for a check is told to every reviewer, and one of them checks it: the bell of
	the others went on counting it, and said that it waits for them. Notes about a shop's words have
	an address of their own and stay.
	"""
	frappe.db.set_value(
		"Notification Log",
		{"document_type": PRODUCT, "document_name": doc.name, "link": _page_of(doc), "read": 0},
		"read",
		1,
		update_modified=False,
	)


def _page_of(doc):
	return f"/desk/pim-home/product/{doc.name}"


def tell_next(doc):
	"""Tell the people who can take the product's next step that it waits for them."""
	name = frappe.bold(escape_html(doc.product_name))
	subject = (
		_("{0} waits for you to check it")
		if doc.editorial_state == "Ready for Review"
		else _("{0} waits for you to approve it")
	).format(name)
	_notify(next_people(doc), doc, subject)


def next_people(doc):
	"""The users who can take the next step, without the one who is signed in.

	The sender is left out while PIM Settings has Submitter Cannot Review or Approve ticked. Where
	nobody holds the role, the System Managers are told, who can take the step too.
	"""
	from cetech_pim.services.review import different_person_required

	role = NEXT_ROLE.get(doc.editorial_state)
	if not role:
		return []
	away = {frappe.session.user}
	if different_person_required():
		away.add(doc.submitted_by)
	people = users_with(role) or users_with("System Manager")
	return [
		user
		for user in people
		if user not in away and frappe.has_permission(PRODUCT, "read", doc=doc, user=user)
	]


def users_with(role):
	"""Enabled users who hold a role, without Administrator."""
	users = frappe.get_all(
		"Has Role", filters={"role": role, "parenttype": "User"}, pluck="parent", distinct=True
	)
	return frappe.get_all(
		"User",
		filters={"name": ["in", [user for user in users if user != "Administrator"] or [""]], "enabled": 1},
		pluck="name",
		order_by="full_name asc",
	)


def _tell_sender(doc, subject):
	user = doc.submitted_by or doc.owner
	if user and user != frappe.session.user:
		_notify([user], doc, subject)


def _notify(users, doc, subject):
	from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification

	if not users:
		return
	enqueue_create_notification(
		users,
		{
			"type": "Alert",
			"document_type": PRODUCT,
			"document_name": doc.name,
			"subject": subject,
			"from_user": frappe.session.user,
			"link": _page_of(doc),
		},
	)


# ---------------------------------------------------------------- one note a day


def daily_summary():
	"""Scheduler, each morning: how many products wait for each person. Only where PIM Settings asks."""
	from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification

	if not frappe.db.get_single_value("PIM Settings", SUMMARY_SETTING):
		return
	signed_in = frappe.session.user
	for user in sorted({*users_with(REVIEWER), *users_with(MANAGER)}):
		try:
			frappe.set_user(user)
			count = waiting_for(user)
		finally:
			frappe.set_user(signed_in)
		if not count:
			continue
		enqueue_create_notification(
			[user],
			{
				"type": "Alert",
				"subject": _("1 product waits for you")
				if count == 1
				else _("{0} products wait for you").format(count),
				"from_user": signed_in,
				"link": "/desk/pim-home",
			},
		)


def waiting_for(user):
	"""How many products wait for a step this person can take, among those they may open."""
	from cetech_pim.services.review import different_person_required

	roles = set(frappe.get_roles(user))
	states = [state for state, role in NEXT_ROLE.items() if role in roles]
	if not states:
		return 0
	filters = {"editorial_state": ["in", states]}
	if different_person_required():
		filters["submitted_by"] = ["!=", user]
	return len(frappe.get_list(PRODUCT, filters=filters, pluck="name", limit=0))
