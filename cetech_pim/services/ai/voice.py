# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Writing down the voice note of a check-in (D47), with OpenAI's transcription.

A run like the others: within the limits, logged with its cost, and it waits when the provider is
busy. It is priced by the minute, not by the token. How long a recording really is is known only
from the answer, so the most it could last for its size is held before it is sent.

What leaves the site: the recording and one sentence on what it is about.
"""

import mimetypes
from dataclasses import dataclass

import frappe
from frappe.utils import cint, cstr, flt

from cetech_pim.services.ai import prompts

VOICE_NOTE = "voice_note"
VOICE_NOTE_VERSION = "2026-12-23.1"
MODEL = "gpt-transcribe"
PRICE = 0.0045  # US$ a minute, on OpenAI's page for the model, read on 23 Dec 2026
FEWEST_BYTES_A_SECOND = 750  # 6 kbit/s, the least a phone or browser records speech with

ABOUT = "A worker in a warehouse says what goods have arrived: name, brand, size, colour, how many, what is in the box."

prompts.PROMPTS[VOICE_NOTE] = prompts.Prompt(VOICE_NOTE, VOICE_NOTE_VERSION, ABOUT, {})
prompts.TITLES[VOICE_NOTE] = "Voice notes"


@dataclass(frozen=True)
class Recording:
	filename: str
	content: bytes
	media_type: str
	model: str
	price: float
	seconds: int  # as the page counted them

	@property
	def most_cost(self):
		return max(self.seconds, len(self.content) / FEWEST_BYTES_A_SECOND) / 60 * self.price

	def cost(self, answer):
		"""What it cost: by the length the provider names, or else the page's."""
		return (answer.seconds or self.seconds) / 60 * self.price if answer.data is not None else 0.0


def model():
	return cstr(frappe.db.get_single_value("PIM Settings", "voice_model")).strip() or MODEL


def is_voice_note(row):
	"""True where a run's line is about the voice note of a check-in, not about its photos."""
	return bool(row.check_in) and frappe.db.get_value("PIM AI Run", row.parent, "prompt_name") == VOICE_NOTE


def build_request(check_in):
	from cetech_pim.services.voice_notes import file_type

	doc = frappe.get_doc("PIM Check In", check_in)
	file = doc.voice_url and frappe.db.get_value(
		"File",
		{"attached_to_doctype": doc.doctype, "attached_to_name": doc.name, "file_url": doc.voice_url},
	)
	request = prompts.Request(
		prompt=prompts.prompt(VOICE_NOTE),
		parts=[],
		max_output_tokens=0,
		estimated_input_tokens=0,
		offer=prompts.Offer(text_fields=(), attributes={}, google={}, labels={}, french=False),
	)
	if not file:
		request.left_out.append(("Voice note", "It was removed."))
		return request
	kind = file_type(doc.voice_url)
	content = frappe.get_doc("File", file).get_content()
	request.recording = Recording(
		filename=f"note.{kind}",
		content=content.encode("latin-1") if isinstance(content, str) else content,
		media_type=mimetypes.guess_type(f"note.{kind}")[0] or "application/octet-stream",
		model=model(),
		price=flt(frappe.db.get_single_value("PIM Settings", "voice_price")) or PRICE,
		seconds=max(cint(doc.voice_seconds), 1),
	)
	request.sent.append(doc.voice_url)
	return request
