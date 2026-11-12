# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Local preflight and dry run.

Dry run prepares a snapshot on this site. It does not resolve a host, open a
socket, upload media, or write an external id.
"""

from dataclasses import dataclass

import frappe
from frappe import _

from cetech_pim.publication import CONTRACT_VERSION
from cetech_pim.publication.canonical import canonical_json, payload_hash, snapshot_identity
from cetech_pim.publication.contract import build_publication_contract
from cetech_pim.publication.snapshots import prepare_publication_snapshot, require_snapshot_create
from cetech_pim.publication.sync_log import append_sync_log
from cetech_pim.services.review import evaluate_publication_eligibility


@dataclass(frozen=True)
class PublicationPreflightResult:
	eligible: bool
	reasons: tuple
	warnings: tuple
	payload_hash: str | None
	existing_external_mapping: bool
	remote_identity_state: str
	private_media_count: int
	identical_snapshot_exists: bool
	external_system: str | None
	external_instance: str | None
	environment: str | None
	sales_surface: str | None
	locale: str | None


@dataclass(frozen=True)
class DryRunResult:
	listing: str
	target: str | None
	environment: str | None
	contract_version: str
	payload_hash: str
	idempotency_key: str
	snapshot: str
	remote_identity_state: str
	private_media_count: int
	warnings: tuple


def preflight_publication(listing):
	"""Report eligibility and target facts. This writes nothing."""
	eligibility = evaluate_publication_eligibility(listing)
	context = _target_context(listing)
	mapping = _listing_mapping(listing, context["external_instance"], context["locale"])
	warnings = []
	digest = None
	identical = False
	private_count = 0
	if eligibility.eligible:
		payload = build_publication_contract(listing)
		digest = payload_hash(canonical_json(payload))
		private_count = sum(1 for row in payload["media"] if row.get("export_required"))
		if private_count:
			warnings.append(
				(
					_("1 private media file will need an export before a channel can show it.")
					if private_count == 1
					else _("{0} private media files will need an export before a channel can show them.")
				).format(private_count)
			)
		product_approved, listing_approved = _approved_revisions(listing)
		identical = bool(
			frappe.db.exists(
				"PIM Publication Snapshot",
				{
					"snapshot_key": snapshot_identity(
						listing,
						CONTRACT_VERSION,
						digest,
						product_approved,
						listing_approved,
					)
				},
			)
		)
	return PublicationPreflightResult(
		eligible=eligibility.eligible,
		reasons=tuple(eligibility.reasons),
		warnings=tuple(warnings),
		payload_hash=digest,
		existing_external_mapping=bool(mapping),
		remote_identity_state="Mapped" if mapping else "Unmapped",
		private_media_count=private_count,
		identical_snapshot_exists=identical,
		external_system=context["external_system"],
		external_instance=context["external_instance"],
		environment=context["environment"],
		sales_surface=context["sales_surface"],
		locale=context["locale"],
	)


def dry_run_publication(listing):
	"""Prepare the local snapshot and ledger rows for one eligible Listing."""
	require_snapshot_create()
	preview = preflight_publication(listing)
	if not preview.eligible:
		append_sync_log(
			event_type="Validation Failed",
			status="Failed",
			listing=listing,
			external_instance=preview.external_instance,
			sales_surface=preview.sales_surface,
			retryable=0,
			error_code="not_eligible",
			error_message=" ".join(preview.reasons),
		)
		frappe.throw("\n".join(preview.reasons), frappe.ValidationError)
	append_sync_log(
		event_type="Preflight",
		status="Succeeded",
		listing=listing,
		external_instance=preview.external_instance,
		sales_surface=preview.sales_surface,
		payload_hash=preview.payload_hash,
	)
	snapshot = prepare_publication_snapshot(listing)
	append_sync_log(
		event_type="Dry Run",
		status="Prepared",
		listing=listing,
		external_instance=snapshot.external_instance,
		sales_surface=snapshot.sales_surface,
		publication_snapshot=snapshot.name,
		payload_hash=snapshot.payload_hash,
		idempotency_key=snapshot.idempotency_key,
	)
	return DryRunResult(
		listing=listing,
		target=preview.external_instance,
		environment=preview.environment,
		contract_version=snapshot.contract_version,
		payload_hash=snapshot.payload_hash,
		idempotency_key=snapshot.idempotency_key,
		snapshot=snapshot.name,
		remote_identity_state=preview.remote_identity_state,
		private_media_count=preview.private_media_count,
		warnings=preview.warnings,
	)


def _target_context(listing):
	row = frappe.db.get_value("PIM Listing", listing, ["sales_surface", "locale"], as_dict=True)
	if not row:
		frappe.throw(_("Listing is required."), frappe.ValidationError)
	instance = frappe.db.get_value("PIM Sales Surface", row.sales_surface, "external_instance")
	system = frappe.db.get_value("PIM External Instance", instance, "external_system") if instance else None
	environment = frappe.db.get_value("PIM External Instance", instance, "environment") if instance else None
	return {
		"sales_surface": row.sales_surface,
		"locale": row.locale,
		"external_instance": instance,
		"external_system": system,
		"environment": environment,
	}


def _listing_mapping(listing, instance, locale):
	if not instance:
		return None
	return frappe.db.get_value(
		"PIM External Entity Mapping",
		{
			"external_instance": instance,
			"internal_doctype": "PIM Listing",
			"internal_name": listing,
			"external_entity_type": "listing",
			"locale": locale,
		},
		"name",
	)


def _approved_revisions(listing):
	product_name, listing_approved = frappe.db.get_value(
		"PIM Listing",
		listing,
		["product_model", "approved_revision"],
	)
	product_approved = frappe.db.get_value("PIM Product Model", product_name, "approved_revision")
	return product_approved, listing_approved
