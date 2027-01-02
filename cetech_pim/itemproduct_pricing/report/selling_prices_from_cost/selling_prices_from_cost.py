# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Selling Prices From Cost: every Item that is sold, its cost, how its price is made up, and today's price.

Read only. The two buttons on it (selling_prices_from_cost.js) call catalogue.py.
"""

from frappe import _

from cetech_pim.itemproduct_pricing import catalogue


def execute(filters=None):
	rows = catalogue.look(filters)
	count = {state: 0 for state in catalogue.STATES}
	for row in rows:
		count[row.state] += 1
	summary = [
		{
			"label": _(state),
			"value": count[state],
			"datatype": "Int",
			"indicator": "Green" if state == catalogue.RIGHT else "Orange",
		}
		for state in catalogue.STATES
		if count[state]
	]
	return columns(), rows, None, None, summary


def columns():
	def money(fieldname, label, width=110, currency="currency"):
		return {
			"fieldname": fieldname,
			"label": label,
			"fieldtype": "Currency",
			"options": currency,
			"width": width,
		}

	return [
		{"fieldname": "item_name", "label": _("Item"), "fieldtype": "Data", "width": 240},
		{"fieldname": "state", "label": _("What to Know"), "fieldtype": "Data", "width": 140},
		money("price_now", _("Price Now")),
		money("worked_out", _("Worked-Out Price"), 130),
		money("difference", _("Up or Down By"), 120),
		money("landed_cost", _("Landed Cost"), currency="cost_currency"),
		money("markup", _("Markup"), currency="cost_currency"),
		money("before_tax", _("Price Before Tax"), 125, "cost_currency"),
		money("tax", _("Tax"), currency="cost_currency"),
		{"fieldname": "cost_basis", "label": _("How the Cost Is Known"), "fieldtype": "Data", "width": 170},
		{"fieldname": "kept", "label": _("Price Is Kept"), "fieldtype": "Check", "width": 100},
		{"fieldname": "not_ready", "label": _("Also Missing"), "fieldtype": "Data", "width": 190},
		{
			"fieldname": "item_group",
			"label": _("Item Group"),
			"fieldtype": "Link",
			"options": "Item Group",
			"width": 150,
		},
		{
			"fieldname": "company",
			"label": _("Owning Business"),
			"fieldtype": "Link",
			"options": "Company",
			"width": 150,
		},
		{"fieldname": "item_code", "label": _("Item Code"), "fieldtype": "Data", "width": 130},
	]
