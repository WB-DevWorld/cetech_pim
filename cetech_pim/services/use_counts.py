# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""What is used, counted, so that the owner can decide later what may go (D67).

One line a day for each page, list, form, report and button of our apps: how often, and by how many
people. Never who, never which record, never what was typed. The browser gathers a minute of use and
hands it over in one call that nothing waits for (public/js/pim_use_counts.js); a call that fails is
forgotten. Once a day each switch that is on gets a line too.

To count people once a day without keeping who they are, the cache holds for two days a mark made
from the login and a secret made new each day. The marks cannot be turned back into logins, and they
never reach the database.

The apps whose pages are counted say so themselves in the hook `pim_counts_use_of`, and the record
types outside a settings page whose tick boxes are switches in `pim_switches_on`.
"""

import hashlib
import json
import re
import secrets
from pathlib import Path

import frappe
from frappe.utils import cint, cstr, now, today

COUNT = "PIM Use Count"
USED = ("Page", "List", "Form", "Report", "Button")
SWITCH = "Switch"
MOST_LINES = 100
MOST_TIMES = 500
TWO_DAYS = 2 * 24 * 60 * 60
MARKS = "pim_used_by"
# A part of a page, such as `products` in My Work: small letters, so never a code or a name of ours.
PART = re.compile(r"[a-z]+(-[a-z]+)*")
JS_WORDS = re.compile(r'"([A-Z][^"\\\n{}<>]{1,59})"')
PY_WORDS = re.compile(r'\b_\(\s*"([A-Z][^"\\\n{}<>]{1,59})"')


# What is ours
# ------------


def ours():
	"""The pages, reports and record types of the apps that asked to be counted, by kind."""
	return frappe.cache.get_value("pim_counted_things", _find_ours)


def _apps():
	installed = set(frappe.get_installed_apps())
	return [app for app in dict.fromkeys(frappe.get_hooks("pim_counts_use_of")) if app in installed]


def _find_ours():
	modules = [module for app in _apps() for module in frappe.get_module_list(app)]
	in_modules = {"module": ["in", modules]}
	return {
		"pages": sorted(frappe.get_all("Page", filters=in_modules, pluck="name")),
		"workspaces": sorted(frappe.get_all("Workspace", filters={**in_modules, "public": 1}, pluck="name")),
		"reports": sorted(frappe.get_all("Report", filters=in_modules, pluck="name")),
		"records": sorted(frappe.get_all("DocType", filters={**in_modules, "istable": 0}, pluck="name")),
	}


def button_words():
	"""Every fixed text in our pages. A button is counted only when its words are one of these, so
	that a product, a customer or anything typed can never become a line here."""
	return set(frappe.cache.get_value("pim_button_words", _find_button_words))


def _find_button_words():
	words = set()
	for app in _apps():
		root = Path(frappe.get_app_path(app))
		for pattern, ending in ((JS_WORDS, "*.js"), (PY_WORDS, "*.py")):
			for path in root.rglob(ending):
				inside = path.relative_to(root).parts
				if "tests" not in inside and "node_modules" not in inside:
					words.update(pattern.findall(path.read_text(encoding="utf-8")))
	return sorted(words)


def add_to_boot(bootinfo):
	"""Hook `extend_bootinfo`: the names the browser may count. Without them it counts nothing."""
	try:
		bootinfo["pim_counted_things"] = ours()
	except Exception:
		frappe.logger("pim").error("Use counts: the names could not be read", exc_info=True)


# Counting
# --------


@frappe.whitelist(methods=["POST"])
def add(used):
	"""A minute of use from one browser: `[[kind, what, detail, times], ...]`. It answers nothing."""
	try:
		lines = _checked(json.loads(used))
		if lines and frappe.get_cached_value("User", frappe.session.user, "user_type") == "System User":
			day = today()
			for line, times in sorted(lines.items()):
				_write(day, *line, times, _new_today(day, line))
	except Exception:
		# A count is never worth a message to somebody at work.
		frappe.logger("pim").error("Use counts: a minute of use was not counted", exc_info=True)


def _checked(used):
	things, words, lines = ours(), None, {}
	places = {
		"Page": {*things["pages"], *things["workspaces"]},
		"List": set(things["records"]),
		"Form": set(things["records"]),
		"Report": set(things["reports"]),
	}
	places["Button"] = set().union(*places.values())
	for kind, what, detail, times in used[:MOST_LINES]:
		detail = cstr(detail)
		if kind not in USED or what not in places[kind]:
			continue
		if kind == "Button":
			words = button_words() if words is None else words
			if detail not in words:
				continue
		elif detail and not (kind == "Page" and len(detail) <= 30 and PART.fullmatch(detail)):
			continue
		line = (kind, what, detail)
		lines[line] = min(lines.get(line, 0) + max(cint(times), 0), MOST_TIMES)
	return {line: times for line, times in lines.items() if times}


def _new_today(day, line):
	"""1 when this person has not used it before today, else 0. Without a cache nobody is counted."""
	try:
		cache = frappe.cache
		secret_key = cache.make_key(f"{MARKS}:{day}")
		cache.set(secret_key, secrets.token_hex(16), nx=True, ex=TWO_DAYS)
		secret = cache.get(secret_key)
		mark = hashlib.sha256(secret + frappe.session.user.encode()).hexdigest()[:24]
		people = cache.make_key(f"{MARKS}:{day}:{_name(day, *line)}")
		new = cache.execute_command("SADD", people, mark)
		cache.expire(people, TWO_DAYS)
		return cint(new)
	except Exception:
		return 0


def _name(day, kind, what, detail):
	return hashlib.sha256("|".join((cstr(day), kind, what, detail)).encode()).hexdigest()[:20]


def _write(day, kind, what, detail, times, people, add_up=True):
	"""One statement, so that two people pressing at the same moment are both counted."""
	frappe.db.sql(
		"""insert into `tabPIM Use Count`
			(name, creation, modified, modified_by, owner, docstatus, idx, day, kind, what, detail, times, people)
		values (%(name)s, %(now)s, %(now)s, 'Administrator', 'Administrator', 0, 0,
			%(day)s, %(kind)s, %(what)s, %(detail)s, %(times)s, %(people)s)
		on duplicate key update
			times = if(%(add_up)s, times, 0) + values(times),
			people = people + values(people)""",
		{
			"name": _name(day, kind, what, detail),
			"now": now(),
			"day": day,
			"kind": kind,
			"what": what,
			"detail": detail,
			"times": times,
			"people": people,
			"add_up": cint(add_up),
		},
	)


# Switches
# --------


def switches():
	"""Every tick box on our settings pages, and on the record types an app names, with how many of
	its records have it ticked now."""
	named = set(frappe.get_hooks("pim_switches_on"))
	found = []
	for record in ours()["records"]:
		meta = frappe.get_meta(record)
		if not meta.issingle and record not in named:
			continue
		for field in meta.get("fields", {"fieldtype": "Check"}):
			if field.hidden or field.read_only:
				continue
			on = (
				cint(frappe.db.get_single_value(record, field.fieldname))
				if meta.issingle
				else frappe.db.count(record, {field.fieldname: 1})
			)
			found.append(
				frappe._dict(record=record, fieldname=field.fieldname, label=field.label, on=cint(on))
			)
	return found


def note_switches():
	"""Once a day: a line for each switch that is on, so that one nobody ever used can be told from
	one that was on last month."""
	day = today()
	for switch in switches():
		if switch.on:
			_write(day, SWITCH, switch.record, switch.fieldname, switch.on, 0, add_up=False)
