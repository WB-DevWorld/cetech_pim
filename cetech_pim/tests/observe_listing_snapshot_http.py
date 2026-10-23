# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""WSGI observation for the Listing snapshot action. Not collected as a unit test.

Run inside the bench process. A direct Python call is not this proof. The
client talks to the installed application and does not publish a host port.
`assertion_control` is a separate fail-closed check of the validator. It does
not send an HTTP request and is not installed-request evidence.
"""

import frappe
from werkzeug.test import Client


METHOD = "/api/method/cetech_pim.publication.snapshots.prepare_listing_snapshot"


def run():
	observed = _observe()
	_require(observed)
	if not _saved_snapshot(observed["returned_name"], observed["listing"]):
		raise SystemExit(1)
	_print_observation(observed)


def assertion_control():
	"""Reject a bad observation. This is not an installed WSGI result."""
	try:
		_require(_good_shape())
	except SystemExit:
		print("ASSERTION_CONTROL good_shape_rejected=1")
		raise SystemExit(1)
	bad = _good_shape()
	bad["snapshots_after_get"] = bad["snapshots_before"] + 1
	try:
		_require(bad)
	except SystemExit as exc:
		if int(exc.code or 0) == 0:
			print("ASSERTION_CONTROL bad_side_effect_accepted=1")
			raise SystemExit(1)
		print("ASSERTION_CONTROL bad_side_effect_rejected=1")
		print("ASSERTION_CONTROL exit=1")
		return
	print("ASSERTION_CONTROL bad_side_effect_accepted=1")
	raise SystemExit(1)


def _observe():
	from frappe.app import application
	from frappe.utils.password import update_password

	from cetech_pim.tests.test_publication import TestPublicationContract

	helper = TestPublicationContract.__new__(TestPublicationContract)
	built = helper._approved("r1http")
	listing = built["listing"].name
	manager = built["people"][2]
	password = frappe.generate_hash(length=24)
	update_password(manager.name, password)
	frappe.db.commit()
	snapshots_before, logs_before = _scoped(listing)
	site = frappe.local.site
	client = Client(application)
	headers = {"Host": site, "X-Frappe-Site-Name": site}
	guest_get = client.get(METHOD, query_string={"listing": listing}, headers=headers)
	guest_post = client.post(METHOD, data={"listing": listing}, headers=headers)
	snapshots_after_guest, logs_after_guest = _scoped(listing)
	login = client.post("/api/method/login", data={"usr": manager.name, "pwd": password}, headers=headers)
	token = client.get("/api/method/frappe.sessions.get_csrf_token", headers=headers)
	token_body = _json(token)
	csrf = (token_body.get("message") if isinstance(token_body, dict) else "") or ""
	post_headers = dict(headers)
	if csrf:
		post_headers["X-Frappe-CSRF-Token"] = csrf
	authenticated_get = client.get(METHOD, query_string={"listing": listing}, headers=post_headers)
	snapshots_after_get, logs_after_get = _scoped(listing)
	authenticated_post = client.post(METHOD, data={"listing": listing}, headers=post_headers)
	body = _json(authenticated_post)
	message = body.get("message") if isinstance(body, dict) else None
	message_keys = sorted(message) if isinstance(message, dict) else []
	returned_name = message.get("name") if isinstance(message, dict) else ""
	snapshots_after_post, logs_after_post = _scoped(listing)
	return {
		"listing": listing,
		"guest_get": int(guest_get.status_code),
		"guest_post": int(guest_post.status_code),
		"login": int(login.status_code),
		"auth_get": int(authenticated_get.status_code),
		"auth_post": int(authenticated_post.status_code),
		"snapshots_before": snapshots_before,
		"snapshots_after_guest": snapshots_after_guest,
		"snapshots_after_get": snapshots_after_get,
		"snapshots_after_post": snapshots_after_post,
		"logs_before": logs_before,
		"logs_after_guest": logs_after_guest,
		"logs_after_get": logs_after_get,
		"logs_after_post": logs_after_post,
		"returned_name": returned_name or "",
		"message_keys": message_keys,
	}


def _require(observed):
	if int(observed["guest_get"]) != 403 or int(observed["guest_post"]) != 403:
		raise SystemExit(1)
	if int(observed["login"]) != 200 or int(observed["auth_get"]) != 403 or int(observed["auth_post"]) != 200:
		raise SystemExit(1)
	if list(observed["message_keys"]) != ["name"] or not observed["returned_name"]:
		raise SystemExit(1)
	before = int(observed["snapshots_before"])
	if int(observed["snapshots_after_guest"]) != before or int(observed["snapshots_after_get"]) != before:
		raise SystemExit(1)
	if int(observed["snapshots_after_post"]) != before + 1:
		raise SystemExit(1)
	if list(observed["logs_before"]) != [] or list(observed["logs_after_guest"]) != []:
		raise SystemExit(1)
	if list(observed["logs_after_get"]) != [] or list(observed["logs_after_post"]) != ["Snapshot Prepared"]:
		raise SystemExit(1)


def _print_observation(observed):
	print("GUEST_GET", observed["guest_get"])
	print("GUEST_POST", observed["guest_post"])
	print("LOGIN", observed["login"])
	print("AUTH_GET", observed["auth_get"])
	print("AUTH_POST", observed["auth_post"])
	print("SNAPSHOT_COUNT_BEFORE", observed["snapshots_before"])
	print("SNAPSHOT_COUNT_AFTER_GUEST", observed["snapshots_after_guest"])
	print("SNAPSHOT_COUNT_AFTER_GET", observed["snapshots_after_get"])
	print("SNAPSHOT_COUNT_AFTER_POST", observed["snapshots_after_post"])
	print("LOGS_BEFORE", ",".join(observed["logs_before"]))
	print("LOGS_AFTER_GUEST", ",".join(observed["logs_after_guest"]))
	print("LOGS_AFTER_GET", ",".join(observed["logs_after_get"]))
	print("LOGS_AFTER_POST", ",".join(observed["logs_after_post"]))
	print("RETURNED_NAME", observed["returned_name"])
	print("MESSAGE_KEYS", ",".join(observed["message_keys"]))
	print("GET_CREATED_ROW", int(observed["snapshots_after_get"] != observed["snapshots_before"]))
	print("EVENTS", ",".join(observed["logs_after_post"]))


def _good_shape():
	return {
		"guest_get": 403,
		"guest_post": 403,
		"login": 200,
		"auth_get": 403,
		"auth_post": 200,
		"snapshots_before": 0,
		"snapshots_after_guest": 0,
		"snapshots_after_get": 0,
		"snapshots_after_post": 1,
		"logs_before": [],
		"logs_after_guest": [],
		"logs_after_get": [],
		"logs_after_post": ["Snapshot Prepared"],
		"returned_name": "PIM-SNAP-00001",
		"message_keys": ["name"],
	}


def _scoped(listing):
	frappe.db.rollback()
	snapshots = int(frappe.db.count("PIM Publication Snapshot", {"listing": listing}) or 0)
	events = frappe.db.get_all(
		"PIM Sync Log",
		filters={"listing": listing},
		pluck="event_type",
		order_by="creation asc, name asc",
	)
	return snapshots, list(events)


def _saved_snapshot(name, listing):
	row = frappe.db.get_value("PIM Publication Snapshot", name, ["name", "listing"], as_dict=True)
	return bool(row and row.name == name and row.listing == listing)


def _json(response):
	if hasattr(response, "get_json"):
		try:
			return response.get_json(silent=True) or {}
		except TypeError:
			try:
				return response.get_json() or {}
			except Exception:
				return {}
	return {}
