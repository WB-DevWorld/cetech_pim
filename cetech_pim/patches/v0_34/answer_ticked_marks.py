# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""A box ticked for fragile, battery or flammable becomes the answer Yes (D55).

A box that is not ticked stays unanswered: nobody said No. Only the empty new fields are filled,
the boxes and `modified` are not touched, and running it again changes nothing.
"""


def execute():
	import frappe

	from cetech_pim.services.logistics import HANDLING_MARKS, answer_field

	for doctype in ("PIM Product Family", "PIM Offer Logistics"):
		for mark in HANDLING_MARKS:
			frappe.db.set_value(
				doctype,
				{mark: 1, answer_field(mark): ["is", "not set"]},
				answer_field(mark),
				"Yes",
				update_modified=False,
			)
