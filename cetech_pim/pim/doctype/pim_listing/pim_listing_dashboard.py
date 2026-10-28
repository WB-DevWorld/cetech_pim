# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""History linked from a Listing.

Publication Snapshot and Sync Log store the Listing in the Link field
``listing``. Frappe v16.52.0 counts that external link from ``fieldname``.
The Connections template omits New only for a DocType named in
``internal_links``. That map means a field on the parent. The Listing has no
field named ``listing``, so this dashboard does not use it.

The listing form script removes the generic New button after the dashboard
refreshes. The history lists clear Add. Server create permission is unchanged.
Prepare catalogue snapshot remains the gated action.
"""

HISTORY = ("PIM Publication Snapshot", "PIM Sync Log")


def get_data():
	return {
		"fieldname": "listing",
		"transactions": [{"label": "History", "items": list(HISTORY)}],
	}
