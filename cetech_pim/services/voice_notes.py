# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""A voice note with the photos of a check-in (D47).

Whoever unpacks the goods says what the photos do not show: what it is, how many came, what is in
the box. One note for each check-in, up to two minutes; a new one takes the place of the old.
Off until **Voice Notes with Photos** is ticked in PIM Settings.

The words can be typed by anybody who listens. Where the AI is on and its provider is OpenAI they
are written down by it (`ai/voice.py`), within the spending limits; Anthropic takes no recordings.
What a person typed is never replaced. The words go to the product as evidence, as the words on the
photos do. The recording is somebody's voice, so it is removed once its words are on the product.
"""

import frappe
from frappe import _
from frappe.utils import cint, cstr

from cetech_pim.services import evidence, media
from cetech_pim.services.ai.settings import OPENAI, load_settings, may_start_runs

CHECK_IN = "PIM Check In"
SWITCH = "voice_notes"
WRITING, WRITTEN, FAILED = "Writing", "Written", "Could not write"
MOST_SECONDS = 120
MOST_BYTES = 3 * 1024 * 1024
MOST_WORDS = 4000  # characters
FILE_TYPES = ("webm", "ogg", "mp4", "m4a", "mp3", "wav")


def switched_on():
	return bool(cint(frappe.db.get_single_value("PIM Settings", SWITCH)))


def can_write_down():
	settings = load_settings()
	return settings.enabled and settings.provider == OPENAI and may_start_runs()


def for_page(doc):
	"""What `check_in.state` adds while the switch is on. Nothing while it is off."""
	if not switched_on():
		return {}
	return {
		"voice": {
			"url": doc.voice_url or "",
			"state": doc.voice_state or "",
			"message": doc.voice_message or "",
			"words": doc.voice_words or "",
			"most_seconds": MOST_SECONDS,
			"writes": can_write_down(),
		}
	}


@frappe.whitelist(methods=["POST"])
def add(check_in, file, seconds=0):
	"""Keep a recording. The page uploads it as an attachment of the check-in first."""
	doc = _open(check_in)
	row = frappe.db.get_value(
		"File",
		{"name": cstr(file), "attached_to_doctype": CHECK_IN, "attached_to_name": doc.name},
		["file_name", "file_url", "file_size"],
		as_dict=True,
	)
	if not row:
		frappe.throw(_("The recording was not uploaded. Record it again."), frappe.ValidationError)
	if file_type(row.file_name) not in FILE_TYPES:
		frappe.throw(_("Choose a sound recording: M4A, MP3, WAV, WebM or OGG."), frappe.ValidationError)
	if cint(row.file_size) > MOST_BYTES:
		frappe.throw(
			_("The recording is too long. Keep it under {0} minutes.").format(MOST_SECONDS // 60),
			frappe.ValidationError,
		)
	if doc.voice_url != row.file_url:
		_remove_recording(doc)
	_set(
		doc.name,
		voice_url=row.file_url,
		voice_seconds=min(max(cint(seconds), 1), MOST_SECONDS),
		voice_state="",
		voice_message="",
		voice_words="",
	)
	return write_down(doc.name) if can_write_down() else _state(doc.name)


@frappe.whitelist(methods=["POST"])
def write_down(check_in):
	"""Have the words written down, in the background."""
	from cetech_pim.services.ai.proposals import start_voice_note

	doc = _open(check_in)
	if doc.voice_url and doc.voice_state != WRITING:
		_set(doc.name, voice_state=WRITING, voice_message="")
		start_voice_note(doc.name)
	return _state(doc.name)


@frappe.whitelist(methods=["POST"])
def save_words(check_in, words):
	"""The words as a person typed or corrected them."""
	doc = _open(check_in)
	_set(doc.name, voice_words=cstr(words).strip()[:MOST_WORDS])
	return _state(doc.name)


@frappe.whitelist(methods=["POST"])
def remove(check_in):
	doc = _open(check_in)
	_remove_recording(doc)
	_set(doc.name, voice_url="", voice_seconds=0, voice_state="", voice_message="", voice_words="")
	return _state(doc.name)


def keep_on_product(doc, product):
	"""The product is made: its evidence gets the words. The caller saves the check-in."""
	if not doc.voice_words:
		return
	evidence.add_evidence(product, "note", text=doc.voice_words, source=words_source())
	_remove_recording(doc)
	doc.voice_url = ""


def words_source():
	"""The source of that note, by which the source text knows what was said (`source_text.py`)."""
	return _("Said at check-in")


# ---------------------------------------------------------------- called by the run


def take_words(check_in, recording, words):
	"""The words the provider wrote down, unless the note was replaced or typed meanwhile."""
	doc = frappe.get_doc(CHECK_IN, check_in)
	if doc.voice_url != recording:
		return
	words = cstr(words).strip()[:MOST_WORDS]
	if not words and not doc.voice_words:
		return failed(check_in, _("No words were heard in it. Record it again, or type them."))
	doc.voice_words = doc.voice_words or words
	_set(doc.name, voice_state=WRITTEN, voice_message="", voice_words=doc.voice_words)
	if doc.product_model and media.product_is_open(doc.product_model):
		# The product was made while the words were being written down.
		keep_on_product(doc, doc.product_model)
		_set(doc.name, voice_url=doc.voice_url)


def waits(check_in, message):
	_set(check_in, voice_message=message)


def failed(check_in, message):
	_set(check_in, voice_state=FAILED, voice_message=message)


# ---------------------------------------------------------------- small helpers


def file_type(name):
	return cstr(name).rpartition(".")[2].lower()


def _open(check_in):
	from cetech_pim.services import check_in as service

	if not switched_on():
		frappe.throw(
			_("Voice notes are switched off. A PIM Manager switches them on in PIM Settings."),
			frappe.ValidationError,
		)
	return service._open(check_in)


def _state(check_in):
	from cetech_pim.services import check_in as service

	return service.state(check_in)


def _set(check_in, **values):
	# Column by column: the photos may be read, and saved, at the same moment.
	frappe.db.set_value(CHECK_IN, check_in, values, update_modified=False)


def _remove_recording(doc):
	if not doc.voice_url:
		return
	for name in frappe.get_all(
		"File",
		filters={"attached_to_doctype": CHECK_IN, "attached_to_name": doc.name, "file_url": doc.voice_url},
		pluck="name",
	):
		frappe.delete_doc("File", name, ignore_permissions=True)
