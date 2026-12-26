# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""A mark of the staff page's script, so that a browser can tell that it runs an older one.

Frappe keeps a Page's script in the browser and runs that copy without asking again. In Frappe
16.60 the copy is dropped only when the build version changes, after two days, or when the Desk is
reloaded twice within five seconds: a migrate or a cleared cache does not drop it (the rule is
written out at the top of `pim/page/pim_home/pim_home.js`). The page therefore compares the mark of
the script it runs with this one, and loads itself afresh when they differ.
"""

import os
import struct

import frappe

PAGE = "pim-home"
# The mark by (the newest change among the page's files, the language): worked out once for each.
_kept = {}


def mark():
	"""The mark of the script as the server hands it out to this person now."""
	folder = os.path.join(frappe.get_app_path("cetech_pim"), "pim", "page", "pim_home")
	newest = max(entry.stat().st_mtime_ns for entry in os.scandir(folder) if entry.is_file())
	key = (newest, frappe.local.lang)
	if key not in _kept:
		page = frappe.get_doc("Page", PAGE)
		page.load_assets()
		_kept.clear()
		_kept[key] = mark_of(page.script or "")
	return _kept[key]


def mark_of(script):
	"""Its length and two sums of its characters, as `scriptMark` in pim_home_list.js works them out."""
	units = script.encode("utf-16-le")
	codes = struct.unpack(f"<{len(units) // 2}H", units)
	mix = 0
	for at, code in enumerate(codes):
		mix = (mix + code * (at % 251 + 1)) & 0xFFFFFFFF
	return f"{len(codes)}.{sum(codes) & 0xFFFFFFFF}.{mix}"
