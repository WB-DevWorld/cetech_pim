# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""What is used, how often and by how many people, and which switches are on (D67).

It adds up the daily counts of services/use_counts.py and puts beside them what nobody opened, since
that is what can go. It names nobody. People are counted within a day: the counts of two days cannot
be added, because nothing says whether they were the same people, so the busiest day is shown.
"""

import frappe
from frappe import _
from frappe.utils import cint, format_date

from cetech_pim.pim.report._queries import require_report
from cetech_pim.services import use_counts

KINDS = (*use_counts.USED, use_counts.SWITCH)


def execute(filters=None):
	require_report(use_counts.COUNT)
	filters = frappe._dict(filters or {})
	counted = _counted(filters)
	rows = [
		_row(kind, record, detail, count)
		for (kind, record, detail), count in counted.items()
		if kind != use_counts.SWITCH
	]
	opened = {(kind, record) for kind, record, _detail in counted}
	rows += [_row(kind, record) for kind, record in _everything() if not _was_opened(kind, record, opened)]
	rows += [
		_switch_row(switch, counted.get((use_counts.SWITCH, switch.record, switch.fieldname)))
		for switch in use_counts.switches()
	]
	if filters.kind:
		rows = [row for row in rows if row["kind"] == filters.kind]
	if cint(filters.not_used):
		rows = [row for row in rows if not row["days"] and row.get("now") in (None, _("Off"))]
	rows.sort(
		key=lambda row: (
			KINDS.index(row["kind"]),
			-(row["times"] or 0),
			-row["days"],
			row["what"],
			row["place"],
		)
	)
	return _columns(), rows, _message()


def _columns():
	return [
		{"label": _("What"), "fieldname": "what", "fieldtype": "Data", "width": 300},
		{"label": _("Kind"), "fieldname": "kind", "fieldtype": "Data", "width": 90},
		{"label": _("On the Page"), "fieldname": "place", "fieldtype": "Data", "width": 220},
		{"label": _("Times"), "fieldname": "times", "fieldtype": "Int", "width": 90},
		{"label": _("People on the Busiest Day"), "fieldname": "people", "fieldtype": "Int", "width": 200},
		{"label": _("Days Used or On"), "fieldname": "days", "fieldtype": "Int", "width": 150},
		{"label": _("Last Day"), "fieldname": "last_day", "fieldtype": "Date", "width": 110},
		{"label": _("Switch Now"), "fieldname": "now", "fieldtype": "Data", "width": 130},
	]


def _message():
	first = frappe.get_all(use_counts.COUNT, pluck="day", order_by="day asc", limit=1)
	if not first:
		return _("Nothing has been counted yet. Counting starts when somebody opens a page.")
	return _(
		"Counted since {0}. Pages, reports and switches that nobody used are listed too. A button that nobody pressed is not listed."
	).format(format_date(first[0]))


def _counted(filters):
	"""The daily lines of these days, added up: {(kind, record, detail): count}."""
	conditions = []
	if filters.from_date:
		conditions.append(["day", ">=", filters.from_date])
	if filters.to_date:
		conditions.append(["day", "<=", filters.to_date])
	counted = {}
	for line in frappe.get_all(
		use_counts.COUNT,
		filters=conditions,
		fields=["day", "kind", "what", "detail", "times", "people"],
		order_by="day asc",
	):
		count = counted.setdefault(
			(line.kind, line.what, line.detail or ""), frappe._dict(times=0, people=0, days=0)
		)
		count.times += line.times
		count.people = max(count.people, line.people)
		count.days += 1
		count.last_day = line.day
	return counted


def _everything():
	"""Each page, report and record type of our apps, as the kind it is opened as."""
	things = use_counts.ours()
	yield from (("Page", name) for name in (*things["pages"], *things["workspaces"]))
	yield from (("Report", name) for name in things["reports"])
	settings = set(frappe.get_all("DocType", filters={"issingle": 1}, pluck="name"))
	yield from (("Form" if name in settings else "List", name) for name in things["records"])


def _was_opened(kind, record, opened):
	# A record opened from a link was used, though nobody opened its list.
	return (kind, record) in opened or (kind == "List" and ("Form", record) in opened)


def _name(record):
	return _(frappe.db.get_value("Page", record, "title", cache=True) or record)


def _row(kind, record, detail="", count=None):
	button = kind == "Button"
	count = count or frappe._dict(times=0, people=0, days=0)
	return {
		"kind": kind,
		# The page draws the staff words of a list, form or report from its own name.
		"record": record,
		"what": _(detail) if button else f"{_name(record)}: {detail}" if detail else _name(record),
		"place": _name(record) if button else "",
		"times": count.times,
		"people": count.people,
		"days": count.days,
		"last_day": count.last_day,
	}


def _switch_row(switch, count):
	records = 0 if frappe.get_meta(switch.record).issingle else frappe.db.count(switch.record)
	on = _("On") if records < 2 else _("On for {0} of {1}").format(switch.on, records)
	return {
		"kind": use_counts.SWITCH,
		"record": switch.record,
		"what": _(switch.label),
		"place": _(switch.record),
		"times": None,
		"people": None,
		"days": count.days if count else 0,
		"last_day": count.last_day if count else None,
		"now": on if switch.on else _("Off"),
	}
