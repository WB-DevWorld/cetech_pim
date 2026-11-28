# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Give each family the ERPNext item group of the same name, where there is exactly one.

The setup files made one item group for each family, named as the family (Emulsion Paint, Screws,
and so on). This fills `PIM Product Family.erp_item_group` once, so that an Item the PIM makes goes
in its family's group without a Manager typing twelve forms. A family that already has a group, or
whose name matches no group with no groups under it, is left as it is. Safe to run again.
"""

import frappe


def execute():
	if not frappe.db.has_column("PIM Product Family", "erp_item_group"):
		return
	filled = 0
	for family in frappe.get_all(
		"PIM Product Family", filters={"erp_item_group": ["in", ["", None]]}, fields=["name", "family_name"]
	):
		groups = frappe.get_all(
			"Item Group",
			filters={"item_group_name": (family.family_name or "").strip(), "is_group": 0},
			pluck="name",
		)
		if len(groups) == 1:
			frappe.db.set_value(
				"PIM Product Family", family.name, "erp_item_group", groups[0], update_modified=False
			)
			filled += 1
	print(f"families given the item group of their name: {filled}")
