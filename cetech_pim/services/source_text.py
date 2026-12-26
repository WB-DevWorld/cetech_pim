# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""What the pack and the papers say: a product's one checked source text (D72, Frank, 26 Dec 2026).

Whatever is read about a product ends up in one place: the words on its check-in photos, what was
said in the voice note, and the words of any picture, data sheet or safety sheet a person has the
AI read ("Read these pictures and papers"). Each reading is kept as its own note, which names the
picture or document it came from, so anybody can go back to the original.

"Put together what was read" makes one formatted text of those notes, with a heading for each
source. A person then corrects it in the PIM's own text editor: wrong words, missing parts, text
nobody needs. "I have checked this text" writes who checked it and when. Only a checked text is the
checked source text. Changing its words takes the check away (the simpler of the two rules that
were possible: nobody confirms a change, the text is checked again). Putting together again never
writes over a text a person has changed or checked without being told to: what was read since is
added under "Read later".

The text is one evidence row of the kind Source text, one for each product (`evidence.py`). So it
is ticked or unticked for write-ups like any evidence, a proposed value can name it as where it was
read, and it needs no review of its own: it is a working paper, never sent to a shop.

What later work gets:
- a write-up, and so the suggestions on the simple page, gets the checked text first, marked as
  checked by a person, and the notes it was put together from are left out, since it takes their
  place;
- words for a place get it too, with the product's versions and what it is sold as
  (`ai/local_words.py`);
- other code asks `checked_source_text(product)` for the plain words, or None.
A product without a checked text is treated as it always was.
"""

import hashlib
import json
import re
from html import escape, unescape

import frappe
import nh3
from frappe import _
from frappe.utils import cint, cstr, format_date, get_fullname, now_datetime

from cetech_pim.services import evidence as evidence_service
from cetech_pim.services.ai.settings import load_settings, may_start_runs, require_may_start_runs
from cetech_pim.services.description_html import TEXT_TAGS, as_paragraphs, clean_long, has_tags

DOCTYPE = evidence_service.DOCTYPE
SOURCE_TEXT = evidence_service.SOURCE_TEXT
NOTE = evidence_service.NOTE
# Pictures and documents read in one go: each is its own call, and somebody reads every answer.
MOST_SOURCES = 12
READ_LATER = "Read later"
# What a table cell and a numbered list may keep; nothing else of a tag is kept.
_ATTRIBUTES = {"td": {"colspan", "rowspan"}, "th": {"colspan", "rowspan", "scope"}, "ol": {"start"}}


# ---------------------------------------------------------------- the words


def source_html(html):
	"""A source text as it is kept: headings, paragraphs, lists and tables, no link and no picture."""
	text = cstr(html).strip()
	if not has_tags(text):
		return as_paragraphs(text)
	return nh3.clean(clean_long(text), tags=set(TEXT_TAGS), attributes=_ATTRIBUTES, link_rel=None).strip()


def as_plain(html):
	"""The words of a formatted text as lines: a heading on its own line, a list item after a dash."""
	text = cstr(html)
	if not has_tags(text):
		return text.strip()
	text = re.sub(r"(?is)<(script|style)\b.*?</\1\s*>", " ", text)
	text = re.sub(r"\s+", " ", text)
	text = re.sub(r"(?i)<\s*h[1-6]\b[^>]*>", "\n\n", text)
	text = re.sub(r"(?i)<\s*li\b[^>]*>", "\n- ", text)
	text = re.sub(r"(?i)<\s*/\s*t[dh]\s*>", " | ", text)
	text = re.sub(r"(?i)<\s*(br\s*/?|/\s*(p|li|h[1-6]|tr|blockquote|caption|table|ul|ol))\s*>", "\n", text)
	text = unescape(re.sub(r"<[^>]*>", "", text)).replace("\xa0", " ")
	lines = [re.sub(r"\s*\|\s*$", "", " ".join(line.split())) for line in text.split("\n")]
	text = re.sub(r"\n{3,}", "\n\n", "\n".join(lines))
	# A list stays with the line before it, and its items stay together.
	return re.sub(r"\n+(?=- )", "\n", text).strip()


def checked_source_text(product, for_a_run=False):
	"""The product's source text in plain words, once a person has checked it; else None.

	``for_a_run``: also None while the text is unticked under Use in Write-ups, since an unticked
	row is not sent to the AI.
	"""
	row = _row(product)
	if not row or not row.checked_on or (for_a_run and not cint(row.use_in_write_ups)):
		return None
	return as_plain(row.text) or None


def taken_place_of(row):
	"""The names of the notes a source text was put together from: it stands in their place."""
	return set(_built_from(row).get("notes") or {})


def _row(product):
	return frappe.db.get_value(
		DOCTYPE,
		{"product_model": product, "kind": SOURCE_TEXT},
		["name", "text", "checked_by", "checked_on", "built_from", "use_in_write_ups", "modified"],
		as_dict=True,
	)


def _built_from(row):
	try:
		held = json.loads((row and row.get("built_from")) or "{}")
	except ValueError:
		held = {}
	return held if isinstance(held, dict) else {}


def _mark(text):
	return hashlib.sha256(cstr(text).encode("utf-8")).hexdigest()[:20]


def _theirs(row):
	"""True where a person has changed or checked the text, so that it is never written over unasked."""
	return bool(row.checked_on) or _mark(row.text) != _built_from(row).get("words")


# ---------------------------------------------------------------- what was read


def reading_notes(product):
	"""The notes that hold what was read or said, oldest first: from the check-in, and from each picture and paper."""
	from cetech_pim.services import check_in, voice_notes

	known = {check_in.words_source(), voice_notes.words_source()}
	rows = frappe.get_all(
		DOCTYPE,
		filters={"product_model": product, "kind": NOTE},
		fields=["name", "text", "source", "read_from", "content_key"],
		order_by="creation asc, name asc",
	)
	return [row for row in rows if row.read_from or row.source in known]


def source_label(row):
	"""What a picture or a document is called in a heading: where the photo was taken of, or the file's name."""
	own_file = {"This product's own file", _("This product's own file")}
	if row.kind == evidence_service.PICTURE and row.source and row.source not in own_file:
		return cstr(row.source)
	return cstr(row.summary) or cstr(row.source) or cstr(row.name)


def _put_together(notes):
	"""The notes as one formatted text: a heading that names each source, and its words under it."""
	from cetech_pim.services import check_in

	printed = check_in.words_source()
	read_from = {
		row.name: row
		for row in frappe.get_all(
			DOCTYPE,
			filters={"name": ["in", [note.read_from for note in notes if note.read_from] or [""]]},
			fields=["name", "kind", "source", "summary"],
		)
	}
	html = []
	for note in notes:
		if note.source == printed and not note.read_from:
			html.append(_check_in_words(note))
			continue
		source = read_from.get(note.read_from)
		html.append(_heading(source_label(source) if source else note.source) + _paragraphs(note.text))
	return "".join(html)


def _check_in_words(note):
	"""The check-in's one note, taken apart again: what was printed on each photo under the photo's name."""
	from cetech_pim.services import check_in

	photos = {check_in.slot_label(slot) for slot in check_in.SLOT_LABEL}
	facts, parts = [], []
	for block in re.split(r"\n[ \t]*\n", cstr(note.text).strip()):
		first, _sep, rest = block.partition("\n")
		name = first.strip().removesuffix(":").strip()
		if first.strip().endswith(":") and name in photos and rest.strip():
			parts.append(_heading(name) + _paragraphs(rest))
		elif parts:
			parts.append(_paragraphs(block))
		else:
			facts.append(block)
	lead = _heading(note.source) + _paragraphs("\n".join(facts)) if facts else ""
	return lead + "".join(parts)


def _heading(words):
	return f"<h3>{escape(' '.join(cstr(words).split()), quote=False)}</h3>"


def _paragraphs(text):
	"""Read words as paragraphs: an empty line starts a new one, and each line stays a line."""
	html = []
	for block in re.split(r"\n[ \t]*\n", cstr(text).replace("\r\n", "\n").strip()):
		lines = [escape(line.strip(), quote=False) for line in block.split("\n") if line.strip()]
		if lines:
			html.append("<p>" + "<br>".join(lines) + "</p>")
	return "".join(html)


def _new_since(notes, row):
	"""The notes read, or read again, since the text was put together."""
	held = _built_from(row).get("notes") or {}
	return [note for note in notes if held.get(note.name) != note.content_key]


# ---------------------------------------------------------------- the page


@frappe.whitelist()
def view(product):
	"""The panel "What the pack and papers say" on a product's page."""
	evidence_service.require_product(product)
	row = _row(product)
	notes = reading_notes(product)
	can_change = _may_change()
	reads = can_change and bool(load_settings().enabled) and may_start_runs()
	page = {
		"name": row.name if row else "",
		"html": source_html(row.text) if row else "",
		"seen": cstr(row.modified) if row else "",
		"checked": bool(row and row.checked_on),
		"checked_by": get_fullname(row.checked_by) if row and row.checked_by else "",
		"checked_on": cstr(row.checked_on) if row and row.checked_on else "",
		"checked_day": format_date(row.checked_on) if row and row.checked_on else "",
		"sent": bool(row and cint(row.use_in_write_ups)),
		"can_change": can_change,
		"notes": len(notes),
		"new_notes": len(_new_since(notes, row)) if row else len(notes),
		"theirs": bool(row and _theirs(row)),
		"most": evidence_service.LONGEST_SOURCE_TEXT,
		"most_sources": MOST_SOURCES,
		"reads": reads,
		"reading": _reading(product) if reads else {"state": "", "message": ""},
		"sources": [],
		"prompts": [],
	}
	if reads:
		from cetech_pim.services.ai import prompts

		page["sources"] = _sources(product)
		page["prompts"] = prompts.prompts_for(prompts.READING_USE)
	return page


def _sources(product):
	"""The product's pictures and documents among its evidence, and which have been read."""
	rows = frappe.get_all(
		DOCTYPE,
		filters={"product_model": product, "kind": ["in", evidence_service.FILE_KINDS]},
		fields=["name", "kind", "source", "summary", "file_url"],
		order_by="creation asc, name asc",
	)
	read = set(
		frappe.get_all(
			DOCTYPE,
			filters={"product_model": product, "kind": NOTE, "read_from": ["is", "set"]},
			pluck="read_from",
		)
	)
	return [
		{
			"evidence": row.name,
			"kind": row.kind,
			"label": source_label(row),
			"picture": row.file_url if row.kind == evidence_service.PICTURE else "",
			"read": row.name in read,
		}
		for row in rows
	]


def _reading(product):
	"""Whether pictures and papers of this product are being read, and what came of the last reading."""
	from cetech_pim.services.ai import reading, waiting

	run = frappe.db.sql(
		"""
		select run.name, run.status, run.message from `tabPIM AI Run` run
		join `tabPIM AI Run Product` row on row.parent = run.name
		where run.prompt_name = %s and row.product_model = %s
		order by run.creation desc, run.name desc limit 1
		""",
		(reading.SOURCE_READING, product),
		as_dict=True,
	)
	if not run:
		return {"state": "", "message": ""}
	run = run[0]
	if run.status in ("Waiting", "Running", waiting.WAITING):
		return {"state": "reading", "message": waiting.for_staff() if run.status == waiting.WAITING else ""}
	results = frappe.get_all("PIM AI Run Product", filters={"parent": run.name}, pluck="status")
	if all(status == reading.READ for status in results):
		return {"state": "", "message": ""}
	return {"state": "failed", "message": cstr(run.message)}


@frappe.whitelist(methods=["POST"])
def sources(product):
	"""Before the pictures and papers are ticked: the product's own files become evidence, as for a write-up."""
	_require_may_change(product)
	evidence_service.add_product_files(product)
	return view(product)


@frappe.whitelist(methods=["POST"])
def put_together(product, start_again=0):
	"""Make the source text from what was read, or add what was read since under "Read later".

	A text a person has changed or checked is never written over unless ``start_again`` says so.
	"""
	_require_may_change(product)
	notes = reading_notes(product)
	if not notes:
		frappe.throw(
			_(
				"Nothing has been read for this product yet. Read its pictures and papers first, or write the text yourself."
			),
			frappe.ValidationError,
		)
	doc = _doc(product)
	whole = True
	if doc is None:
		doc = frappe.get_doc(
			{
				"doctype": DOCTYPE,
				"product_model": product,
				"kind": SOURCE_TEXT,
				"text": _put_together(notes),
				"source": _("Put together from what was read"),
				"use_in_write_ups": 1,
			}
		)
		doc.insert()
	elif cint(start_again) or not _theirs(doc):
		doc.text = _put_together(notes)
		doc.save()
	else:
		new = _new_since(notes, doc)
		if not new:
			return {
				**view(product),
				"message": _("Nothing new has been read since this text was put together."),
			}
		doc.text = cstr(doc.text) + f"<h2>{escape(_(READ_LATER), quote=False)}</h2>" + _put_together(new)
		doc.save()
		whole = False
	held = _built_from(doc)
	held["notes"] = {note.name: note.content_key for note in notes}
	if whole:
		# What the text was when it was made: a later difference is a person's own change.
		held["words"] = _mark(doc.text)
	doc.db_set("built_from", json.dumps(held), update_modified=False)
	return view(product)


@frappe.whitelist(methods=["POST"])
def save(product, html, seen=None):
	"""Keep the text as a person wrote or corrected it. A change to its words takes the check away."""
	_require_may_change(product)
	doc = _doc(product)
	if doc is None:
		doc = frappe.get_doc(
			{
				"doctype": DOCTYPE,
				"product_model": product,
				"kind": SOURCE_TEXT,
				"text": html,
				"source": _("Written by {0}").format(get_fullname(frappe.session.user)),
				"use_in_write_ups": 1,
			}
		)
		doc.insert()
		return view(product)
	_same_as_seen(doc, seen)
	doc.text = html
	doc.save()
	return view(product)


@frappe.whitelist(methods=["POST"])
def check(product, seen=None):
	"""I have checked this text: who and when. From here on it is the checked source text."""
	_require_may_change(product)
	doc = _doc(product)
	if doc is None:
		frappe.throw(
			_("There is no text to check yet. Put together what was read, or write it, first."),
			frappe.ValidationError,
		)
	_same_as_seen(doc, seen)
	doc.checked_by = frappe.session.user
	doc.checked_on = now_datetime()
	doc.flags[evidence_service.CHECK_FLAG] = True
	doc.save()
	return view(product)


@frappe.whitelist(methods=["POST"])
def read(product, evidence, prompt=None, extra_instructions=None):
	"""Have the AI read the ticked pictures and PDF documents word for word, each as its own note.

	In the background, within the limits in AI Settings. ``prompt`` and ``extra_instructions`` are
	what the person chose and typed under "How should it be done?". A picture or document that
	cannot be read whole is refused here, by name, before anything is sent.
	"""
	from cetech_pim.services.ai import proposals, reading

	_require_may_change(product)
	names = list(dict.fromkeys(cstr(name) for name in frappe.parse_json(evidence) or [] if name))
	if not names:
		frappe.throw(_("Tick the pictures and papers to read."), frappe.ValidationError)
	if len(names) > MOST_SOURCES:
		frappe.throw(
			_("Tick at most {0} at a time. Somebody has to read each answer afterwards.").format(
				MOST_SOURCES
			),
			frappe.ValidationError,
		)
	rows = {
		row.name: row
		for row in frappe.get_all(
			DOCTYPE,
			filters={
				"name": ["in", names],
				"product_model": product,
				"kind": ["in", evidence_service.FILE_KINDS],
			},
			fields=["name", "kind", "source", "summary", "file", "file_url"],
		)
	}
	if len(rows) != len(names):
		frappe.throw(
			_("One of the ticked pictures or papers is no longer there. Reload the page and tick again."),
			frappe.ValidationError,
		)
	require_may_start_runs()
	if not load_settings().enabled:
		frappe.throw(proposals.switched_off_message(), frappe.ValidationError)
	if _reading(product)["state"] == "reading":
		frappe.throw(
			_("Pictures and papers of this product are being read already. Wait until that is done."),
			frappe.ValidationError,
		)
	for name in names:
		why_not = reading.why_not(rows[name])
		if why_not:
			frappe.throw(
				_("{0} cannot be read: {1} Untick it and start again.").format(
					source_label(rows[name]), why_not
				),
				frappe.ValidationError,
			)
	proposals.start_source_reading(product, names, prompt, extra_instructions)
	return view(product)


def keep_reading(product, evidence, data):
	"""Keep what the AI read from one picture or document, as its note. Called by the run.

	Returns False when there were no words. A source read again gets its note written again.
	"""
	words = cstr(data.get("text")).strip()[: evidence_service.LONGEST_TEXT]
	if not words:
		return False
	source = frappe.db.get_value(DOCTYPE, evidence, ["name", "kind", "source", "summary"], as_dict=True)
	note = frappe.db.get_value(
		DOCTYPE, {"product_model": product, "kind": NOTE, "read_from": evidence}, "name"
	)
	if note:
		doc = frappe.get_doc(DOCTYPE, note)
		doc.text = words
	else:
		doc = frappe.get_doc(
			{
				"doctype": DOCTYPE,
				"product_model": product,
				"kind": NOTE,
				"text": words,
				"source": _("Read from {0}").format(source_label(source))[:140],
				"read_from": evidence,
				"use_in_write_ups": 1,
			}
		)
	# Who may do this was checked when the reading was started; the run has no rights of its own.
	doc.flags.ignore_permissions = True
	doc.save()
	return True


# ---------------------------------------------------------------- small helpers


def _doc(product):
	name = frappe.db.get_value(DOCTYPE, {"product_model": product, "kind": SOURCE_TEXT}, "name")
	return frappe.get_doc(DOCTYPE, name) if name else None


def _may_change():
	return bool(frappe.has_permission(DOCTYPE, "create") and frappe.has_permission(DOCTYPE, "write"))


def _require_may_change(product):
	evidence_service.require_product(product)
	if not _may_change():
		frappe.throw(
			_("Your login may not change what the pack and papers say. A PIM Editor or a PIM Manager does."),
			frappe.PermissionError,
		)


def _same_as_seen(doc, seen):
	"""Two people at one text: the second is told, and nobody's words are written over unseen."""
	if seen and cstr(doc.modified) != cstr(seen):
		frappe.throw(
			_(
				"{0} changed this text while you had it open. Copy what you wrote, reload the page and read it again."
			).format(get_fullname(doc.modified_by)),
			frappe.ValidationError,
		)
