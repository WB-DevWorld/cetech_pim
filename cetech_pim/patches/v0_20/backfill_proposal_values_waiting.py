# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Count the values still waiting on each proposal made before, for the new column (after 0.20.0).

The proposals list shows how many values of each proposal still wait for Accept, Change or
Refuse (the checker's W41, 30 Nov 2026). New proposals and every decision keep the count; this
fills the ones made before. `modified` is not touched, and running it again changes nothing.
"""


def execute():
	import frappe

	if not frappe.db.has_column("PIM AI Proposal", "values_waiting"):
		return
	counts = dict(
		frappe.db.sql(
			"""
			select parent, count(*) from `tabPIM AI Proposed Value`
			where parenttype = 'PIM AI Proposal' and ifnull(decision, 'Waiting') = 'Waiting'
			group by parent
			"""
		)
	)
	for name, stored in frappe.get_all("PIM AI Proposal", fields=["name", "values_waiting"], as_list=True):
		waiting = int(counts.get(name) or 0)
		if waiting != int(stored or 0):
			frappe.db.set_value("PIM AI Proposal", name, "values_waiting", waiting, update_modified=False)
