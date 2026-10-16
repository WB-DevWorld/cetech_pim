# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""One-shot health request for media completeness.

Frappe runs this patch once. It seeds media roles and the V1 primary-image
requirement, then queues a catalogue rebuild. It does not call refresh_all.
"""


def execute():
	import frappe

	frappe.flags.pim_skip_health_schedule = True
	try:
		from cetech_pim.services.locales import ensure_pim_settings
		from cetech_pim.services.media import ensure_media_roles, ensure_primary_image_requirement

		ensure_media_roles()
		ensure_pim_settings()
		ensure_primary_image_requirement()
	finally:
		frappe.flags.pim_skip_health_schedule = False
	from cetech_pim.services.health import enqueue_catalogue_health_refresh

	enqueue_catalogue_health_refresh()
