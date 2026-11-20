# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Where a long sheet stands while the server works on it.

One web request has a time limit, and a sheet of many hundred lines does not
fit in it. Such a sheet is handed to the server's background worker. This
module keeps what the page needs meanwhile: how many products are done, and
the report at the end. It is kept in the site's cache for a few hours, under a
number only the person who started it is given, and is shown to that person
only.

One person has one long sheet at a time. The report of a sheet that finished
while its page was closed is shown once, the next time that person opens the
import.
"""

import time

import frappe
from frappe import _

RUN_METHOD = "cetech_pim.services.product_import.run_long_sheet"
# How long one long sheet may take, and how long its report is kept afterwards. On the laptop
# 300 lines took 38 seconds; 2000 lines have room to be several times slower than that.
JOB_SECONDS = 45 * 60
KEEP_SECONDS = 6 * 60 * 60
# No word for this long means nobody is working on the sheet any more. A sheet that waits may
# wait for another person's long sheet to finish. One that is being worked on sends word after
# every product.
SILENT_SECONDS = {"waiting": JOB_SECONDS + 5 * 60, "running": 10 * 60}
WAITING, RUNNING, DONE, FAILED, NONE = "waiting", "running", "done", "failed", "none"
# hooks.py keeps keys that start with this through a clearing of the cache.
KEY = "pim_long_sheet"


def start(product_family, file_url, save, lines, change=False):
	"""Hand a sheet to the background worker and say where it stands."""
	user = frappe.session.user
	current = _read(frappe.cache.get_value(_last_key(user)))
	if current and current["state"] in (WAITING, RUNNING):
		frappe.throw(
			_(
				"A long sheet of yours is still being worked on. Wait until it has finished; this page shows how far it is."
			),
			frappe.ValidationError,
		)
	job = frappe.generate_hash(length=20)
	_write(
		{
			"job": job,
			"user": user,
			"state": WAITING,
			"saved": bool(save),
			# Whether products the PIM already has are changed too; the import of a checked
			# sheet is started with the same choice.
			"change": bool(change),
			"product_family": product_family,
			"file_url": file_url,
			"lines": lines,
			"done": 0,
			"total": 0,
			"shown": 0,
		}
	)
	frappe.cache.set_value(_last_key(user), job, expires_in_sec=KEEP_SECONDS)
	frappe.enqueue(
		RUN_METHOD,
		queue="long",
		timeout=JOB_SECONDS,
		# A test has no worker: it does the work on the spot.
		now=bool(frappe.flags.in_test),
		sheet_job=job,
		product_family=product_family,
		file_url=file_url,
		save=bool(save),
		change=bool(change),
	)
	return _public(_read(job))


def progress(job, done, total):
	state = _read(job)
	if state:
		state.update(state=RUNNING, done=done, total=total)
		_write(state)


def finish(job, result):
	state = _read(job)
	if state:
		state.update(state=DONE, result=result)
		_write(state)


def fail(job):
	state = _read(job)
	if state:
		state.update(state=FAILED, message=_stopped(state))
		_write(state)


@frappe.whitelist()
def long_sheet_state(job=None):
	"""Where the signed-in person's long sheet stands, with its report once it is finished.

	Without a number it answers for that person's last long sheet, and only while it is
	being worked on or while its report has not been shown yet.
	"""
	user = frappe.session.user
	asked = bool(job)
	state = _read(job or frappe.cache.get_value(_last_key(user)))
	if not state or state.get("user") != user:
		return {"state": NONE}
	if state["state"] in (DONE, FAILED):
		if state.get("shown") and not asked:
			return {"state": NONE}
		if not state.get("shown"):
			state["shown"] = 1
			_write(state)
	return _public(state)


def _read(job):
	state = frappe.cache.get_value(_key(job)) if job else None
	if not state:
		return None
	silent = SILENT_SECONDS.get(state["state"])
	if silent and time.time() - state.get("updated", 0) > silent:
		state.update(state=FAILED, message=_stopped(state))
		_write(state)
	return state


def _write(state):
	state["updated"] = time.time()
	frappe.cache.set_value(_key(state["job"]), state, expires_in_sec=KEEP_SECONDS)


def _public(state):
	return {key: value for key, value in state.items() if key not in ("user", "shown", "updated")}


def _stopped(state):
	if state["state"] == WAITING:
		return _(
			"The PIM did not start on this sheet. Nothing was saved. Try again; if it happens again, tell the person who looks after the PIM."
		)
	if state.get("saved"):
		return _(
			"The import stopped before the end. The products saved before that are kept, each of them whole. Check the sheet again: what is already in the PIM is found and is not added twice."
		)
	return _("The check stopped before the end. Nothing was saved. Check the sheet again.")


def _key(job):
	return f"{KEY}:{job}"


def _last_key(user):
	return f"{KEY}_last:{user}"
