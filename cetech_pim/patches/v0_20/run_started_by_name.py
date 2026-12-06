# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Give the runs made before 0.20.4 the name of the person who started them.

The runs list and a run's page showed the login ("Started By trial.editor@...") where staff read
names (readiness note of 5 Dec 2026, item 10). New runs keep the name when they are written; this
fills it for the runs made before, from the login they keep. `modified` is not touched, and running
it again changes nothing.
"""


def execute():
	import frappe
	from frappe.utils import get_fullname

	if not frappe.db.has_column("PIM AI Run", "started_by_name"):
		return
	for name, user in frappe.get_all(
		"PIM AI Run",
		filters={"started_by": ["is", "set"], "started_by_name": ["in", ["", None]]},
		fields=["name", "started_by"],
		as_list=True,
	):
		frappe.db.set_value("PIM AI Run", name, "started_by_name", get_fullname(user), update_modified=False)
