# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""One-shot health request for variant dimensions.

A required variant dimension used to be answered once on the product. It is
now asked of every enabled SKU. Stored completeness and readiness still hold
the old answer until a product is next saved, so this queues one catalogue
rebuild. It does not call refresh_all.
"""


def execute():
	from cetech_pim.services.health import enqueue_catalogue_health_refresh

	enqueue_catalogue_health_refresh()
