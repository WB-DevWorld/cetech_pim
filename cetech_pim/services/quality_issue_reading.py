# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Choose which quality-issue rows a report may show.

This module does not query or save. The caller supplies pages and the two
permission answers. Rows for an entity or issue the reader cannot open are
omitted, including their names and messages.
"""

from __future__ import annotations

ENTITY_DOCTYPES = ("PIM Product Model", "PIM Listing")
SEVERITIES = ("Blocking", "Error", "Warning", "Info")
SHOW_LIMIT = 100
EXAMINE_LIMIT = 400
PAGE_SIZE = 50
MAX_MESSAGE = 2000

COLUMNS = (
	"name",
	"entity_doctype",
	"entity_name",
	"severity",
	"message",
	"fieldname",
	"attribute",
	"status",
	"blocks_readiness",
	"quality_rule",
)


def permitted(row, can_read_entity, can_read_issue):
	if not isinstance(row, dict):
		return False
	doctype = row.get("entity_doctype")
	entity = row.get("entity_name")
	issue = row.get("name")
	if doctype not in ENTITY_DOCTYPES:
		return False
	if not isinstance(entity, str) or not entity or not isinstance(issue, str) or not issue:
		return False
	if not can_read_issue(issue):
		return False
	return bool(can_read_entity(doctype, entity))


def project(row):
	shown = {}
	for key in COLUMNS:
		value = row.get(key)
		if key == "message":
			text = "" if value is None else str(value)
			if len(text) > MAX_MESSAGE:
				text = text[:MAX_MESSAGE] + "…"
			value = text
		elif key == "blocks_readiness":
			value = 1 if value in (1, True, "1") else 0
		shown[key] = value
	return shown


def read_detail(
	fetch_page,
	can_read_entity,
	can_read_issue,
	severities,
	show_limit=SHOW_LIMIT,
	examine_limit=EXAMINE_LIMIT,
	page_size=PAGE_SIZE,
):
	"""Return visible rows, whether another readable row remains, and whether the scan stopped early.

	``fetch_page(severity, start, limit)`` returns at most ``limit`` rows. Ask for one extra so a
	full page can be told apart from the end of that severity.
	"""

	visible = []
	examined = 0
	stopped_early = False
	for severity in severities or ():
		if severity not in SEVERITIES:
			continue
		start = 0
		while True:
			if examined >= examine_limit:
				stopped_early = True
				break
			want = min(page_size, examine_limit - examined)
			batch = list(fetch_page(severity, start, want + 1) or [])
			has_more = len(batch) > want
			batch = batch[:want]
			examined += len(batch)
			for row in batch:
				if not permitted(row, can_read_entity, can_read_issue):
					continue
				if len(visible) >= show_limit:
					return visible[:show_limit], True, False
				visible.append(project(row))
			if has_more and examined >= examine_limit:
				stopped_early = True
				break
			if not has_more or len(batch) < want:
				break
			start += len(batch)
		if stopped_early:
			break
	return visible, False, stopped_early
