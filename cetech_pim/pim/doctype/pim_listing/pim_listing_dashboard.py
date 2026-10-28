# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Read-only history on a Listing.

Frappe v16.52.0 draws a New button on a connection unless that DocType is
named in ``internal_links`` (form_links.html). Publication Snapshot and Sync
Log both link back through ``listing``. Putting them in ``internal_links``
omits that generic New action, including for a Manager who can create a
snapshot. The listing document has no field named ``listing``, so the internal
count is empty and ``get_open_count`` still counts the external Link.

Prepare catalogue snapshot remains the gated action in the client script.
"""

HISTORY = ("PIM Publication Snapshot", "PIM Sync Log")


def get_data():
	return {
		"fieldname": "listing",
		"internal_links": {doctype: "listing" for doctype in HISTORY},
		"transactions": [{"label": "History", "items": list(HISTORY)}],
	}
