# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Immutable publication snapshots.

A snapshot is the approved catalogue bytes plus the approval revisions that
produced them. It is not a statement that a channel received those bytes.
"""

import frappe
from frappe import _
from frappe.utils import now

from cetech_pim.publication import CONTRACT_VERSION
from cetech_pim.publication.access import read_authorized
from cetech_pim.publication.canonical import canonical_json, idempotency_key, payload_hash, snapshot_identity
from cetech_pim.publication.contract import (
	assert_no_secrets,
	authorize_publication_sources,
	build_publication_contract,
)
from cetech_pim.publication.sync_log import append_sync_log
from cetech_pim.services.read_once import one_reading
from cetech_pim.services.review import evaluate_publication_eligibility

CREATE_ROLES = frozenset({"PIM Manager", "System Manager"})
# How many listings one step from the Listing list prepares.
LISTINGS_AT_ONCE = 100


def prepare_publication_snapshot(listing):
	"""Create or reuse the snapshot for the current approval of this payload."""
	require_snapshot_create()
	try:
		values = compute_snapshot_values(listing)
	except frappe.PermissionError:
		raise
	except frappe.ValidationError as exc:
		_log_rejection(listing, exc)
		raise
	existing = _existing(values["snapshot_key"])
	if existing:
		_make_latest(existing)
		_log_snapshot(existing, "Snapshot Reused", "Prepared")
		return existing
	doc = frappe.get_doc({"doctype": "PIM Publication Snapshot", "listing": listing})
	try:
		doc.insert()
	except frappe.PermissionError:
		raise
	except Exception as exc:
		if not _is_duplicate(exc):
			raise
		existing = _existing(values["snapshot_key"])
		if existing:
			_log_snapshot(existing, "Snapshot Reused", "Prepared")
			return existing
		raise
	_log_snapshot(doc, "Snapshot Prepared", "Prepared")
	return doc


@frappe.whitelist(methods=["POST"])
def prepare_listing_snapshot(listing):
	"""Prepare or reuse the sealed catalogue snapshot for one saved Listing.

	The caller sends the Listing name only. This does not approve a
	WooCommerce plan and it does not send anything.
	"""
	if not isinstance(listing, str) or not listing or listing.strip() != listing:
		frappe.throw(_("Listing is required."), frappe.ValidationError)
	snapshot = prepare_publication_snapshot(listing)
	return {"name": snapshot.name}


@frappe.whitelist(methods=["POST"])
def prepare_listing_snapshots(listings):
	"""Prepare or reuse the sealed catalogue snapshot for several saved Listings in one step.

	Each listing is done on its own, exactly as `prepare_listing_snapshot` does one: the same
	checks, the same log lines. One that cannot be prepared is left out with its reason and
	does not stop the others. A store plan needs the sealed copy of every listing in it, and
	both pilot teams lost time preparing them one page at a time (the hammer's plan, 25 Nov
	2026: one of three prepared). This does not approve a plan and it does not send anything.
	"""
	names = frappe.parse_json(listings) if isinstance(listings, str) else listings
	if not isinstance(names, list | tuple) or not names:
		frappe.throw(_("First tick the listings you want to prepare."), frappe.ValidationError)
	cleaned = []
	for name in names:
		if not isinstance(name, str) or not name or name.strip() != name:
			frappe.throw(_("Listing is required."), frappe.ValidationError)
		if name not in cleaned:
			cleaned.append(name)
	if len(cleaned) > LISTINGS_AT_ONCE:
		frappe.throw(
			_("Prepare at most {0} listings in one step. {1} are ticked.").format(
				LISTINGS_AT_ONCE, len(cleaned)
			),
			frappe.ValidationError,
		)
	require_snapshot_create()
	rows = []
	for name in cleaned:
		row = {"listing": name, "title": _listing_title(name), "ok": False, "reused": False, "message": ""}
		had = set(frappe.get_all("PIM Publication Snapshot", filters={"listing": name}, pluck="name"))
		try:
			snapshot = prepare_publication_snapshot(name)
		except (frappe.ValidationError, frappe.PermissionError) as exc:
			frappe.clear_messages()
			row["message"] = " ".join(frappe.utils.strip_html(str(exc)).split())
		else:
			row.update(ok=True, snapshot=snapshot.name, reused=snapshot.name in had)
		rows.append(row)
	done = [row for row in rows if row["ok"]]
	return {
		"rows": rows,
		"counts": {
			"listings": len(rows),
			"prepared": sum(1 for row in done if not row["reused"]),
			"already_prepared": sum(1 for row in done if row["reused"]),
			"left_out": len(rows) - len(done),
		},
	}


def _listing_title(name):
	"""A listing by the words its own list shows, for someone who may read it."""
	if not frappe.db.exists("PIM Listing", name) or not frappe.has_permission(
		"PIM Listing", "read", doc=name
	):
		return name
	return frappe.db.get_value("PIM Listing", name, "listing_title") or name


def seal_snapshot(doc):
	"""Overwrite client-supplied payload fields from the current eligible Listing."""
	if not doc.is_new():
		frappe.throw(_("A publication snapshot cannot be changed."), frappe.ValidationError)
	if not doc.listing:
		frappe.throw(_("Listing is required."), frappe.ValidationError)
	require_snapshot_create()
	for field, value in compute_snapshot_values(doc.listing).items():
		doc.set(field, value)


def compute_snapshot_values(listing):
	# The same records are read to check the right to them, to check the approval and to build the copy.
	with one_reading():
		return _snapshot_values(listing)


def _snapshot_values(listing):
	authorize_publication_sources(listing)
	eligibility = evaluate_publication_eligibility(listing)
	if not eligibility.eligible:
		frappe.throw("\n".join(eligibility.reasons), frappe.ValidationError)
	payload = build_publication_contract(listing)
	assert_no_secrets(payload)
	text = canonical_json(payload)
	digest = payload_hash(text)
	# The same records the copy was built from.
	row = read_authorized("PIM Listing", listing)
	product = read_authorized("PIM Product Model", row.product_model)
	instance = read_authorized("PIM Sales Surface", row.sales_surface).external_instance
	instance_code = read_authorized("PIM External Instance", instance).instance_code
	return {
		"listing": listing,
		"product_model": row.product_model,
		"sellable_offer": row.sellable_offer,
		"sales_surface": row.sales_surface,
		"external_instance": instance,
		"locale": row.locale,
		"contract_version": CONTRACT_VERSION,
		"payload_hash": digest,
		"idempotency_key": idempotency_key(CONTRACT_VERSION, instance_code, listing, digest),
		"product_editorial_revision": int(product.editorial_revision or 0),
		"product_approved_revision": int(product.approved_revision or 0),
		"listing_editorial_revision": int(row.editorial_revision or 0),
		"listing_approved_revision": int(row.approved_revision or 0),
		"canonical_payload": text,
		"snapshot_key": snapshot_identity(
			listing,
			CONTRACT_VERSION,
			digest,
			product.approved_revision,
			row.approved_revision,
		),
		"generated_by": frappe.session.user,
		"generated_on": now(),
	}


def current_payload_hash(listing):
	values = compute_snapshot_values(listing)
	return values["payload_hash"]


def latest_snapshot(listing):
	name = frappe.db.get_value(
		"PIM Publication Snapshot",
		{"listing": listing},
		"name",
		order_by="generated_on desc, name desc",
	)
	if not name:
		return None
	return frappe.get_doc("PIM Publication Snapshot", name)


def publication_changed(listing):
	"""True when the current catalogue bytes differ from the latest snapshot.

	A new approval of the same bytes does not count as a catalogue change.
	This does not mean a channel was updated.
	"""
	digest = current_payload_hash(listing)
	latest = latest_snapshot(listing)
	if not latest:
		return True
	return latest.payload_hash != digest


def snapshot_is_current(snapshot):
	"""True when this capture still matches the eligible payload and approval revisions."""
	doc = frappe.get_doc("PIM Publication Snapshot", snapshot) if isinstance(snapshot, str) else snapshot
	said = len(frappe.local.message_log)
	try:
		current = compute_snapshot_values(doc.listing)
	except frappe.PermissionError:
		raise
	except frappe.ValidationError:
		# This only asks. Why the listing cannot be prepared now is not for the person who opened a page.
		del frappe.local.message_log[said:]
		return False
	return (
		doc.contract_version == current["contract_version"]
		and doc.payload_hash == current["payload_hash"]
		and int(doc.product_approved_revision or 0) == int(current["product_approved_revision"])
		and int(doc.listing_approved_revision or 0) == int(current["listing_approved_revision"])
	)


def require_snapshot_create():
	"""Require the preparer role and native snapshot create permission.

	Administrator keeps the native exception. Read-only callers are not
	required to pass this check.
	"""
	if frappe.session.user == "Administrator":
		return
	if not CREATE_ROLES.intersection(frappe.get_roles()):
		frappe.throw(_("Only a PIM Manager can prepare a publication snapshot."), frappe.PermissionError)
	if not frappe.has_permission("PIM Publication Snapshot", "create"):
		frappe.throw(_("Only a PIM Manager can prepare a publication snapshot."), frappe.PermissionError)


def _is_duplicate(exc):
	name = exc.__class__.__name__
	return name in {
		"DuplicateEntryError",
		"UniqueValidationError",
		"IntegrityError",
	} or "Duplicate entry" in str(exc)


def _existing(snapshot_key):
	name = frappe.db.get_value("PIM Publication Snapshot", {"snapshot_key": snapshot_key}, "name")
	if not name:
		return None
	return _authorized_snapshot(name)


def _make_latest(doc):
	"""Bring an earlier capture forward when its listing is as it was then.

	What a shop shows can change and change back without a new approval (its choice of pictures, D42).
	The newest capture is the one every shop takes, so the date moves; the sync log keeps the first one.
	"""
	latest = latest_snapshot(doc.listing)
	if latest and latest.name != doc.name:
		doc.generated_on = now()
		frappe.db.set_value(
			"PIM Publication Snapshot", doc.name, "generated_on", doc.generated_on, update_modified=False
		)


def _authorized_snapshot(name):
	"""Authorize this snapshot before its payload is read or a reuse is logged."""
	from cetech_pim.publication.access import snapshot_metadata_readable, snapshot_permission_row

	row = snapshot_permission_row(name)
	if not row or not snapshot_metadata_readable(row):
		frappe.throw(
			_("Your login may not open this publication snapshot. Ask a PIM Manager if it should."),
			frappe.PermissionError,
		)
	return frappe.get_doc("PIM Publication Snapshot", row.name)


def _log_snapshot(doc, event_type, status):
	append_sync_log(
		event_type=event_type,
		status=status,
		listing=doc.listing,
		external_instance=doc.external_instance,
		sales_surface=doc.sales_surface,
		publication_snapshot=doc.name,
		payload_hash=doc.payload_hash,
		idempotency_key=doc.idempotency_key,
	)


def _log_rejection(listing, exc):
	surface = frappe.db.get_value("PIM Listing", listing, "sales_surface") if listing else None
	instance = frappe.db.get_value("PIM Sales Surface", surface, "external_instance") if surface else None
	append_sync_log(
		event_type="Validation Failed",
		status="Failed",
		listing=listing,
		external_instance=instance,
		sales_surface=surface,
		retryable=0,
		error_code="not_eligible",
		error_message=exc,
	)
