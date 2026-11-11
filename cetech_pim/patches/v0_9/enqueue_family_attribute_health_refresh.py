# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""One-shot health request for the family-without-attributes quality rule.

Frappe runs this patch once. It seeds the new built-in rule, because
after_migrate runs later than patches, then queues a catalogue rebuild so
products in an empty family show the warning. It does not call refresh_all.
"""


def execute():
	import frappe

	frappe.flags.pim_skip_health_schedule = True
	try:
		from cetech_pim.install import ensure_default_quality_rules

		ensure_default_quality_rules()
	finally:
		frappe.flags.pim_skip_health_schedule = False
	from cetech_pim.services.health import enqueue_catalogue_health_refresh

	enqueue_catalogue_health_refresh()
