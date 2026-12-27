# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Many records at once, as a site has after months of work. Shared by several test modules.

A list that reads a number of records and chooses among them afterwards works in every small test, and
loses the one that counts on a real site. These copies are put straight into the table: no rule of the
record runs, so nothing but the reading of a list is to be tested with them.
"""

import frappe


def copies(doctype, name, times, unique=(), **values):
	"""``times`` copies of one record, named ``<name>-1`` and on, with ``values`` in their columns. A column
	in ``unique`` gets the same ending. Returns their names."""
	row = frappe.db.sql(f"select * from `tab{doctype}` where name = %s", name, as_dict=True)[0]
	row.update(values)
	rows = []
	for number in range(1, times + 1):
		one = {**row, "name": f"{name}-{number}"}
		one.update({column: f"{str(row[column])[:120]}-{number}" for column in unique})
		rows.append(one)
	frappe.db.bulk_insert(doctype, list(row), [tuple(one.values()) for one in rows])
	return [one["name"] for one in rows]
