# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The one module of the PIM that makes an outside call: to Anthropic or to OpenAI.

`tests/test_app.py` allows `requests` here and nowhere else in the app. A call goes out only
- while PIM AI Settings is switched on, and
- with a permit from `settings.hold_for_call`, which has checked the spending limits and held the
  most the call can cost on the run's log. A permit is good for one call.

What is sent is the request `prompts.build_request` made: the prompt, the answer's shape, a few
words of context, and the chosen evidence. The key is read from its encrypted field for the call
and is never written to a log, a message or the run.

Both providers are called with plain HTTP and their own structured output, not an SDK (lane 4
brief). Read on 28 Nov 2026:
- Anthropic, Messages API: POST https://api.anthropic.com/v1/messages, headers `x-api-key` and
  `anthropic-version: 2026-10-21` (no temperature, top_p or top_k on that version); the answer's
  shape in `output_config.format` ({"type": "json_schema", "schema": ...}), effort in
  `output_config.effort`; pictures as base64 `image` blocks, PDFs as base64 `document` blocks;
  `stop_reason` "refusal" or "max_tokens" mean no usable answer; usage in `usage.input_tokens`,
  `cache_creation_input_tokens`, `cache_read_input_tokens`, `output_tokens`; errors as
  {"type": "error", "error": {"type", "message"}}, 429 and 529 and 5xx worth trying again.
- OpenAI, Responses API: POST https://api.openai.com/v1/responses, `Authorization: Bearer`; the
  shape in `text.format` ({"type": "json_schema", "name", "schema", "strict": true}); `store`
  false; `reasoning.effort`; pictures as `input_image` with a data address, PDFs as `input_file`
  with `file_data`; `status` "incomplete" (with `incomplete_details.reason`) or a content part of
  type "refusal" mean no usable answer; usage in `usage.input_tokens` and `output_tokens`; errors
  as {"error": {"message", "type", "code"}}.
- OpenAI, transcription of a recording (read on 23 Dec 2026): POST
  https://api.openai.com/v1/audio/transcriptions as a form with `file` (up to 25 MB; mp3, mp4,
  m4a, ogg, wav, webm), `model` and `prompt`; the answer is {"text", "usage"}, where usage may be
  {"type": "duration", "seconds"}. Anthropic takes no recordings.
- OpenAI, editing a picture with a text instruction (D78; read on 26 Dec 2026 in OpenAI's API
  reference, through Context7): POST https://api.openai.com/v1/images/edits as JSON with `images`
  (one to sixteen of {"image_url"}, each a web address or a base64 data address of at most
  20,971,520 characters), `prompt` (up to 32,000 characters), `model` (`gpt-image-2.6-sunburst`
  for fine detail, the default there, or `gpt-image-2.6-flare`), `n`, `size` (`auto`, `1024x1024`,
  `1536x1024`, `1024x1536`) and `quality` (`low`, `medium`, `high`, and more). `input_fidelity` is
  to be left out for these models. The answer is {"data": [{"b64_json"}], "usage": {"input_tokens",
  "output_tokens", ...}}, a PNG unless `output_format` asks for another kind. The same address also
  takes a form with the file; JSON is used because it needs nothing new of `_post`. What a refusal
  by its safety system looks like was not on the pages read: an answer 400 whose code or words
  name moderation or safety is taken for one (`read_openai_picture`). Anthropic edits no pictures.

A picture is sent through `PICTURE_EDITORS`: one small function for each provider that can edit
one. Another provider is added by writing its function and naming it there; nothing else changes.
"""

import json
import time
from dataclasses import dataclass

import frappe
import requests
from frappe import _

from cetech_pim.services.ai.settings import ANTHROPIC, OPENAI, Permit, SwitchedOff, load_settings, read_key

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
ANTHROPIC_VERSION = "2026-10-21"
OPENAI_URL = "https://api.openai.com/v1/responses"
OPENAI_VOICE_URL = "https://api.openai.com/v1/audio/transcriptions"
OPENAI_PICTURE_URL = "https://api.openai.com/v1/images/edits"
EFFORT = "low"
TIMEOUT = (10, 180)  # seconds to connect, seconds to wait for the answer
TRIES = 3
RETRY_STATUSES = frozenset({408, 409, 429, 500, 502, 503, 504, 529})
LONGEST_MESSAGE = 300

OK = "ok"
REFUSED = "refused"
INCOMPLETE = "incomplete"
BAD_ANSWER = "bad_answer"
ERROR = "error"


@dataclass
class Answer:
	status: str
	data: dict = None
	tokens_in: int = 0
	tokens_out: int = 0
	seconds: float = 0  # how long a recording was, where the provider says so
	request_id: str = ""
	message: str = ""
	# True where the request itself is fine and the provider may take it later: it is busy, cannot
	# be reached, or the account there is out of credit. The run then waits (`waiting.py`).
	later: bool = False


class NoPermit(Exception):
	pass


def send(permit, request):
	"""Send one request to the provider named in the settings and read its answer.

	Raises NoPermit without a fresh permit and SwitchedOff when write-ups are off. Every other
	outcome, the provider's errors included, comes back as an Answer.
	"""
	if not isinstance(permit, Permit) or permit.used:
		raise NoPermit()
	settings = load_settings()
	if not settings.enabled:
		raise SwitchedOff()
	permit.used = True
	key = read_key()
	if not key:
		return Answer(ERROR, message=_("No key is entered in AI Settings. A PIM Manager enters it there."))
	files = {}
	if request.recording:
		if settings.provider != OPENAI:
			return Answer(
				ERROR,
				message=_("Only OpenAI writes down voice notes, and AI Settings names another provider."),
			)
		sound = request.recording
		url, headers = OPENAI_VOICE_URL, {"Authorization": f"Bearer {key}"}
		body = {"model": sound.model, "prompt": request.prompt.system}
		files = {"files": {"file": (sound.filename, sound.content, sound.media_type)}}
		reader = read_transcription
	elif request.picture:
		edit = PICTURE_EDITORS.get(settings.provider)
		if not edit:
			return Answer(
				ERROR,
				message=_(
					"{0} edits no pictures. A PIM Manager chooses another provider in AI Settings, or unticks Refine Pictures with AI there."
				).format(settings.provider),
			)
		url, headers, body, reader = edit(key, request)
	elif settings.provider == ANTHROPIC:
		url, headers, body = ANTHROPIC_URL, anthropic_headers(key), anthropic_body(settings.model, request)
		reader = read_anthropic
	elif settings.provider == OPENAI:
		url, headers, body = OPENAI_URL, openai_headers(key), openai_body(settings.model, request)
		reader = read_openai
	else:
		return Answer(
			ERROR,
			message=_(
				"The provider in AI Settings is neither Anthropic nor OpenAI. A PIM Manager chooses one of the two there."
			),
		)
	response = None
	later = True
	for attempt in range(TRIES):
		try:
			response = _post(url, headers, body, TIMEOUT, **files)
		except requests.exceptions.Timeout:
			response = None
			reason = _("The provider did not answer in time. Start again later.")
		except requests.exceptions.SSLError:
			# The provider's certificate could not be checked, most often because something between
			# the site and the internet (an antivirus, a company proxy) reads web traffic and signs
			# it again. Certificate checks stay on: the key must never go to a stand-in.
			response = None
			later = False
			reason = _(
				"The connection to the provider could not be trusted: its certificate could not be checked. Something between this site and the internet, such as an antivirus or a proxy, may be reading web traffic. Nothing was sent. Ask whoever looks after the site; the check stays on."
			)
			break
		except requests.exceptions.RequestException:
			response = None
			reason = _(
				"The provider could not be reached. Start again later; if it goes on, ask whoever looks after the site whether it can reach the internet."
			)
		if response is not None and response.status_code not in RETRY_STATUSES:
			break
		if response is not None and _is_spending_cap(response):
			break
		if attempt < TRIES - 1:
			_sleep(_wait_seconds(response, attempt))
	if response is None:
		return Answer(ERROR, message=reason, later=later)
	answer = reader(response)
	answer.later = response.status_code in RETRY_STATUSES
	answer.message = _redact(answer.message, key)
	return answer


def anthropic_headers(key):
	return {"x-api-key": key, "anthropic-version": ANTHROPIC_VERSION, "content-type": "application/json"}


def openai_headers(key):
	return {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}


def anthropic_body(model, request):
	content = []
	for part in request.parts:
		if part["type"] == "text":
			content.append({"type": "text", "text": part["text"]})
		elif part["type"] == "image":
			content.append(
				{
					"type": "image",
					"source": {"type": "base64", "media_type": part["media_type"], "data": part["data"]},
				}
			)
		elif part["type"] == "pdf":
			content.append(
				{
					"type": "document",
					"source": {"type": "base64", "media_type": "application/pdf", "data": part["data"]},
				}
			)
	return {
		"model": model,
		"max_tokens": request.max_output_tokens,
		"system": request.prompt.system,
		"messages": [{"role": "user", "content": content}],
		"output_config": {
			"effort": EFFORT,
			"format": {"type": "json_schema", "schema": request.prompt.schema},
		},
	}


def openai_body(model, request):
	content = []
	for part in request.parts:
		if part["type"] == "text":
			content.append({"type": "input_text", "text": part["text"]})
		elif part["type"] == "image":
			content.append(
				{
					"type": "input_image",
					"image_url": f"data:{part['media_type']};base64,{part['data']}",
					"detail": "high",
				}
			)
		elif part["type"] == "pdf":
			content.append(
				{
					"type": "input_file",
					"filename": part["filename"],
					"file_data": f"data:application/pdf;base64,{part['data']}",
				}
			)
	return {
		"model": model,
		"instructions": request.prompt.system,
		"input": [{"role": "user", "content": content}],
		"max_output_tokens": request.max_output_tokens,
		"reasoning": {"effort": EFFORT},
		"store": False,
		"text": {
			"format": {
				"type": "json_schema",
				"name": request.prompt.name,
				"schema": request.prompt.schema,
				"strict": True,
			}
		},
	}


def openai_picture(key, request):
	"""How OpenAI is asked to edit one picture: the address, the headers, the body, and who reads the answer.

	The prompt is the fixed rules with what staff added after them (`refining.py`). One picture goes
	in and one comes back.
	"""
	picture = request.picture
	body = {
		"model": picture.model,
		"prompt": request.prompt.system,
		"images": [{"image_url": f"data:{picture.media_type};base64,{picture.data}"}],
		"n": 1,
		"size": picture.size,
		"quality": picture.quality,
	}
	return OPENAI_PICTURE_URL, openai_headers(key), body, read_openai_picture


# Who can edit a picture, and how each is asked. Anthropic edits none.
PICTURE_EDITORS = {OPENAI: openai_picture}


def read_openai_picture(response):
	body = _json(response)
	request_id = response.headers.get("x-request-id") or ""
	if response.status_code != 200 or not isinstance(body, dict):
		error = body.get("error") if isinstance(body, dict) else None
		error = error if isinstance(error, dict) else {}
		words = f"{error.get('code') or ''} {error.get('type') or ''} {error.get('message') or ''}".lower()
		if response.status_code == 400 and ("moderation" in words or "safety" in words):
			return Answer(
				REFUSED,
				request_id=request_id,
				message=_(
					"The provider declined to refine this picture. Check that it shows the product only, or choose another prompt, and start again."
				)
				+ _said(error.get("message")),
			)
		if response.status_code == 413:
			return Answer(
				ERROR,
				request_id=request_id,
				message=_(
					"The picture was too large for the provider. Add a smaller copy of it to the product and start again."
				),
			)
		return Answer(ERROR, request_id=request_id, message=_error_text(response, body))
	usage = body.get("usage") if isinstance(body.get("usage"), dict) else {}
	answer = Answer(
		OK,
		tokens_in=int(usage.get("input_tokens") or 0),
		tokens_out=int(usage.get("output_tokens") or 0),
		request_id=request_id,
	)
	pictures = body.get("data") if isinstance(body.get("data"), list) else []
	first = pictures[0] if pictures and isinstance(pictures[0], dict) else {}
	if not isinstance(first.get("b64_json"), str) or not first["b64_json"]:
		answer.status = BAD_ANSWER
		answer.message = _("The provider's answer held no picture, so nothing was kept. Start again.")
		return answer
	answer.data = {"picture": first["b64_json"]}
	return answer


def read_anthropic(response):
	body = _json(response)
	request_id = response.headers.get("request-id") or (body or {}).get("id") or ""
	if response.status_code != 200 or not isinstance(body, dict):
		return Answer(ERROR, request_id=request_id, message=_error_text(response, body))
	usage = body.get("usage") or {}
	tokens_in = sum(
		int(usage.get(name) or 0)
		for name in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
	)
	answer = Answer(
		OK, tokens_in=tokens_in, tokens_out=int(usage.get("output_tokens") or 0), request_id=request_id
	)
	stop = body.get("stop_reason")
	if stop == "refusal":
		details = body.get("stop_details") or {}
		answer.status = REFUSED
		answer.message = _declined(details.get("explanation"))
		return answer
	if stop == "max_tokens":
		answer.status = INCOMPLETE
		answer.message = _(
			"The answer was cut off at the longest answer allowed in AI Settings. Untick some evidence, or a PIM Manager raises Longest Answer there, and start again."
		)
		return answer
	text = next(
		(block.get("text") for block in body.get("content") or [] if block.get("type") == "text"), None
	)
	return _parsed(answer, text)


def read_openai(response):
	body = _json(response)
	request_id = response.headers.get("x-request-id") or (body or {}).get("id") or ""
	if response.status_code != 200 or not isinstance(body, dict):
		return Answer(ERROR, request_id=request_id, message=_error_text(response, body))
	usage = body.get("usage") or {}
	answer = Answer(
		OK,
		tokens_in=int(usage.get("input_tokens") or 0),
		tokens_out=int(usage.get("output_tokens") or 0),
		request_id=request_id,
	)
	status = body.get("status")
	if status == "incomplete":
		reason = (body.get("incomplete_details") or {}).get("reason") or ""
		answer.status = INCOMPLETE
		answer.message = (
			_(
				"The answer was cut off at the longest answer allowed in AI Settings. Untick some evidence, or a PIM Manager raises Longest Answer there, and start again."
			)
			if reason == "max_output_tokens"
			else _("The provider stopped before the answer was complete. Start again.")
		)
		return answer
	if status and status != "completed":
		error = body.get("error") or {}
		answer.status = ERROR
		answer.message = _("The provider could not finish the answer. Start again later.") + _said(
			error.get("message")
		)
		return answer
	text = None
	for item in body.get("output") or []:
		if item.get("type") != "message":
			continue
		for part in item.get("content") or []:
			if part.get("type") == "refusal":
				answer.status = REFUSED
				answer.message = _declined(part.get("refusal"))
				return answer
			if part.get("type") == "output_text" and text is None:
				text = part.get("text")
	return _parsed(answer, text)


def read_transcription(response):
	body = _json(response)
	request_id = response.headers.get("x-request-id") or ""
	if response.status_code != 200 or not isinstance(body, dict) or not isinstance(body.get("text"), str):
		return Answer(ERROR, request_id=request_id, message=_error_text(response, body))
	usage = body.get("usage") or {}
	return Answer(
		OK,
		data={"text": body["text"]},
		tokens_in=int(usage.get("input_tokens") or 0),
		tokens_out=int(usage.get("output_tokens") or 0),
		seconds=float(usage.get("seconds") or 0),
		request_id=request_id,
	)


def _parsed(answer, text):
	try:
		data = json.loads(text or "")
	except (TypeError, ValueError):
		data = None
	if not isinstance(data, dict):
		answer.status = BAD_ANSWER
		answer.message = _(
			"The provider's answer could not be read as a proposal, so nothing was kept. Start again."
		)
		return answer
	answer.data = data
	return answer


def _json(response):
	try:
		return response.json()
	except ValueError:
		return None


def _error_text(response, body):
	status = response.status_code
	detail = ""
	if isinstance(body, dict):
		error = body.get("error")
		if isinstance(error, dict):
			detail = error.get("message") or ""
	if status == 401:
		lead = _("The provider did not accept the key. A PIM Manager enters a new one in AI Settings.")
	elif status == 402 or _is_spending_cap(response):
		lead = _(
			"The provider refused because of the account's billing or its own spending cap. Whoever holds the provider's account checks it; then start again."
		)
	elif status == 403:
		lead = _("The key may not use this model. A PIM Manager chooses another model in AI Settings.")
	elif status == 404:
		lead = _(
			"The provider does not know the model named in AI Settings. A PIM Manager corrects it there."
		)
	elif status == 413:
		lead = _("The evidence was too large for the provider. Untick some of it and start again.")
	elif status == 429:
		lead = _("The provider is receiving too many requests. Start again in a few minutes.")
	elif status in (500, 502, 503, 504, 529):
		lead = _("The provider is busy or not working. Start again later.")
	elif status == 400:
		lead = _(
			"The provider refused the request as written. A PIM Manager checks the model in AI Settings; then start again."
		)
	else:
		lead = _("The provider answered with an error and did not say why. Start again later.")
	return lead + _said(detail)


def _declined(reason):
	return _(
		"The provider declined to write this proposal. Check that the ticked evidence is about the product only, and start again."
	) + (" " + _("Its reason: {0}").format(reason) if reason else "")


def _said(detail):
	return " " + _("It said: {0}").format(detail) if detail else ""


def _is_spending_cap(response):
	if response.status_code != 429:
		return False
	body = _json(response)
	if not isinstance(body, dict):
		return False
	error = body.get("error") or {}
	words = f"{error.get('code') or ''} {error.get('type') or ''} {error.get('message') or ''}".lower()
	return "insufficient_quota" in words or "spend" in words or "billing" in words


def _wait_seconds(response, attempt):
	if response is not None:
		try:
			return min(20.0, float(response.headers.get("retry-after")))
		except (TypeError, ValueError):
			pass
	return 2.0 * (4**attempt)


def _redact(message, key):
	message = str(message or "")
	if key:
		message = message.replace(key, "***")
	return message[:LONGEST_MESSAGE]


def _post(url, headers, body, timeout, files=None):
	"""The outside call itself. Tests replace this function with a stand-in provider."""
	if frappe.flags.in_test:
		# A test that forgets the stand-in must not reach a provider.
		raise requests.exceptions.ConnectionError("No outside calls in tests.")
	return requests.post(
		url, headers=headers, data=body if files else json.dumps(body), files=files, timeout=timeout
	)


def _sleep(seconds):
	time.sleep(seconds)
