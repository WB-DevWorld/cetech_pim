# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Two people, or a person and a background job, at the same record at the same moment.

MariaDB refuses the second one ("Record has changed since last read", or a deadlock), and Frappe raises
``QueryDeadlockError``. By then the database has undone the WHOLE transaction, every savepoint in it included.

Found on staging on 31 December 2026 while many products were approved: the step after the approval went back
to its savepoint, which was not there any more. That second error hid the first, and nobody could see that
trying once more was all it needed.

- ``back_to(point, exc)`` in place of ``frappe.db.rollback(save_point=point)`` where any error is caught.
- ``done_afresh`` on a press that saves many records: it is done again by itself, and only a press that meets
  the same three times says so.
"""

from copy import deepcopy
from functools import wraps

import frappe
from frappe import _

TRIES = 3


def back_to(point, exc):
	"""Undo what was done since the savepoint. After a clash nothing is left to undo, and nothing before the
	savepoint stands either: so the clash itself goes on to the caller, whatever the caller does with others."""
	if isinstance(exc, frappe.QueryDeadlockError):
		raise exc
	frappe.db.rollback(save_point=point)


def done_afresh(press):
	"""Do a press of the page again when it met somebody else at the same record.

	Only where the press is the whole request. A script that calls it in the middle of its own work has lost
	that work too, and has to hear of it."""

	@wraps(press)
	def again(*args, **kwargs):
		if not _is_the_whole_request(press):
			return press(*args, **kwargs)
		for _try in range(TRIES):
			try:
				# Each try gets what the page sent, not what a try before made of it.
				return press(*deepcopy(args), **deepcopy(kwargs))
			except frappe.QueryDeadlockError:
				frappe.db.rollback()
				frappe.clear_messages()
		frappe.throw(
			_(
				"Somebody else, or a job in the background, saved the same product at the same moment, so nothing was changed. Press it once more."
			),
			frappe.ValidationError,
			title=_("Press it once more"),
		)

	return again


def _is_the_whole_request(press):
	command = frappe.form_dict.get("cmd") if getattr(frappe.local, "request", None) else None
	return command == f"{press.__module__}.{press.__qualname__}"
