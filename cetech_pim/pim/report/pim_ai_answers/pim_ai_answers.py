# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""What staff did with the AI's answers (D61): used as written, changed first, or left out.

Two kinds of work are counted. What the AI read from the photos of a check-in is compared with what
the person gave when they made the product (`PIM Check In.made_with`). What it suggested for a
product is counted by the decision kept on each suggestion. The report only reads.
"""

import json

import frappe
from frappe import _
from frappe.utils import add_days, cstr

from cetech_pim.pim.report._queries import require_report

PHOTOS = "Read from photos"
SUGGESTED = "Suggested for the product"
# What the AI reads from the photos, and the same thing as the person gave it.
READ = (
	("read_name", "product_name", "Name"),
	("read_family", "product_family", "Kind of product"),
	("read_brand", "brand", "Brand"),
	("read_model", "manufacturer_model", "Model number"),
	("read_barcode", "barcode", "Barcode"),
)
DECISIONS = {"Accepted": "as_written", "Changed and accepted": "changed", "Refused": "left_out"}
COUNTS = ("as_written", "changed", "left_out", "waiting", "no_answer")


def execute(filters=None):
	require_report("PIM AI Proposal")
	filters = frappe._dict(filters or {})
	rows = []
	if filters.work != SUGGESTED:
		rows += _from_photos(filters)
	if filters.work != PHOTOS:
		rows += _suggested(filters)
	for row in rows:
		decided = row["as_written"] + row["changed"] + row["left_out"]
		row["answers"] = decided + row["waiting"]
		row["share"] = 100.0 * row["as_written"] / decided if decided else None
	return _columns(), rows


def _columns():
	def count(label, fieldname, width=110):
		return {"label": label, "fieldname": fieldname, "fieldtype": "Int", "width": width}

	return [
		{"label": _("What"), "fieldname": "what", "fieldtype": "Data", "width": 220},
		{"label": _("Share Used as Written"), "fieldname": "share", "fieldtype": "Percent", "width": 180},
		count(_("Answers"), "answers"),
		count(_("As Written"), "as_written"),
		count(_("Changed First"), "changed", 120),
		count(_("Left Out"), "left_out"),
		count(_("Not Decided Yet"), "waiting", 130),
		count(_("AI Had No Answer"), "no_answer", 150),
		{"label": _("Work"), "fieldname": "work", "fieldtype": "Data", "width": 190},
	]


def _row(work, what):
	return {"work": work, "what": what, **dict.fromkeys(COUNTS, 0)}


def _dates(filters):
	conditions = []
	if filters.from_date:
		conditions.append(["creation", ">=", filters.from_date])
	if filters.to_date:
		conditions.append(["creation", "<", add_days(filters.to_date, 1)])
	return conditions


def _from_photos(filters):
	rows = [_row(PHOTOS, _(label)) for _read, _given, label in READ]
	for check_in in frappe.get_all(
		"PIM Check In",
		filters=[["read_state", "=", "Read"], ["made_with", "is", "set"], *_dates(filters)],
		fields=["made_with", *(read for read, _given, _label in READ)],
	):
		given = json.loads(check_in.made_with)
		if filters.product_family and given.get("product_family") != filters.product_family:
			continue
		for row, (read, name, _label) in zip(rows, READ, strict=True):
			answer = _same(check_in.get(read), name)
			mine = _same(given.get(name), name)
			if not answer:
				row["no_answer"] += 1
			elif name == "barcode" and not mine:
				# Nobody was asked for the barcode, so nobody has said whether it was right.
				row["waiting"] += 1
			else:
				row["as_written" if answer == mine else "changed" if mine else "left_out"] += 1
	return [row for row in rows if any(row[count] for count in COUNTS)]


def _same(value, name):
	"""Capitals and spaces do not make another answer, nor does the 0 before an American barcode."""
	value = " ".join(cstr(value).split()).casefold()
	return value.lstrip("0") if name == "barcode" else value


def _suggested(filters):
	products = _dates(filters)
	if filters.product_family:
		mine = frappe.get_all(
			"PIM Product Model", filters={"product_family": filters.product_family}, pluck="name"
		)
		products.append(["product_model", "in", mine or [""]])
	proposals = frappe.get_all("PIM AI Proposal", filters=products, pluck="name")
	if not proposals:
		return []
	rows = {}
	child = {"parenttype": "PIM AI Proposal", "parent": ["in", proposals]}
	for value in frappe.get_all(
		"PIM AI Proposed Value", filters=child, fields=["label", "decision"], order_by="parent asc, idx asc"
	):
		row = rows.setdefault(value.label, _row(SUGGESTED, value.label))
		row[DECISIONS.get(value.decision, "waiting")] += 1
	for question in frappe.get_all("PIM AI Question", filters=child, fields=["label"]):
		if question.label:
			rows.setdefault(question.label, _row(SUGGESTED, question.label))["no_answer"] += 1
	return sorted(
		rows.values(), key=lambda row: (-(row["as_written"] + row["changed"] + row["left_out"]), row["what"])
	)
