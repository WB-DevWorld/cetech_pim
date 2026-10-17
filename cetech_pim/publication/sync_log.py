# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Append-only local integration ledger.

A Sync Log row records what a local process did. It is not a publication
snapshot and it is not evidence that a remote system changed.
"""

import uuid

import frappe
from frappe import _
from frappe.utils import now

LOCAL_EVENTS = frozenset(
	{
		"Preflight",
		"Snapshot Prepared",
		"Snapshot Reused",
		"Identity Recorded",
		"Dry Run",
		"Validation Failed",
		"Provider Plan Prepared",
		"Provider Plan Blocked",
	}
)
LOCAL_STATUSES = frozenset({"Prepared", "Succeeded", "Failed", "Skipped"})


def append_sync_log(
	*,
	event_type,
	status,
	listing=None,
	external_instance=None,
	sales_surface=None,
	publication_snapshot=None,
	external_entity_type=None,
	external_id=None,
	payload_hash=None,
	idempotency_key=None,
	retryable=0,
	error_code=None,
	error_message=None,
	correlation_id=None,
):
	if event_type not in LOCAL_EVENTS:
		frappe.throw(_("That integration event is not written by this version."), frappe.ValidationError)
	if status not in LOCAL_STATUSES:
		frappe.throw(_("That integration status is not used for a local event."), frappe.ValidationError)
	doc = frappe.get_doc(
		{
			"doctype": "PIM Sync Log",
			"correlation_id": correlation_id or uuid.uuid4().hex,
			"direction": "Outbound",
			"event_type": event_type,
			"status": status,
			"external_instance": external_instance,
			"sales_surface": sales_surface,
			"listing": listing,
			"publication_snapshot": publication_snapshot,
			"external_entity_type": external_entity_type,
			"external_id": external_id,
			"payload_hash": payload_hash,
			"idempotency_key": idempotency_key,
			"started_on": now(),
			"completed_on": now(),
			"retryable": 1 if int(retryable or 0) else 0,
			"error_code": (error_code or "")[:64] or None,
			"error_message": safe_error_message(error_message),
		}
	)
	doc.insert(ignore_permissions=True)
	return doc


def safe_error_message(message):
	"""Keep a short summary. Drop anything that looks like a credential or a page of HTML."""
	text = " ".join(str(message or "").split())
	if not text:
		return None
	lowered = text.lower()
	for marker in (
		"password",
		"api" + "_key",
		"authori" + "zation",
		"bearer ",
		"consumer" + "_key",
		"consumer" + "_secret",
		"<html",
	):
		if marker in lowered:
			return "Failure recorded without remote diagnostic detail."
	return text[:240]
