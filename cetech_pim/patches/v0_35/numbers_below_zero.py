# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Can Be Below Zero is ticked where a number below zero is in use already (D63).

A typed number below zero is refused from now on unless its attribute takes it. An attribute that
already holds one on a product or a version goes on taking it. No value, product or approval is
touched, and running it again changes nothing.
"""


def execute():
	import frappe

	fields = {"Integer": "value_integer", "Decimal": "value_decimal", "Measurement": "measurement_value"}
	for data_type, field in fields.items():
		in_use = frappe.get_all(
			"PIM Product Attribute Value", filters={field: ["<", 0]}, pluck="attribute", distinct=True
		)
		if in_use:
			frappe.db.set_value(
				"PIM Attribute",
				{"name": ["in", in_use], "data_type": data_type, "can_be_below_zero": 0},
				"can_be_below_zero",
				1,
				update_modified=False,
			)
