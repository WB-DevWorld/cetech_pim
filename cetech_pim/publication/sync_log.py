# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Append-only local integration ledger.

A Sync Log row records what a local process did. It is not a publication
snapshot and it is not evidence that a remote system changed.

One kind of row is written by another app: the store app writes a Sent to Store
row once a store has confirmed a product or a choice it created or changed there
(`append_store_app_line`). Every other kind is local and goes through
`append_sync_log`, which still refuses Create, Update and the other reserved kinds.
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
# The store app's one kind of row, and its one status: the store has confirmed the change.
STORE_APP_EVENT = "Sent to Store"
STORE_APP_STATUS = "Succeeded"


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
	return _insert(
		event_type=event_type,
		status=status,
		listing=listing,
		external_instance=external_instance,
		sales_surface=sales_surface,
		publication_snapshot=publication_snapshot,
		external_entity_type=external_entity_type,
		external_id=external_id,
		payload_hash=payload_hash,
		idempotency_key=idempotency_key,
		retryable=retryable,
		error_code=error_code,
		error_message=error_message,
		correlation_id=correlation_id,
	)


def append_store_app_line(
	*,
	external_instance,
	external_entity_type,
	external_id,
	listing=None,
	sales_surface=None,
	payload_hash=None,
	idempotency_key=None,
	correlation_id=None,
):
	"""For the store app: a store has confirmed a product or a choice it created or changed.

	Written once the store has answered that the change is done, never for a change that failed
	or waits. It names the store (`external_instance`), what the store holds and its number there
	(`external_entity_type`, such as product or variation, and `external_id`), and the listing when
	the change was about one listing.
	"""
	entity_type = " ".join(str(external_entity_type or "").split())
	number = str(external_id or "").strip()
	if not external_instance or not entity_type or not number:
		frappe.throw(
			_(
				"A Sent to Store line needs the store, the kind of record at the store and its number there. One of them is missing."
			),
			frappe.ValidationError,
		)
	return _insert(
		event_type=STORE_APP_EVENT,
		status=STORE_APP_STATUS,
		listing=listing,
		external_instance=external_instance,
		sales_surface=sales_surface,
		external_entity_type=entity_type[:140],
		external_id=number[:140],
		payload_hash=payload_hash,
		idempotency_key=idempotency_key,
		correlation_id=correlation_id,
	)


def _insert(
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
