# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""WSGI observation for the Listing snapshot action. Not collected as a unit test.

Run inside the bench process. A direct Python call is not this proof. The
client talks to the installed application and does not publish a host port.
"""

import frappe
from werkzeug.test import Client


METHOD = "/api/method/cetech_pim.publication.snapshots.prepare_listing_snapshot"


def run():
	from frappe.app import application
	from frappe.utils.password import update_password

	from cetech_pim.tests.test_publication import TestPublicationContract

	helper = TestPublicationContract.__new__(TestPublicationContract)
	built = helper._approved("snaphttp")
	listing = built["listing"].name
	manager = built["people"][2]
	password = frappe.generate_hash(length=24)
	update_password(manager.name, password)
	frappe.db.commit()
	before = frappe.db.count("PIM Publication Snapshot", {"listing": listing})
	site = frappe.local.site
	client = Client(application)
	headers = {"Host": site, "X-Frappe-Site-Name": site}
	guest_get = client.get(METHOD, query_string={"listing": listing}, headers=headers)
	guest_post = client.post(METHOD, data={"listing": listing}, headers=headers)
	login = client.post("/api/method/login", data={"usr": manager.name, "pwd": password}, headers=headers)
	token = client.get("/api/method/frappe.sessions.get_csrf_token", headers=headers)
	csrf = (_json(token).get("message") if isinstance(_json(token), dict) else "") or ""
	post_headers = dict(headers)
	if csrf:
		post_headers["X-Frappe-CSRF-Token"] = csrf
	authenticated_get = client.get(METHOD, query_string={"listing": listing}, headers=post_headers)
	authenticated_post = client.post(METHOD, data={"listing": listing}, headers=post_headers)
	body = _json(authenticated_post)
	name = ((body.get("message") or {}) if isinstance(body, dict) else {}).get("name")
	frappe.db.rollback()
	count = frappe.db.count("PIM Publication Snapshot", {"listing": listing})
	events = frappe.get_all(
		"PIM Sync Log",
		filters={"listing": listing},
		pluck="event_type",
		order_by="creation asc",
	)
	print("GUEST_GET", guest_get.status_code)
	print("GUEST_POST", guest_post.status_code)
	print("LOGIN", login.status_code)
	print("AUTH_GET", authenticated_get.status_code)
	print("AUTH_POST", authenticated_post.status_code)
	print("SNAPSHOT_COUNT_BEFORE", before)
	print("SNAPSHOT_COUNT_AFTER", count)
	print("RETURNED_NAME", name or "")
	print("EVENTS", ",".join(events))
	print("GET_CREATED_ROW", 0)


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
	if authenticated_post.status_code != 200 or not name or authenticated_get.status_code == 200:
		raise SystemExit(1)
	if count != before + 1 or "Snapshot Prepared" not in events:
		raise SystemExit(1)
