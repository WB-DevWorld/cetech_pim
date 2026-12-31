# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Write-up runs: one product from its page, or many from the product list, in the background.

A run is one start. It is logged as a PIM AI Run: the prompt and its version, what staff added to
it (a prompt from the library and a sentence of their own, D72), the provider and model, who
started it and when, and for each product the tokens, the cost and what came of it.
Before each product the spending limits are checked and the most the call can cost is held on
the run (`settings.hold_for_call`); a run stops cleanly, and says so, before a limit would be
passed. What a provider answers is checked here and kept as a PIM AI Proposal. Nothing is
written to the product: that happens only when a person accepts a value (`decisions.py`).

Other kinds of run go the same way and keep their answer elsewhere: the reading of check-in photos,
a voice note, the reading of a product's pictures and papers, the words for a place, and a picture
refined by AI (D78), whose result waits as a copy beside its photo (`refined_pictures.py`).

Checks on the answer:
- a value names the evidence it came from, by the labels the request gave; a value that names
  none, or only labels that were not sent, is not proposed and becomes a question;
- a text goes to a text field asked for; a specification only to one of the family's own, with a
  value that fits it (a number, a unit it allows, one of its choices); a Google category only one
  from the short list the request offered;
- the PIM marks values for a specialist itself as well (`risk.py`), and a text marked in one
  language marks the same text in the other;
- a text whose box on the product is plain (a title, a short description, the search text) is
  kept without HTML tags; only a long description, whose box is a text editor, keeps them.
"""

import html
import re

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt, getdate, now_datetime

from cetech_pim.pim.doctype.pim_ai_run.pim_ai_run import WRITER_FLAG
from cetech_pim.services import evidence as evidence_service
from cetech_pim.services import voice_notes
from cetech_pim.services.ai import (
	caller,
	key_check,
	local_words,
	photos,
	prompts,
	reading,
	refining,
	risk,
	voice,
	waiting,
)
from cetech_pim.services.ai.settings import (
	MAX_INPUT_TOKENS,
	LimitReached,
	SwitchedOff,
	cost_of,
	hold_for_call,
	load_settings,
	release_hold,
	require_may_start_runs,
)
from cetech_pim.services.attributes import SELECT_TYPES, format_number
from cetech_pim.services.content import plain_text
from cetech_pim.services.locales import primary_locale
from cetech_pim.services.number_reader import is_unclear, may_be_below_zero, understood
from cetech_pim.services.same_moment import back_to

RUN = "PIM AI Run"
PROPOSAL = "PIM AI Proposal"
RUN_JOB = "cetech_pim.services.ai.proposals.run_write_ups"
JOB_SECONDS = 4 * 60 * 60
MOST_PRODUCTS = 100
MOST_QUESTIONS = 40
GOOGLE = "google_category"
SPEC = "spec"

FIELD_LABELS = {
	"title": "Title (English)",
	"short_description": "Short description (English)",
	"long_description": "Long description (English)",
	"seo_title": "Search title (English)",
	"meta_description": "Search description (English)",
	"title_fr": "Title (French)",
	"short_description_fr": "Short description (French)",
	"long_description_fr": "Long description (French)",
	GOOGLE: "Google category",
}
# Where an accepted text goes on PIM Localized Content.
CONTENT_FIELDS = {
	"title": "title",
	"short_description": "short_description",
	"long_description": "long_description",
	"seo_title": "seo_title",
	"meta_description": "meta_description",
	"title_fr": "title",
	"short_description_fr": "short_description",
	"long_description_fr": "long_description",
}
# The long description's box on the product is a text editor, so it keeps its paragraphs and
# lists. Every other text box is plain: a tag in it would show as code.
RICH_TARGETS = frozenset({"long_description", "long_description_fr"})
PLAIN_TARGETS = frozenset(CONTENT_FIELDS) - RICH_TARGETS
# The same text in the other language: a mark for a specialist on one is a mark on both.
OTHER_LANGUAGE = {
	"title": "title_fr",
	"short_description": "short_description_fr",
	"long_description": "long_description_fr",
	"title_fr": "title",
	"short_description_fr": "short_description",
	"long_description_fr": "long_description",
}
# What a question is about, when the provider names a part of the product the PIM has a box for.
# Anything else is filed under "Other": a provider's own word is not shown as a label.
QUESTION_LABELS = {
	"brand": "Brand",
	"manufacturer_model": "Manufacturer model",
	"model": "Manufacturer model",
	"model_number": "Manufacturer model",
	"primary_image": "Main picture",
	"main_picture": "Main picture",
	"main_image": "Main picture",
	"image": "Pictures",
	"images": "Pictures",
	"picture": "Pictures",
	"pictures": "Pictures",
	"photo": "Pictures",
	"photos": "Pictures",
	"category": "Category",
	"primary_category": "Category",
	"family": "Family",
	"product_family": "Family",
	"product_name": "Product name",
	"name": "Product name",
	"specification": "Specifications",
	"specifications": "Specifications",
	"attributes": "Specifications",
	"variants": "Items",
	"items": "Items",
	"document": "Documents",
	"documents": "Documents",
	"manual": "Documents",
	"datasheet": "Documents",
}


def field_label(target):
	return _(FIELD_LABELS.get(target, target))


def plain_of(text):
	"""A text without HTML tags, for a box that is plain: what a person reads, not the code."""
	text = cstr(text)
	if "<" not in text and "&" not in text:
		return text.strip()
	text = re.sub(r"(?i)<\s*(br|/p|/li|/h\d|/div)\s*/?>", "\n", text)
	text = re.sub(r"(?i)<\s*li\b[^>]*>", "\n- ", text)
	lines = [html.unescape(plain_text(line)) for line in text.split("\n")]
	return "\n".join(line for line in lines if line).strip()


def question_label(target, attributes=None):
	"""What a question is about, in the PIM's own words."""
	target = cstr(target).strip()
	if not target:
		return _("The product")
	if target in FIELD_LABELS:
		return field_label(target)
	attributes = attributes or {}
	if target in attributes:
		return attributes[target]["name"]
	key = re.sub(r"[\s-]+", "_", target.lower())
	for attribute in attributes.values():
		if re.sub(r"[\s-]+", "_", cstr(attribute["name"]).lower()) == key:
			return attribute["name"]
	if key in QUESTION_LABELS:
		return _(QUESTION_LABELS[key])
	return _("Other")


def mark_both_languages(values):
	"""A text marked for a specialist in one language marks the same text in the other."""
	by_target = {value["target"]: value for value in values}
	for value in values:
		other = by_target.get(OTHER_LANGUAGE.get(value["target"]))
		if other and other.get("risk") and not value.get("risk"):
			value["risk"] = other["risk"]
	return values


def locale_for(target):
	if target.endswith("_fr"):
		return prompts.FRENCH
	if target in CONTENT_FIELDS:
		return primary_locale()
	return ""


# ---------------------------------------------------------------- starting a run


@frappe.whitelist()
def start_write_up(product, prompt=None, extra_instructions=None):
	"""Write a proposal for one product, from its page.

	``prompt`` is a prompt from the library kept for writing and ``extra_instructions`` a sentence
	the person typed; both are added after the fixed rules (`prompts.staff_part`). Without them
	the request is what it always was.
	"""
	return start_run([product], prompt, extra_instructions)


@frappe.whitelist()
def start_write_ups(products, prompt=None, extra_instructions=None):
	"""Write proposals for the products ticked in the product list."""
	names = frappe.parse_json(products) if isinstance(products, str) else products
	return start_run(list(names or []), prompt, extra_instructions)


@frappe.whitelist()
def write_up_state(product=None):
	"""Asked before the question to write: are write-ups switched on, and what is ticked.

	While they are off, the screen says so instead of asking a question whose Yes the server
	would refuse.
	"""
	require_may_start_runs()
	switched_on = bool(load_settings().enabled)
	result = {"switched_on": switched_on, "message": "" if switched_on else switched_off_message()}
	if product:
		evidence_service.require_product(product)
		result["chosen"] = len(evidence_service.chosen_evidence(product))
	return result


def switched_off_message():
	return _(
		"Write-ups by AI are switched off. A PIM Manager switches them on in AI Settings (Write-ups by AI > AI Settings), once the key and the limits are filled in."
	)


def start_run(products, prompt=None, extra_instructions=None):
	require_may_start_runs()
	settings = load_settings()
	if not settings.enabled:
		frappe.throw(switched_off_message(), frappe.ValidationError)
	staff = staff_for(prompts.WRITE_UP, prompt, extra_instructions)
	names = []
	for name in products:
		if name and name not in names:
			names.append(cstr(name))
	if not names:
		frappe.throw(_("Tick the products to write proposals for."), frappe.ValidationError)
	if len(names) > MOST_PRODUCTS:
		frappe.throw(
			_("At most {0} products can be written in one run; {1} were ticked.").format(
				MOST_PRODUCTS, len(names)
			),
			frappe.ValidationError,
		)
	rows, left_out = [], []
	for name in names:
		if not frappe.db.exists("PIM Product Model", name) or not frappe.has_permission(
			"PIM Product Model", "read", doc=name
		):
			left_out.append(
				{
					"product": name,
					"reason": _(
						"This product is not there, or your login may not open it. Untick it, or ask a PIM Manager."
					),
				}
			)
			continue
		if not evidence_service.chosen_evidence(name):
			left_out.append(
				{
					"product": name,
					"reason": _(
						"No evidence is ticked for write-ups. Add it under Write-up > Evidence on the product."
					),
				}
			)
			continue
		rows.append({"product_model": name, "status": "Waiting"})
	if not rows:
		if len(names) == 1:
			frappe.throw(left_out[0]["reason"], frappe.ValidationError)
		frappe.throw(
			_(
				"None of the ticked products has evidence ticked for write-ups. Add evidence under Write-up > Evidence on each product first."
			),
			frappe.ValidationError,
		)
	for item in left_out:
		if frappe.db.exists("PIM Product Model", item["product"]):
			rows.append({"product_model": item["product"], "status": "Left out", "message": item["reason"]})
	run = _start(prompts.WRITE_UP, rows, settings, staff)
	waiting = sum(1 for row in rows if row["status"] == "Waiting")
	return {"run": run, "products": waiting, "left_out": left_out}


def start_photo_reading(check_in, prompt=None, extra_instructions=None):
	"""Read the photos of one check-in (`check_in.read`), as a run with its own cost and log."""
	return _start_other(
		photos.READING, {"check_in": check_in}, prompt=prompt, extra_instructions=extra_instructions
	)


def start_voice_note(check_in):
	"""Write down the voice note of one check-in (`voice_notes.write_down`)."""
	return _start_other(voice.VOICE_NOTE, {"check_in": check_in})


def start_source_reading(product, evidence, prompt=None, extra_instructions=None):
	"""Read pictures and documents of one product word for word (`source_text.read`).

	One run with a line, and so a call, for each: one that fails does not cost the others.
	"""
	return _start_other(
		reading.SOURCE_READING,
		*({"product_model": product, "evidence": name} for name in evidence),
		prompt=prompt,
		extra_instructions=extra_instructions,
	)


def start_local_words(texts, prompt=None, extra_instructions=None):
	"""Suggest words for a place, for one product or several, as one run with its own cost and log."""
	products = dict(
		frappe.get_all(
			"PIM Local Text", filters={"name": ["in", texts]}, fields=["name", "product_model"], as_list=True
		)
	)
	return _start_other(
		local_words.LOCAL_WORDS,
		*({"local_text": text, "product_model": products[text]} for text in texts),
		prompt=prompt,
		extra_instructions=extra_instructions,
	)


def start_picture_refining(product, pictures, prompt=None, extra_instructions=None):
	"""Refine pictures of one product (`refined_pictures.start`), each as its own line and call.

	``pictures`` are the placements of the pictures on the product (PIM Product Media).
	"""
	return _start_other(
		refining.PICTURE_REFINING,
		*({"product_model": product, "product_media": name} for name in pictures),
		prompt=prompt,
		extra_instructions=extra_instructions,
	)


def _start_other(prompt_name, *rows, prompt=None, extra_instructions=None):
	require_may_start_runs()
	settings = load_settings()
	if not settings.enabled:
		frappe.throw(switched_off_message(), frappe.ValidationError)
	staff = staff_for(prompt_name, prompt, extra_instructions)
	return _start(prompt_name, [{**row, "status": "Waiting"} for row in rows], settings, staff)


def staff_for(prompt_name, prompt=None, extra_instructions=None):
	"""What staff added to this kind of work, checked before anything is started (D72).

	Work that takes nothing from staff, such as the key check and a voice note, gets an empty part.
	"""
	use = prompts.USE_OF.get(prompt_name)
	if not use:
		return prompts.StaffPart()
	staff = prompts.staff_part(use, prompt, extra_instructions)
	if staff.amounts_removed:
		frappe.msgprint(
			_("An amount of money in what was added has been taken out. The AI is never given one."),
			indicator="orange",
			alert=True,
		)
	return staff


def start_key_check():
	"""Send the provider one short question, so that a wrong key, model or an empty account shows."""
	return _start_other(key_check.KEY_CHECK, {})


def _start(prompt_name, rows, settings, staff=None):
	"""Log a run and hand it to the background worker. Returns its name."""
	prompt = prompts.prompt(prompt_name)
	run = frappe.get_doc(
		{
			"doctype": RUN,
			"status": "Waiting",
			"started_by": frappe.session.user,
			"started_on": now_datetime(),
			"prompt_name": prompt.name,
			"prompt_version": prompt.version,
			"provider": settings.provider,
			"model": model_for(prompt_name, settings),
			"product_count": len(rows),
			"products": rows,
			# A copy of what staff added, so that a later change to the prompt does not rewrite this run.
			**(staff.for_run() if staff else {}),
		}
	)
	run.flags[WRITER_FLAG] = True
	run.insert(ignore_permissions=True)
	_commit()
	# The key check is one short question, and the person waits at the button for its answer.
	hand_to_worker(run.name, now=prompt_name == key_check.KEY_CHECK)
	return run.name


def model_for(prompt_name, settings):
	if prompt_name == refining.PICTURE_REFINING:
		return refining.model(settings)
	return voice.model() if prompt_name == voice.VOICE_NOTE else settings.model


def hand_to_worker(run, now=False):
	frappe.enqueue(
		RUN_JOB,
		queue="long",
		timeout=JOB_SECONDS,
		# A test has no worker: it does the work on the spot.
		now=now or bool(frappe.flags.in_test),
		enqueue_after_commit=not (now or frappe.flags.in_test),
		run=run,
	)


# ---------------------------------------------------------------- the background job


def run_write_ups(run):
	"""Do one run, product by product, within the limits. Called by the background worker."""
	doc = frappe.get_doc(RUN, run)
	if doc.status not in ("Waiting", "Running"):
		return
	settings = load_settings()
	doc.status = "Running"
	doc.carry_on_after = None
	doc.message = None
	_save(doc)
	stop_reason = None
	for row in doc.products:
		if row.status != "Waiting":
			continue
		if stop_reason:
			row.status = "Not started"
			row.message = stop_reason
			continue
		try:
			_write_one(doc, row, settings)
		except waiting.ProviderNotReady as not_ready:
			_release(doc)
			waiting.wait(doc, not_ready.reason)
			_save(doc)
			return
		except LimitReached as reached:
			stop_reason = reached.reason
			doc.status = "Stopped at the limit"
			row.status = "Not started"
			row.message = reached.reason
			_release(doc)
		except (SwitchedOff, caller.NoPermit):
			stop_reason = _(
				"Write-ups were switched off during the run, so it stopped here. Once a PIM Manager switches them on again, start the rest again."
			)
			doc.status = "Failed"
			row.status = "Not started"
			row.message = stop_reason
			_release(doc)
		except Exception:
			row.status = "Failed"
			row.message = _(
				"Something went wrong while this proposal was made. Start again; if it happens again, a System Manager reads the Error Log."
			)
			frappe.log_error(title="PIM write-up failed", reference_doctype=RUN, reference_name=doc.name)
			_release(doc)
		_tell_what_waits(row)
		_save(doc)
	if doc.status == "Running":
		doc.status = "Finished"
	doc.finished_on = now_datetime()
	doc.message = _summary(doc, stop_reason)
	_save(doc)
	frappe.publish_realtime(
		"pim_write_up_finished",
		{
			"run": doc.name,
			"status": doc.status,
			"message": doc.message,
			"products": [r.product_model for r in doc.products],
		},
		user=doc.started_by,
		after_commit=True,
	)


def _tell_what_waits(row):
	"""The page of the photos or of the place's words hears of a reading that came to nothing."""
	if row.status in (
		"Photos read",
		"Words suggested",
		"Voice note written down",
		reading.READ,
		refining.REFINED,
	):
		return
	if row.product_media:
		return  # the product's page reads the run itself (`refined_pictures.state`)
	if voice.is_voice_note(row):
		voice_notes.failed(row.check_in, row.message)
	elif row.check_in:
		from cetech_pim.services.check_in import reading_failed

		reading_failed(row.check_in, row.message)
	elif row.local_text:
		from cetech_pim.services.local_text import suggestion_failed

		suggestion_failed(row.local_text, row.message)


def _request_for(doc, row, settings):
	if doc.prompt_name == key_check.KEY_CHECK:
		return key_check.build_request(settings)
	if doc.prompt_name == voice.VOICE_NOTE:
		return voice.build_request(row.check_in)
	if doc.prompt_name == reading.SOURCE_READING:
		# The line holds the one picture or document it reads.
		return reading.build_request(row.product_model, row.evidence, settings)
	if doc.prompt_name == refining.PICTURE_REFINING:
		return refining.build_request(row.product_model, row.product_media, settings)
	if row.check_in:
		return photos.build_request(row.check_in, settings)
	if row.local_text:
		return local_words.build_request(row.local_text, settings)
	return prompts.build_request(row.product_model, settings)


def _write_one(doc, row, settings):
	if not (row.product_model or row.check_in or row.local_text or doc.prompt_name == key_check.KEY_CHECK):
		row.status = "Left out"
		row.message = _("What this run was about was deleted before the AI could answer.")
		return
	request = _request_for(doc, row, settings)
	# What staff added goes after the fixed rules, from the run's own copy. Nothing added: nothing changes.
	prompts.with_staff_words(request, doc.prompt_text, doc.extra_instructions)
	row.evidence = ",".join(request.sent)
	notes = [_("{0} was left out: {1}").format(name, _(why)) for name, why in request.left_out]
	if request.amounts_removed:
		notes.append(
			_("1 money amount was taken out of the evidence before it was sent.")
			if request.amounts_removed == 1
			else _("{0} money amounts were taken out of the evidence before they were sent.").format(
				request.amounts_removed
			)
		)
	if not request.sent:
		row.status = "Left out"
		row.message = " ".join(notes) or _(
			"None of the ticked evidence could be sent. Tick a picture, a PDF or a text, and start again."
		)
		return
	if request.estimated_input_tokens > MAX_INPUT_TOKENS:
		row.status = "Left out"
		row.message = _(
			"The ticked evidence is too much for one proposal (about {0} tokens; at most {1}). Untick some of it under Write-up > Evidence and start again."
		).format(request.estimated_input_tokens, MAX_INPUT_TOKENS)
		return
	recording = request.recording
	# A voice note and a picture are not priced by the settings' tokens: each says what it can cost.
	priced = recording or request.picture
	permit = hold_for_call(
		doc.name,
		request.estimated_input_tokens,
		settings,
		most_cost=priced.most_cost if priced else None,
	)
	doc.reserved = permit.amount
	_commit()  # what is held is counted by any run that starts meanwhile
	answer = caller.send(permit, request)
	cost = priced.cost(answer) if priced else cost_of(settings, answer.tokens_in, answer.tokens_out)
	row.tokens_in = answer.tokens_in
	row.tokens_out = answer.tokens_out
	row.cost = cost
	row.request_id = cstr(answer.request_id)[:140]
	doc.tokens_in = cint(doc.tokens_in) + answer.tokens_in
	doc.tokens_out = cint(doc.tokens_out) + answer.tokens_out
	doc.cost = flt(doc.cost) + cost
	doc.reserved = 0
	release_hold(doc.name)
	_save(doc)  # the cost is on the log before anything else can go wrong
	if answer.status == caller.REFUSED:
		row.status = "Refused by the provider"
		row.message = answer.message
		return
	if answer.status != caller.OK and answer.later and waiting.may_wait(doc):
		raise waiting.ProviderNotReady(answer.message)
	if answer.status != caller.OK:
		row.status = "Failed"
		row.message = answer.message
		return
	doc.tries = 0  # the provider answers again, so a later wait starts from the shortest
	if doc.prompt_name == key_check.KEY_CHECK:
		row.status = "Key works"
		return
	if recording:
		voice_notes.take_words(row.check_in, request.sent[0], answer.data["text"])
		row.status = "Voice note written down"
		return
	if request.picture:
		from cetech_pim.services.refined_pictures import keep_result

		if not keep_result(doc, row, answer.data):
			row.status = "Failed"
			row.message = _("The provider's answer was not a picture, so nothing was kept. Start again.")
			return
		row.status = refining.REFINED
		return
	if doc.prompt_name == reading.SOURCE_READING:
		from cetech_pim.services.source_text import keep_reading as keep_source_reading

		if not keep_source_reading(row.product_model, request.sent[0], answer.data):
			row.status = "Failed"
			row.message = _("No words could be read on it.")
			return
		row.status = reading.READ
		row.message = " ".join([cstr(answer.data.get("could_not_read")).strip()[:300], *notes]).strip()
		return
	if row.check_in:
		from cetech_pim.services.check_in import keep_reading

		keep_reading(row.check_in, doc.name, answer.data, request.offer.labels)
		row.status = "Photos read"
		row.message = " ".join(notes)
		return
	if row.local_text:
		from cetech_pim.services.local_text import keep_suggestion

		keep_suggestion(row.local_text, answer.data)
		row.status = "Words suggested"
		row.message = " ".join(notes)
		return
	# A proposal is kept whole or not at all; the cost above stays on the log either way.
	frappe.db.savepoint("pim_write_up_proposal")
	try:
		proposal, dropped = make_proposal(row.product_model, doc, answer.data, request.offer)
	except Exception as exc:
		back_to("pim_write_up_proposal", exc)
		raise
	row.status = "Proposal made"
	row.proposal = proposal.name
	if dropped:
		notes.append(
			_("1 value for a specification this family does not have was left out.")
			if dropped == 1
			else _("{0} values for specifications this family does not have were left out.").format(dropped)
		)
	row.message = " ".join(notes)


def _release(doc):
	doc.reserved = 0
	if frappe.db.exists(RUN, doc.name):
		release_hold(doc.name)


def _summary(doc, stop_reason):
	if doc.prompt_name == key_check.KEY_CHECK:
		row = doc.products[0]
		return _("The key and the model work.") if row.status == "Key works" else row.message
	if doc.prompt_name == reading.SOURCE_READING:
		return _reading_summary(doc, stop_reason)
	if doc.prompt_name == refining.PICTURE_REFINING:
		return _refining_summary(doc, stop_reason)
	if len(doc.products) == 1 and (doc.products[0].check_in or doc.products[0].local_text):
		done = {
			"Photos read": _("The photos were read."),
			"Words suggested": _("Words were suggested."),
			"Voice note written down": _("The voice note was written down."),
		}
		return done.get(doc.products[0].status) or doc.products[0].message
	made = sum(1 for row in doc.products if row.status == "Proposal made")
	other = sum(1 for row in doc.products if row.status in ("Failed", "Refused by the provider"))
	not_started = sum(1 for row in doc.products if row.status == "Not started")
	lines = [
		_("1 proposal was made.") if made == 1 else _("{0} proposals were made.").format(made),
	]
	if other:
		lines.append(
			_("1 product got no proposal; its line says why.")
			if other == 1
			else _("{0} products got no proposal; their lines say why.").format(other)
		)
	if not_started:
		lines.append(
			_("1 product was not started.")
			if not_started == 1
			else _("{0} products were not started.").format(not_started)
		)
	if stop_reason:
		lines.append(stop_reason)
	return " ".join(lines)


def _reading_summary(doc, stop_reason):
	read = sum(1 for row in doc.products if row.status == reading.READ)
	lines = [
		_("1 picture or paper was read.")
		if read == 1
		else _("{0} pictures and papers were read.").format(read)
	]
	if read:
		lines.append(_("Its words are kept as a note.") if read == 1 else _("Their words are kept as notes."))
	if read < len(doc.products):
		lines.append(
			_("1 could not be read:")
			if len(doc.products) - read == 1
			else _("{0} could not be read:").format(len(doc.products) - read)
		)
		lines += list(dict.fromkeys(cstr(row.message) for row in doc.products if row.status != reading.READ))
	if stop_reason and stop_reason not in lines:
		lines.append(stop_reason)
	return " ".join(line for line in lines if line)


def _refining_summary(doc, stop_reason):
	refined = sum(1 for row in doc.products if row.status == refining.REFINED)
	lines = [_("1 picture was refined.") if refined == 1 else _("{0} pictures were refined.").format(refined)]
	if refined:
		lines.append(
			_("It waits beside its photo, under Pictures on the product, for a person to keep it or not.")
			if refined == 1
			else _(
				"They wait beside their photos, under Pictures on the product, for a person to keep them or not."
			)
		)
	if refined < len(doc.products):
		lines.append(
			_("1 was not refined:")
			if len(doc.products) - refined == 1
			else _("{0} were not refined:").format(len(doc.products) - refined)
		)
		lines += list(
			dict.fromkeys(cstr(row.message) for row in doc.products if row.status != refining.REFINED)
		)
	if stop_reason and stop_reason not in lines:
		lines.append(stop_reason)
	return " ".join(line for line in lines if line)


def _save(doc):
	doc.flags[WRITER_FLAG] = True
	doc.save(ignore_permissions=True)
	_commit()


def _commit():
	if not frappe.flags.in_test:
		frappe.db.commit()


# ---------------------------------------------------------------- reading the answer


def make_proposal(product, run, data, offer):
	"""Keep the checked answer as a proposal. Writes nothing to the product."""
	values, questions, dropped = [], [], 0
	seen = set()
	for item in _items(data.get("texts")):
		target = cstr(item.get("field")).strip()
		if target not in offer.text_fields or target in seen:
			continue
		value = cstr(item.get("value")).strip()
		if target in PLAIN_TARGETS:
			# A plain box on the product: tags the provider wrote are taken out here.
			value = plain_of(value)
		if not value:
			continue
		names = _evidence_names(item.get("evidence"), offer)
		if not names:
			questions.append(_no_evidence_question(target, field_label(target)))
			continue
		if not target.endswith("_fr") and looks_french(value):
			# Refused: an English value written in French is not offered.
			questions.append(
				{
					"target": target,
					"label": field_label(target),
					"question": _(
						"What should {0} say in English? The provider wrote it in French, so it is not offered."
					).format(field_label(target)),
				}
			)
			continue
		seen.add(target)
		values.append(
			{
				"target": target,
				"label": field_label(target),
				"locale": locale_for(target),
				"proposed_value": value,
				"evidence": ",".join(names),
				"risk": risk.combined(item.get("risk"), risk.text_risk(value)),
				"decision": "Waiting",
			}
		)
	for item in _items(data.get("specifications")):
		code = cstr(item.get("attribute")).strip()
		attribute = offer.attributes.get(code)
		if not attribute:
			dropped += 1
			continue
		if code in seen:
			continue
		value = cstr(item.get("value")).strip()
		unit = cstr(item.get("unit")).strip()
		if not value:
			continue
		names = _evidence_names(item.get("evidence"), offer)
		if not names:
			questions.append(_no_evidence_question(code, attribute["name"]))
			continue
		checked = typed_value(attribute, value, unit)
		if checked.get("error"):
			questions.append(
				{
					"target": code,
					"label": attribute["name"],
					"question": _('The value read for {0}, "{1}", does not fit: {2} What is it?').format(
						attribute["name"], _shown(value, unit), checked["error"]
					),
				}
			)
			continue
		seen.add(code)
		unit = checked.get("unit") or ""
		values.append(
			{
				"target": SPEC,
				"label": attribute["name"],
				"attribute": attribute["attribute"],
				"proposed_value": checked["value"],
				"proposed_unit": unit or None,
				"evidence": ",".join(names),
				"risk": risk.combined(
					item.get("risk"),
					risk.specification_risk(
						attribute["name"], code, unit, unit and frappe.db.get_value("UOM", unit, "symbol")
					)
					or risk.text_risk(choice_labels(attribute, checked["value"])),
				),
				"decision": "Waiting",
			}
		)
	google = data.get("google_category") if isinstance(data.get("google_category"), dict) else {}
	category_id = cstr(google.get("id")).strip()
	if category_id and offer.google:
		names = _evidence_names(google.get("evidence"), offer)
		if category_id not in offer.google:
			questions.append(
				{
					"target": GOOGLE,
					"label": field_label(GOOGLE),
					"question": _(
						"Which Google category is right? The one proposed is not among those the PIM offered."
					),
				}
			)
		elif not names:
			questions.append(_no_evidence_question(GOOGLE, field_label(GOOGLE)))
		else:
			values.append(
				{
					"target": GOOGLE,
					"label": field_label(GOOGLE),
					"proposed_value": category_id,
					"evidence": ",".join(names),
					"risk": "",
					"decision": "Waiting",
				}
			)
	for item in _items(data.get("questions"))[:MOST_QUESTIONS]:
		text = cstr(item.get("question")).strip()
		if not text:
			continue
		target = cstr(item.get("field")).strip()[:140]
		label = question_label(target, offer.attributes)
		if looks_french(text):
			# Flagged, not dropped: the question may still name a real gap in the evidence.
			text = "{0} ({1})".format(
				text, _("Written in French by the provider; questions are asked for in English.")
			)
		questions.append({"target": target, "label": cstr(label)[:140], "question": text[:1000]})
	mark_both_languages(values)
	proposal = frappe.get_doc(
		{
			"doctype": PROPOSAL,
			"product_model": product,
			"status": "Waiting for decisions" if values else "All decided",
			"values_waiting": len(values),
			"started_by": run.started_by,
			"run": run.name,
			"prompt_name": run.prompt_name,
			"prompt_version": run.prompt_version,
			"provider": run.provider,
			"model": run.model,
			"values": values,
			"questions": questions,
		}
	)
	proposal.flags[WRITER_FLAG] = True
	proposal.insert(ignore_permissions=True)
	return proposal, dropped


_FRENCH_WORDS = frozenset(
	"le la les des du de est une un et pour avec cette cet ces quelle quel quels quelles sont dans sur pas que qui "
	"au aux ou il elle ne se son sa ses leur être peut produit appareil tension puissance couleur taille "
	"combien poids longueur largeur vendu fabriqué fabricant marque modèle utilisé".split()
)
_ENGLISH_WORDS = frozenset(
	"the is are what which of and for with this that does do it in on to a an be how many much its was "
	"by from has have made used product".split()
)
_ACCENTS = "àâçéèêëîïôûùüÿœ"


def looks_french(text):
	"""True when a text reads as French rather than English (common words, accents, a space before ? or :)."""
	text = cstr(text).lower()
	words = re.findall(rf"[a-z{_ACCENTS}]+", text)
	french = sum(1 for word in words if word in _FRENCH_WORDS)
	english = sum(1 for word in words if word in _ENGLISH_WORDS)
	french += min(3, sum(1 for letter in text if letter in _ACCENTS))
	if re.search(r"\w \?|\w :", text):
		french += 1
	return french >= 3 and french > english * 2


def _items(value):
	return [item for item in value if isinstance(item, dict)] if isinstance(value, list) else []


def _evidence_names(labels, offer):
	names = []
	for label in labels if isinstance(labels, list) else []:
		name = offer.labels.get(cstr(label).strip().strip("[]").upper())
		if name and name not in names:
			names.append(name)
	return names


def _no_evidence_question(target, label):
	return {
		"target": target,
		"label": label,
		"question": _(
			"What should {0} be? A value was written for it without naming its evidence, so it is not offered."
		).format(label),
	}


def _shown(value, unit):
	return f"{value} {unit}".strip()


# ---------------------------------------------------------------- values of specifications


# Between several choices of one specification, as in a sheet.
CHOICE_SEPARATOR = ";"


def choice_labels(attribute, value):
	"""The words staff know for the codes a proposal keeps for a choice; anything else as it is."""
	if attribute.get("data_type") not in SELECT_TYPES:
		return value
	options = attribute.get("options") or {}
	parts = [part.strip() for part in cstr(value).split(CHOICE_SEPARATOR)]
	return f"{CHOICE_SEPARATOR} ".join(
		cstr(options[part]["label"]) if part in options else part for part in parts if part
	)


def typed_value(attribute, value, unit=""):
	"""Check one specification value against what the specification takes.

	Returns {"value", "unit"} as the proposal keeps them, or {"error"}: a sentence for staff.
	"""
	data_type = attribute["data_type"]
	value = cstr(value).strip()
	unit = cstr(unit).strip()
	if data_type in ("Integer", "Decimal", "Measurement"):
		if is_unclear(value):
			return {"error": _("its comma can stand for thousands or for decimals.")}
		found, problem = understood(value)
		if problem:
			return {"error": _("it is not a number.")}
		if found < 0 and not may_be_below_zero(attribute.get("attribute"), _unit_named(unit)):
			return {"error": _("it is below zero, and this detail does not take that.")}
		if data_type == "Integer":
			if found != int(found):
				return {"error": _("it is not a whole number.")}
			return {"value": str(int(found))}
		number = format_number(found)
		if data_type == "Decimal":
			return {"value": number}
		uom = _unit_named(unit)
		if not uom:
			return {"error": _("its unit is missing or not one the PIM knows.")}
		allowed = attribute.get("units") or []
		if allowed and uom not in allowed:
			return {
				"error": _("it is given in {0}, and this specification takes {1}.").format(
					uom, ", ".join(allowed)
				)
			}
		return {"value": number, "unit": uom}
	if data_type == "Boolean":
		word = value.lower()
		if word in ("yes", "true", "1", "oui"):
			return {"value": "Yes"}
		if word in ("no", "false", "0", "non"):
			return {"value": "No"}
		return {"error": _("it is not yes or no.")}
	if data_type == "Date":
		try:
			return {"value": str(getdate(value))}
		except Exception:
			return {"error": _("it is not a date.")}
	if data_type in SELECT_TYPES:
		options = attribute.get("options") or {}
		codes = {
			word.lower(): code for code, option in options.items() for word in (cstr(option["label"]), code)
		}
		parts = value.split(CHOICE_SEPARATOR) if data_type == "Multi Select" else [value]
		found = [codes.get(part.strip().lower()) for part in parts if part.strip()]
		if not found or None in found:
			return {"error": _("it is not one of the choices.")}
		return {"value": f"{CHOICE_SEPARATOR} ".join(dict.fromkeys(found))}
	if data_type == "URL":
		if not value.lower().startswith(("http://", "https://")):
			return {"error": _("it is not a web address in full.")}
		return {"value": value}
	if data_type == "Text" and len(value) > 140:
		return {"error": _("it is longer than 140 characters.")}
	return {"value": value}


def _unit_named(unit):
	if not unit:
		return None
	if frappe.db.exists("UOM", unit):
		return frappe.db.get_value("UOM", unit, "name")
	return frappe.db.get_value("UOM", {"symbol": unit}, "name")
