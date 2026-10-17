# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Deterministic JSON and SHA-256 for the publication contract.

Object keys are sorted. List order is the builder's responsibility. No
generation timestamp is included here.
"""

import hashlib
import json
from decimal import Decimal

CANONICAL_SEPARATORS = (",", ":")


def canonical_json(payload):
	"""Return UTF-8 canonical JSON with no incidental whitespace."""
	return json.dumps(
		payload,
		sort_keys=True,
		separators=CANONICAL_SEPARATORS,
		ensure_ascii=False,
		allow_nan=False,
	)


def payload_hash(payload):
	"""Lowercase SHA-256 of the canonical JSON."""
	text = payload if isinstance(payload, str) else canonical_json(payload)
	return hashlib.sha256(text.encode("utf-8")).hexdigest()


def idempotency_key(contract_version, instance_code, listing, digest):
	"""Content and target identity for a future transport retry.

	This is not the snapshot identity. Two approvals of the same bytes share
	this key. Training and production do not, because the instance differs.
	"""
	raw = "|".join((contract_version, instance_code or "", listing or "", digest or ""))
	return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def snapshot_identity(
	listing, contract_version, digest, product_approved_revision, listing_approved_revision
):
	"""One approved capture of one payload."""
	return "|".join(
		(
			listing or "",
			contract_version or "",
			digest or "",
			str(int(product_approved_revision or 0)),
			str(int(listing_approved_revision or 0)),
		)
	)


def as_integer(value):
	if value is None or value == "":
		return None
	return int(value)


def as_decimal(value):
	"""A JSON number. Decimal zero stays 0.0 rather than becoming null."""
	if value is None or value == "":
		return None
	return float(Decimal(str(value)))


def as_bool(value):
	if value is None or value == "":
		return None
	return bool(int(value))
