# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Record an external id after a future worker has succeeded.

This writes the existing instance-scoped mapping. It does not call the remote system.
"""

import frappe
from frappe import _

from cetech_pim.publication.snapshots import require_snapshot_create
from cetech_pim.publication.sync_log import append_sync_log
from cetech_pim.services.external import internal_mapping_key, remote_mapping_key


def record_external_identity(
	external_instance,
	internal_doctype,
	internal_name,
	external_id,
	external_entity_type="listing",
	locale=None,
):
	"""Insert a mapping, or return the same one when it is repeated.

	A different external id for the same internal record is a conflict.
	A different internal record for the same remote id is a conflict.
	The same external id text on another instance is a different object.
	"""
	require_snapshot_create()
	external_id = (external_id or "").strip()
	if not external_id:
		frappe.throw(_("External ID is required."), frappe.ValidationError)
	probe = frappe.new_doc("PIM External Entity Mapping")
	probe.external_instance = external_instance
	probe.internal_doctype = internal_doctype
	probe.internal_name = internal_name
	probe.external_entity_type = external_entity_type
	probe.locale = locale or None
	probe.external_id = external_id
	probe.internal_mapping_key = internal_mapping_key(probe)
	probe.remote_mapping_key = remote_mapping_key(probe)
	existing_name = frappe.db.get_value(
		"PIM External Entity Mapping",
		{"internal_mapping_key": probe.internal_mapping_key},
		"name",
	)
	if existing_name:
		existing = frappe.get_doc("PIM External Entity Mapping", existing_name)
		if existing.external_id == external_id:
			return existing
		frappe.throw(
			_("This record already maps to external id {0} on that instance.").format(existing.external_id),
			frappe.ValidationError,
		)
	remote_name = frappe.db.get_value(
		"PIM External Entity Mapping",
		{"remote_mapping_key": probe.remote_mapping_key},
		"name",
	)
	if remote_name:
		frappe.throw(
			_("External ID {0} is already mapped on that instance.").format(external_id),
			frappe.ValidationError,
		)
	probe.insert(ignore_permissions=True)
	append_sync_log(
		event_type="Identity Recorded",
		status="Succeeded",
		listing=internal_name if internal_doctype == "PIM Listing" else None,
		external_instance=external_instance,
		external_entity_type=external_entity_type,
		external_id=external_id,
	)
	return probe
