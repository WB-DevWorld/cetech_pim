# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Runs that wait for the provider and carry on by themselves.

When the provider is busy, cannot be reached, or says the account is out of credit, nothing is
wrong with the work, so it is not failed: the run waits and is tried again, first after 10 minutes
and then less often, at most 4 hours apart. After two days it ends with the provider's reason and
a person starts it again. What was done before the wait is kept, and each try checks the switch and
the spending limits again. A run that reaches a spending limit does not wait: it stops, as the
settings page says. (Learned from Matlao, whose worker does the same for its articles.)

A run whose worker was stopped half way, by a new version or a restart, is picked up here too.
"""

import re

import frappe
from frappe import _
from frappe.utils import add_to_date, cint, get_datetime, now_datetime

from cetech_pim.services import voice_notes
from cetech_pim.services.ai import key_check, voice
from cetech_pim.services.ai.settings import load_settings, may_start_runs, release_hold

WAITING = "Waiting for the provider"
FIRST_WAIT = 10  # minutes
LONGEST_WAIT = 240
KEEP_TRYING = 48  # hours from the start of the run
LOST_AFTER = 5  # hours without a word from the worker; a job may take four


class ProviderNotReady(Exception):
	def __init__(self, reason):
		super().__init__(reason)
		self.reason = reason


def may_wait(doc):
	return doc.prompt_name != key_check.KEY_CHECK and not _too_old(doc)


def _too_old(doc):
	return get_datetime(doc.started_on) < add_to_date(now_datetime(), hours=-KEEP_TRYING)


def wait(doc, reason):
	"""Set the run to wait. The caller saves it."""
	minutes = min(FIRST_WAIT * 2 ** min(cint(doc.tries), 10), LONGEST_WAIT)
	doc.tries = cint(doc.tries) + 1
	doc.status = WAITING
	doc.carry_on_after = add_to_date(now_datetime(), minutes=minutes)
	# The provider's reason may end in "Start again later", which nobody has to do here.
	reason = re.sub(r"(?i);? (then )?start again[^.;]*(?=[.;]|$)", "", " " + reason).strip()
	reason = re.sub(r"\.(\s*\.)+", ".", reason)
	doc.message = _(
		"Nothing has to be started again: the PIM tries again by itself, for up to two days. {0}"
	).format(reason)
	for row in doc.products:
		if row.status == "Waiting":
			_tell(row, for_staff())


def for_staff():
	"""What the person waiting for photos or words reads; the reason is on the run."""
	return _(
		"The AI cannot answer just now. You need not do anything: the PIM tries again by itself, for up to two days."
	)


def _tell(row, message):
	"""The page that waits for the answer says why it takes longer."""
	if voice.is_voice_note(row):
		voice_notes.waits(row.check_in, message)
	elif row.check_in:
		from cetech_pim.services.check_in import reading_waits

		reading_waits(row.check_in, message)
	elif row.local_text:
		from cetech_pim.services.local_text import suggestion_waits

		suggestion_waits(row.local_text, message)


def carry_on():
	"""Every few minutes: hand the runs whose wait is over back to the worker."""
	from cetech_pim.services.ai import proposals

	now = now_datetime()
	due = frappe.get_all(
		proposals.RUN, filters={"status": WAITING, "carry_on_after": ["<=", now]}, order_by="creation asc"
	)
	lost = frappe.get_all(
		proposals.RUN,
		filters={
			"status": ["in", ["Waiting", "Running"]],
			"modified": ["<", add_to_date(now, hours=-LOST_AFTER)],
		},
		order_by="creation asc",
	)
	if not due and not lost:
		return
	settings = load_settings()
	for row in [*due, *lost]:
		_carry_on(frappe.get_doc(proposals.RUN, row.name), settings)


def _carry_on(doc, settings):
	from cetech_pim.services.ai import proposals

	if not _starter_may_run(doc.started_by):
		return _end(
			doc, _("The person who started this may no longer start write-ups, so it was not carried on.")
		)
	if _too_old(doc) and doc.status != WAITING:
		return _end(doc, _("The work was interrupted and is too old to carry on. Start it again."))
	if not settings.enabled:
		if _too_old(doc):
			_end(doc, proposals.switched_off_message())
		return
	release_hold(doc.name)
	doc.reserved = 0
	doc.status = "Waiting"
	# The settings may have changed meanwhile; the log says who answers now.
	doc.provider = settings.provider
	doc.model = proposals.model_for(doc.prompt_name, settings)
	proposals._save(doc)
	before = frappe.session.user
	try:
		# The work is done under the name and the rights of the person who started it.
		frappe.set_user(doc.started_by)
		proposals.hand_to_worker(doc.name)
	finally:
		frappe.set_user(before)


def _starter_may_run(user):
	return bool(user and frappe.db.get_value("User", user, "enabled") and may_start_runs(user))


def _end(doc, reason):
	from cetech_pim.services.ai import proposals

	release_hold(doc.name)
	doc.reserved = 0
	for row in doc.products:
		if row.status == "Waiting":
			row.status = "Not started"
			row.message = reason
			proposals._tell_what_waits(row)
	doc.status = "Failed"
	doc.finished_on = now_datetime()
	doc.message = proposals._summary(doc, reason)
	proposals._save(doc)
