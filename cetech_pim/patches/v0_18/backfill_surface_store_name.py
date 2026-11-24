# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Copy each store's name onto its sales surfaces, for the new Store box (0.18.1).

A sales surface is shown with its store's name wherever one is chosen, so that Retail (on the
online shop) and Retail (staging) are told apart (team 1's pilot, 23 Nov 2026: the drill's
listing was made on Retail where Retail (staging) was meant). New and saved surfaces take the
name by themselves; this fills the ones made before. `modified` is not touched, and running it
again changes nothing.
"""


def execute():
	import frappe

	for surface in frappe.get_all("PIM Sales Surface", fields=["name", "external_instance", "store_name"]):
		store_name = (
			frappe.db.get_value("PIM External Instance", surface.external_instance, "instance_name")
			if surface.external_instance
			else None
		)
		if store_name and store_name != surface.store_name:
			frappe.db.set_value(
				"PIM Sales Surface", surface.name, "store_name", store_name, update_modified=False
			)
