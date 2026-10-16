# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""One-shot health request for the sellable-offer quality rule.

Frappe runs this patch once. It queues a catalogue rebuild and returns.
It does not call refresh_all, and after_migrate does not call this patch.
"""


def execute():
	from cetech_pim.services.health import enqueue_catalogue_health_refresh

	enqueue_catalogue_health_refresh()
