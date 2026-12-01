# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""AI write-ups, against a stand-in provider. No test reaches a provider.

The stand-in replaces `caller._post`, the one outside call, with canned answers in each
provider's real shape (Anthropic's Messages API, OpenAI's Responses API, as read on 28 Nov
2026): a good answer, a refusal, an answer cut off, an error, a busy provider, an answer that is
not JSON. Each check runs as the role named in it.
"""

import base64
import io
import json
from unittest.mock import patch

import frappe
import requests

from cetech_pim.pim.doctype.pim_ai_run.pim_ai_run import WRITER_FLAG
from cetech_pim.services import evidence as evidence_service
from cetech_pim.services.ai import caller, decisions, prompts, proposals, settings
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	ensure_language,
	ensure_uom,
	make_attribute,
	make_family,
	make_group,
	make_item,
	make_model,
	make_option,
	make_sku,
	make_user,
)

STAND_IN_KEY = "stand-in-key-for-tests"


class FakeResponse:
	def __init__(self, status_code, body, headers=None):
		self.status_code = status_code
		self._body = body
		self.headers = headers or {}

	def json(self):
		if isinstance(self._body, (dict, list)):
			return self._body
		return json.loads(self._body)


class StandIn:
	"""Answers in order; records every request body."""

	def __init__(self, *responses):
		self.responses = list(responses)
		self.calls = []

	def __call__(self, url, headers, body, timeout):
		self.calls.append({"url": url, "headers": headers, "body": body})
		if not self.responses:
			raise AssertionError("The stand-in provider was called more often than expected.")
		return self.responses.pop(0)


def anthropic_ok(data, tokens_in=1200, tokens_out=800, text=None):
	return FakeResponse(
		200,
		{
			"id": "msg_stand_in",
			"type": "message",
			"role": "assistant",
			"model": "claude-haiku-5-5",
			"content": [
				{"type": "thinking", "thinking": "", "signature": "sig"},
				{"type": "text", "text": text if text is not None else json.dumps(data)},
			],
			"stop_reason": "end_turn",
			"stop_details": None,
			"usage": {
				"input_tokens": tokens_in,
				"output_tokens": tokens_out,
				"cache_creation_input_tokens": 0,
				"cache_read_input_tokens": 0,
			},
		},
		{"request-id": "req_stand_in_1"},
	)


def anthropic_refusal():
	return FakeResponse(
		200,
		{
			"id": "msg_refused",
			"type": "message",
			"role": "assistant",
			"model": "claude-haiku-5-5",
			"content": [],
			"stop_reason": "refusal",
			"stop_details": {"type": "refusal", "category": None, "explanation": "Declined by policy."},
			"usage": {"input_tokens": 900, "output_tokens": 3},
		},
		{"request-id": "req_refused"},
	)


def anthropic_cut_off():
	return FakeResponse(
		200,
		{
			"id": "msg_cut",
			"type": "message",
			"content": [{"type": "text", "text": '{"texts": [{"field": "title", "va'}],
			"stop_reason": "max_tokens",
			"usage": {"input_tokens": 1000, "output_tokens": 8000},
		},
	)


def anthropic_error(status, kind, message):
	return FakeResponse(
		status, {"type": "error", "error": {"type": kind, "message": message}, "request_id": "req_err"}
	)


def openai_ok(data, tokens_in=1500, tokens_out=900, text=None):
	return FakeResponse(
		200,
		{
			"id": "resp_stand_in",
			"object": "response",
			"status": "completed",
			"error": None,
			"incomplete_details": None,
			"model": "gpt-6-luna",
			"output": [
				{"type": "reasoning", "id": "rs_1", "summary": []},
				{
					"type": "message",
					"id": "msg_1",
					"status": "completed",
					"role": "assistant",
					"content": [
						{
							"type": "output_text",
							"text": text if text is not None else json.dumps(data),
							"annotations": [],
						}
					],
				},
			],
			"usage": {
				"input_tokens": tokens_in,
				"input_tokens_details": {"cached_tokens": 0},
				"output_tokens": tokens_out,
				"output_tokens_details": {"reasoning_tokens": 120},
				"total_tokens": tokens_in + tokens_out,
			},
		},
		{"x-request-id": "req_openai_1"},
	)


def openai_refusal():
	return FakeResponse(
		200,
		{
			"id": "resp_refused",
			"object": "response",
			"status": "completed",
			"output": [
				{
					"type": "message",
					"role": "assistant",
					"content": [{"type": "refusal", "refusal": "I can't help with that request."}],
				}
			],
			"usage": {"input_tokens": 700, "output_tokens": 9},
		},
	)


def openai_incomplete():
	return FakeResponse(
		200,
		{
			"id": "resp_cut",
			"object": "response",
			"status": "incomplete",
			"incomplete_details": {"reason": "max_output_tokens"},
			"output": [],
			"usage": {"input_tokens": 1000, "output_tokens": 8000},
		},
	)


def openai_error(status, code, message):
	return FakeResponse(
		status, {"error": {"message": message, "type": "invalid_request_error", "param": None, "code": code}}
	)


def good_answer():
	return {
		"texts": [
			{
				"field": "title",
				"value": "Total 18V Cordless Drill - For Wood and Metal",
				"evidence": ["E1"],
				"risk": "none",
			},
			{
				"field": "short_description",
				"value": "A cordless drill for drilling wood and metal.",
				"evidence": ["E1", "E2"],
				"risk": "none",
			},
			{"field": "long_description", "value": "<p>A drill.</p>", "evidence": [], "risk": "none"},
			{"field": "seo_title", "value": "Total cordless drill", "evidence": ["E9"], "risk": "none"},
			{"field": "title_fr", "value": "Perceuse sans fil Total", "evidence": ["E1"], "risk": "none"},
		],
		"specifications": [
			{"attribute": "aiw_voltage", "value": "18", "unit": "Volt", "evidence": ["E2"], "risk": "none"},
			{"attribute": "aiw_colour", "value": "cream", "unit": "", "evidence": ["E2"], "risk": "none"},
			{"attribute": "aiw_size", "value": "10", "unit": "", "evidence": ["E1"], "risk": "none"},
			{
				"attribute": "aiw_material",
				"value": "Steel and plastic",
				"unit": "",
				"evidence": ["E1"],
				"risk": "none",
			},
			{"attribute": "aiw_weight", "value": "heavy", "unit": "", "evidence": ["E1"], "risk": "none"},
			{"attribute": "aiw_unknown", "value": "x", "unit": "", "evidence": ["E1"], "risk": "none"},
		],
		"google_category": {"id": "", "evidence": []},
		"questions": [{"field": "aiw_weight", "question": "What does the drill weigh?"}],
	}


class WriteUpCase(PIMTestCase):
	"""A family, a product with evidence, the four roles, and write-ups switched on."""

	def setUp(self):
		super().setUp()
		frappe.flags.pim_ai_test = True
		ensure_language("fr", "Français", enabled=1)
		ensure_uom("Volt")
		group = make_group("aiw_group", "Write-up Specs")
		voltage = make_attribute(
			"aiw_voltage", "Voltage", group.name, "Measurement", allowed_units=[{"uom": "Volt"}]
		)
		colour = make_attribute("aiw_colour", "Colour", group.name, "Select")
		make_option(colour.name, "cream", "Cream")
		make_option(colour.name, "white", "White")
		material = make_attribute("aiw_material", "Material", group.name, "Text")
		weight = make_attribute("aiw_weight", "Weight", group.name, "Decimal")
		size = make_attribute("aiw_size", "Size", group.name, "Integer")
		self.family = make_family(
			"aiw_family",
			"Write-up Drills",
			[
				{"attribute": voltage.name},
				{"attribute": colour.name},
				{"attribute": material.name},
				{"attribute": weight.name},
				{"attribute": size.name, "variant_dimension": 1},
			],
		)
		self.product = make_model("aiw_drill", "Write-up Drill", self.family.name)
		self.other = make_model("aiw_saw", "Write-up Saw", self.family.name)
		self.editor = make_user("aiw.editor@example.com", "PIM Editor")
		self.reviewer = make_user("aiw.reviewer@example.com", "PIM Reviewer")
		self.manager = make_user("aiw.manager@example.com", "PIM Manager")
		self.viewer = make_user("aiw.viewer@example.com", "PIM Viewer")
		self.shop_text = evidence_service.add_evidence(
			self.product.name,
			"shop_text",
			text="TOTAL cordless drill 18V, cream body, steel chuck. Drills wood and metal.",
			source="Staging shop product page",
		)
		self.note = evidence_service.add_evidence(
			self.product.name, "note", text="Label on the box: 18 V, colour cream.", source="Box label"
		)
		self.unchosen = evidence_service.add_evidence(
			self.product.name, "note", text="UNCHOSEN-NOTE-MUST-NOT-LEAVE", use_in_write_ups=False
		)
		self.switch_on()
		frappe.clear_cache()

	def tearDown(self):
		frappe.flags.pim_ai_test = False
		super().tearDown()

	def switch_on(self, provider=settings.ANTHROPIC, **values):
		doc = frappe.get_doc(settings.SETTINGS)
		defaults = settings.PROVIDER_DEFAULTS[provider]
		doc.provider = provider
		doc.model = values.pop("model", defaults["model"])
		doc.api_key = STAND_IN_KEY
		doc.price_in = values.pop("price_in", 1.0)
		doc.price_out = values.pop("price_out", 2.0)
		doc.monthly_limit = values.pop("monthly_limit", 10)
		doc.run_limit = values.pop("run_limit", 2)
		doc.max_output_tokens = values.pop("max_output_tokens", 8000)
		doc.picture_size = values.pop("picture_size", 1200)
		doc.enabled = values.pop("enabled", 1)
		doc.flags.ignore_permissions = True
		doc.save()

	def as_user(self, user):
		frappe.set_user(user.name)
		self.addCleanup(frappe.set_user, "Administrator")

	def run_with(self, stand_in, products=None):
		with patch.object(caller, "_post", stand_in), patch.object(caller, "_sleep", lambda seconds: None):
			if products is None:
				return proposals.start_write_up(self.product.name)
			return proposals.start_write_ups(json.dumps(products))

	def run_doc(self, result):
		return frappe.get_doc("PIM AI Run", result["run"])

	def proposal_of(self, result):
		run = self.run_doc(result)
		names = [row.proposal for row in run.products if row.proposal]
		self.assertEqual(len(names), 1, [row.as_dict() for row in run.products])
		return frappe.get_doc("PIM AI Proposal", names[0])

	def value(self, proposal, label):
		return next(row for row in proposal.get("values") if row.label == label)


class TestSettingsAndRoles(WriteUpCase):
	def test_a_site_starts_switched_off_with_the_low_cost_defaults(self):
		frappe.db.set_single_value(settings.SETTINGS, "model", None)
		settings.ensure_ai_settings()
		loaded = settings.load_settings()
		self.assertFalse(loaded.enabled)
		self.assertEqual((loaded.provider, loaded.model), ("Anthropic", "claude-haiku-5-5"))
		self.assertEqual((loaded.price_in, loaded.price_out), (0.10, 0.50))
		self.assertEqual((loaded.monthly_limit, loaded.run_limit, loaded.picture_size), (10.0, 2.0, 1200))

	def test_a_manager_changes_the_settings_an_editor_and_a_reviewer_cannot(self):
		self.as_user(self.manager)
		doc = frappe.get_doc(settings.SETTINGS)
		doc.monthly_limit = 20
		doc.save()
		self.assertEqual(settings.load_settings().monthly_limit, 20)
		for user in (self.editor, self.reviewer):
			frappe.set_user(user.name)
			self.assertFalse(frappe.has_permission(settings.SETTINGS, "write"))
			self.assertFalse(frappe.has_permission(settings.SETTINGS, "read"))
			with self.assertRaises(frappe.PermissionError):
				frappe.get_doc(settings.SETTINGS).save()

	def test_switching_on_needs_a_key_prices_and_limits(self):
		doc = frappe.get_doc(settings.SETTINGS)
		frappe.db.delete("__Auth", {"doctype": settings.SETTINGS, "fieldname": "api_key"})
		doc.api_key = None
		doc.enabled = 1
		with self.assertRaisesRegex(frappe.ValidationError, "key"):
			doc.save()
		doc = frappe.get_doc(settings.SETTINGS)
		doc.api_key = STAND_IN_KEY
		doc.enabled = 1
		doc.monthly_limit = 0
		with self.assertRaisesRegex(frappe.ValidationError, "spending limit"):
			doc.save()

	def test_cleaned_pictures_are_at_least_800_pixels(self):
		doc = frappe.get_doc(settings.SETTINGS)
		doc.picture_size = 640
		with self.assertRaisesRegex(frappe.ValidationError, "800"):
			doc.save()

	def test_a_reviewer_and_a_viewer_cannot_start_a_run(self):
		for user in (self.reviewer, self.viewer):
			frappe.set_user(user.name)
			stand_in = StandIn()
			with self.assertRaises(frappe.PermissionError):
				self.run_with(stand_in)
			self.assertEqual(stand_in.calls, [])
		frappe.set_user("Administrator")

	def test_switched_off_nothing_is_sent(self):
		self.switch_on(enabled=0)
		self.as_user(self.editor)
		stand_in = StandIn(anthropic_ok(good_answer()))
		with self.assertRaisesRegex(frappe.ValidationError, "switched off"):
			self.run_with(stand_in)
		self.assertEqual(stand_in.calls, [])
		permit = settings.Permit(run="none", amount=0)
		with patch.object(caller, "_post", stand_in), self.assertRaises(settings.SwitchedOff):
			caller.send(permit, None)
		self.assertEqual(stand_in.calls, [])

	def test_the_caller_refuses_a_call_without_a_fresh_permit(self):
		stand_in = StandIn(anthropic_ok(good_answer()))
		with patch.object(caller, "_post", stand_in):
			with self.assertRaises(caller.NoPermit):
				caller.send(None, None)
			with self.assertRaises(caller.NoPermit):
				caller.send(settings.Permit(run="x", amount=0, used=True), None)
		self.assertEqual(stand_in.calls, [])


class TestEvidence(WriteUpCase):
	def test_the_same_evidence_added_twice_is_one_row(self):
		before = frappe.db.count("PIM Product Evidence", {"product_model": self.product.name})
		again = evidence_service.add_evidence(
			self.product.name,
			"Shop text",
			text="TOTAL cordless drill 18V,  cream body, steel chuck. Drills wood and metal.",
			source="Staging shop product page",
		)
		self.assertEqual(again, self.shop_text)
		self.assertEqual(
			frappe.db.count("PIM Product Evidence", {"product_model": self.product.name}), before
		)

	def test_only_a_file_of_this_product_can_be_evidence(self):
		with self.assertRaisesRegex(frappe.ValidationError, "kept in the PIM"):
			evidence_service.add_evidence(
				self.product.name, "picture", file_url="https://example.com/drill.jpg"
			)
		other_file = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": "saw.png",
				"content": _png_bytes(),
				"is_private": 1,
				"attached_to_doctype": "PIM Product Model",
				"attached_to_name": self.other.name,
				"decode": False,
			}
		).insert(ignore_permissions=True)
		with self.assertRaisesRegex(frappe.ValidationError, "own page"):
			evidence_service.add_evidence(self.product.name, "picture", file_url=other_file.file_url)
		with self.assertRaises(frappe.ValidationError):
			evidence_service.add_evidence(self.product.name, "receipt", text="x")

	def test_the_products_pictures_and_documents_are_added_once(self):
		self.as_user(self.editor)
		_add_picture(self, self.product.name)
		first = evidence_service.add_product_files(self.product.name)
		second = evidence_service.add_product_files(self.product.name)
		self.assertEqual((first["added"], second["added"], second["already"]), (1, 0, 1))
		rows = evidence_service.product_evidence(self.product.name)["evidence"]
		picture = next(row for row in rows if row.kind == "Picture")
		self.assertTrue(picture.picture_url)

	def test_an_editor_adds_notes_and_unticks_rows_a_reviewer_cannot(self):
		self.as_user(self.editor)
		note = evidence_service.add_note(self.product.name, "Comes with two batteries.")["evidence"]
		self.assertIn("Typed by", frappe.db.get_value("PIM Product Evidence", note, "source"))
		evidence_service.set_use_in_write_ups(note, 0)
		self.assertEqual(frappe.db.get_value("PIM Product Evidence", note, "use_in_write_ups"), 0)
		frappe.set_user(self.reviewer.name)
		with self.assertRaises(frappe.PermissionError):
			evidence_service.add_note(self.product.name, "Another note.")
		with self.assertRaises(frappe.PermissionError):
			evidence_service.set_use_in_write_ups(note, 1)
		self.assertEqual(len(evidence_service.product_evidence(self.product.name)["evidence"]), 4)

	def test_evidence_a_proposal_names_is_not_deleted(self):
		result = self.run_with(StandIn(anthropic_ok(good_answer())))
		self.assertTrue(self.proposal_of(result))
		with self.assertRaisesRegex(frappe.ValidationError, "named by the proposal"):
			frappe.delete_doc("PIM Product Evidence", self.shop_text)
		frappe.delete_doc("PIM Product Evidence", self.unchosen)


class TestRequestBody(WriteUpCase):
	"""Only the chosen evidence leaves the site; never cost, price, stock, customers or orders."""

	def setUp(self):
		super().setUp()
		item = make_item("AIW-ITEM-1", valuation_rate=4321.98)
		make_sku(self.product.name, item.name)
		price_list = frappe.db.get_value("Price List", {"selling": 1}, "name")
		if price_list:
			frappe.get_doc(
				{
					"doctype": "Item Price",
					"item_code": item.name,
					"price_list": price_list,
					"price_list_rate": 5555.67,
				}
			).insert(ignore_permissions=True)
		group = frappe.db.get_value("Customer Group", {"is_group": 0}, "name")
		territory = frappe.db.get_value("Territory", {"is_group": 0}, "name")
		if group and territory:
			frappe.get_doc(
				{
					"doctype": "Customer",
					"customer_name": "Kwame Marker Customer",
					"customer_group": group,
					"territory": territory,
				}
			).insert(ignore_permissions=True)
		self.picture_file = _add_picture(self, self.product.name)
		evidence_service.add_product_files(self.product.name)

	def _body(self, provider):
		self.switch_on(provider)
		stand_in = StandIn(
			anthropic_ok(good_answer()) if provider == settings.ANTHROPIC else openai_ok(good_answer())
		)
		self.run_with(stand_in)
		self.assertEqual(len(stand_in.calls), 1)
		return stand_in.calls[0]

	def _assert_nothing_private(self, call):
		text = json.dumps(call["body"])
		for marker in (
			"4321.98",
			"8765.43",
			"5555.67",
			"Kwame Marker Customer",
			"UNCHOSEN-NOTE-MUST-NOT-LEAVE",
			"AIW-ITEM-1",
		):
			self.assertNotIn(marker, text)
		lowered = text.lower()
		for word in (
			"valuation",
			"standard_rate",
			"price_list",
			"selling price",
			"warehouse",
			"stock_qty",
			"customer",
			"sales order",
		):
			self.assertNotIn(word, lowered)
		self.assertIn("TOTAL cordless drill 18V", text)
		self.assertIn("Label on the box", text)
		self.assertNotIn(STAND_IN_KEY, text)

	def test_anthropic_gets_the_chosen_evidence_only(self):
		call = self._body(settings.ANTHROPIC)
		self.assertEqual(call["url"], caller.ANTHROPIC_URL)
		self.assertEqual(call["headers"]["x-api-key"], STAND_IN_KEY)
		self.assertEqual(call["headers"]["anthropic-version"], "2026-10-21")
		body = call["body"]
		self.assertEqual(set(body), {"model", "max_tokens", "system", "messages", "output_config"})
		self.assertEqual(body["output_config"]["format"]["type"], "json_schema")
		for sampling in ("temperature", "top_p", "top_k"):
			self.assertNotIn(sampling, body)
		content = body["messages"][0]["content"]
		images = [part for part in content if part["type"] == "image"]
		self.assertEqual(len(images), 1)
		self.assertEqual(images[0]["source"]["media_type"], "image/jpeg")
		self._assert_jpeg_without_metadata(images[0]["source"]["data"])
		self._assert_nothing_private(call)

	def test_openai_gets_the_chosen_evidence_only(self):
		call = self._body(settings.OPENAI)
		self.assertEqual(call["url"], caller.OPENAI_URL)
		self.assertEqual(call["headers"]["Authorization"], f"Bearer {STAND_IN_KEY}")
		body = call["body"]
		self.assertEqual(
			set(body), {"model", "instructions", "input", "max_output_tokens", "reasoning", "store", "text"}
		)
		self.assertIs(body["store"], False)
		self.assertEqual(body["text"]["format"]["type"], "json_schema")
		self.assertIs(body["text"]["format"]["strict"], True)
		images = [part for part in body["input"][0]["content"] if part["type"] == "input_image"]
		self.assertEqual(len(images), 1)
		self.assertTrue(images[0]["image_url"].startswith("data:image/jpeg;base64,"))
		self._assert_nothing_private(call)

	def _assert_jpeg_without_metadata(self, data):
		from PIL import Image

		image = Image.open(io.BytesIO(base64.b64decode(data)))
		self.assertEqual(image.format, "JPEG")
		self.assertFalse(image.getexif())
		self.assertLessEqual(max(image.size), prompts.LONGEST_PICTURE_SIDE)


# Found in the real trial of 30 Nov 2026: a note said "Size 42 is priced differently on the store
# (250 against 195)" and was sent to both providers.
PRICED_NOTE = (
	"Size 42 is priced differently on the store (250 against 195). Sold at GHS 1,078.00 on the shop; "
	"GH₵93 for the small one; ₵ 90 each; 1,078 cedis; USD 12.50; $5 or €3. It costs 40 now. "
	"Rated 18 V, 750 W, 4 x 70 screws, 20 L bucket."
)
AMOUNTS = ("250", "195", "1,078", "93", " 90", "12.50", "$5", "€3", "costs 40")


class TestNoMoneyLeaves(WriteUpCase):
	"""No money amount leaves the site, whatever free text it is written in."""

	def test_amounts_are_taken_out_and_measurements_stay(self):
		text, count = prompts.remove_amounts(PRICED_NOTE)
		self.assertEqual(count, 11)
		for amount in AMOUNTS:
			self.assertNotIn(amount, text)
		for kept in ("18 V", "750 W", "4 x 70", "20 L", "Size"):
			self.assertIn(kept, text)
		self.assertEqual(prompts.remove_amounts("TOTAL 18V drill, low-cost, 66 Nm.")[1], 0)

	def test_a_request_body_never_holds_an_amount(self):
		evidence_service.add_evidence(self.product.name, "note", text=PRICED_NOTE, source="Typed by staff")
		evidence_service.add_evidence(
			self.product.name, "shop_text", text="<p>Now only <strong>GH₵ 450.00</strong>, was 520 cedis.</p>"
		)
		for provider, answer in ((settings.ANTHROPIC, anthropic_ok), (settings.OPENAI, openai_ok)):
			self.switch_on(provider)
			stand_in = StandIn(answer(good_answer()))
			run = self.run_doc(self.run_with(stand_in))
			body = json.dumps(stand_in.calls[0]["body"], ensure_ascii=False)
			for amount in (*AMOUNTS, "450", "520"):
				self.assertNotIn(amount, body)
			self.assertIn(prompts.AMOUNT_REMOVED, body)
			self.assertIn("18 V", body)
			self.assertIn("13 money amounts were taken out of the evidence", run.products[0].message)


class TestLanguage(WriteUpCase):
	"""Values are in Ghana English except the French fields, and so are questions (trial of 30 Nov)."""

	def test_the_prompt_asks_for_english_except_the_french_fields(self):
		self.assertEqual(prompts.WRITE_UP_VERSION, "2026-11-30.1")
		self.assertIn("Write every question in Ghana English", prompts.SYSTEM_PROMPT)
		self.assertIn("are the only values in French", prompts.SYSTEM_PROMPT)

	def test_french_where_english_is_asked_for_is_refused_or_flagged(self):
		from cetech_pim.services.ai.proposals import looks_french

		self.assertTrue(looks_french("Quelle est la tension de cet appareil ?"))
		self.assertFalse(looks_french("What is the voltage of this tool?"))
		self.assertFalse(looks_french("Perceuse sans fil Total"))
		answer = good_answer()
		answer["texts"][1]["value"] = "Une perceuse sans fil pour le bois et le métal."
		answer["questions"].append(
			{"field": "aiw_voltage", "question": "Quelle est la tension de cet appareil ?"}
		)
		self.switch_on(settings.OPENAI)
		proposal = self.proposal_of(self.run_with(StandIn(openai_ok(answer))))
		labels = {row.label for row in proposal.get("values")}
		# The English value written in French is refused: not offered, asked about instead.
		self.assertNotIn("Short description (English)", labels)
		self.assertIn("Title (French)", labels)
		questions = [row.question for row in proposal.get("questions")]
		self.assertTrue(any("wrote it in French, so it is not offered" in question for question in questions))
		# The French question is kept and flagged.
		flagged = [question for question in questions if question.startswith("Quelle est la tension")]
		self.assertEqual(len(flagged), 1)
		self.assertIn("Written in French by the provider", flagged[0])


class TestRuns(WriteUpCase):
	def test_an_editor_runs_and_the_proposal_names_its_evidence(self):
		before = frappe.get_doc("PIM Product Model", self.product.name)
		self.as_user(self.editor)
		result = self.run_with(StandIn(anthropic_ok(good_answer())))
		self.assertEqual(result["products"], 1)
		proposal = self.proposal_of(result)
		labels = {row.label for row in proposal.get("values")}
		self.assertEqual(
			labels,
			{
				"Title (English)",
				"Short description (English)",
				"Title (French)",
				"Voltage",
				"Colour",
				"Material",
			},
		)
		short = self.value(proposal, "Short description (English)")
		self.assertEqual(short.evidence, f"{self.shop_text},{self.note}")
		self.assertEqual(self.value(proposal, "Title (French)").locale, "fr")
		self.assertEqual(self.value(proposal, "Colour").proposed_value, "cream")
		voltage = self.value(proposal, "Voltage")
		self.assertEqual(
			(voltage.proposed_value, voltage.proposed_unit, voltage.risk), ("18", "Volt", "electrical")
		)
		# The provider marked the title "none"; the PIM finds the rating in it.
		self.assertEqual(self.value(proposal, "Title (English)").risk, "electrical")
		questions = {row.label: row.question for row in proposal.get("questions")}
		self.assertIn("Long description (English)", questions)  # no evidence named
		self.assertIn("Search title (English)", questions)  # a label that was not sent
		self.assertIn("Weight", questions)
		self.assertNotIn("Size", labels)  # what items differ by is not a product value
		# Nothing reached the product.
		after = frappe.get_doc("PIM Product Model", self.product.name)
		self.assertEqual(after.modified, before.modified)
		self.assertEqual(after.editorial_revision, before.editorial_revision)
		self.assertEqual(len(after.attribute_values), len(before.attribute_values))
		self.assertFalse(frappe.db.exists("PIM Localized Content", {"product_model": self.product.name}))

	def test_every_run_is_logged_with_its_cost(self):
		# A site may already hold runs of this month; only this run's cost is counted here.
		month_before = settings.spent_this_month()
		self.as_user(self.editor)
		result = self.run_with(StandIn(anthropic_ok(good_answer(), tokens_in=2000, tokens_out=1000)))
		run = self.run_doc(result)
		self.assertEqual(run.status, "Finished")
		self.assertEqual((run.prompt_name, run.prompt_version), (prompts.WRITE_UP, prompts.WRITE_UP_VERSION))
		self.assertEqual((run.provider, run.model), ("Anthropic", "claude-haiku-5-5"))
		self.assertEqual(run.started_by, self.editor.name)
		self.assertTrue(run.started_on and run.finished_on)
		self.assertEqual((run.tokens_in, run.tokens_out), (2000, 1000))
		# 2000 in at US$1 and 1000 out at US$2 a million.
		self.assertAlmostEqual(run.cost, 0.004, places=6)
		self.assertEqual(run.reserved, 0)
		row = run.products[0]
		self.assertEqual((row.status, row.request_id), ("Proposal made", "req_stand_in_1"))
		self.assertIn(self.shop_text, row.evidence)
		self.assertNotIn(self.unchosen, row.evidence)
		self.assertIn("1 proposal was made.", run.message)
		self.assertAlmostEqual(settings.spent_this_month() - month_before, 0.004, places=6)
		with self.assertRaises(frappe.ValidationError):
			run.cost = 0
			run.save(ignore_permissions=True)

	def test_openai_answers_are_read_the_same_way(self):
		self.switch_on(settings.OPENAI)
		result = self.run_with(StandIn(openai_ok(good_answer())))
		proposal = self.proposal_of(result)
		self.assertEqual(proposal.provider, "OpenAI")
		self.assertEqual(len(proposal.get("values")), 6)
		self.assertEqual(self.run_doc(result).products[0].request_id, "req_openai_1")

	def test_a_refusal_makes_no_proposal_and_is_still_counted(self):
		for provider, answer in (
			(settings.ANTHROPIC, anthropic_refusal()),
			(settings.OPENAI, openai_refusal()),
		):
			self.switch_on(provider)
			result = self.run_with(StandIn(answer))
			row = self.run_doc(result).products[0]
			self.assertEqual(row.status, "Refused by the provider")
			self.assertIn("declined", row.message)
			self.assertFalse(row.proposal)
			self.assertGreater(row.cost, 0)

	def test_an_answer_cut_off_or_not_json_is_a_failure(self):
		cases = (
			(settings.ANTHROPIC, anthropic_cut_off(), "cut off"),
			(settings.OPENAI, openai_incomplete(), "cut off"),
			(
				settings.ANTHROPIC,
				anthropic_ok(None, text="Here is your proposal: title..."),
				"could not be read",
			),
			(settings.OPENAI, openai_ok(None, text="{not json"), "could not be read"),
		)
		for provider, answer, words in cases:
			self.switch_on(provider)
			row = self.run_doc(self.run_with(StandIn(answer))).products[0]
			self.assertEqual(row.status, "Failed")
			self.assertIn(words, row.message)
			self.assertFalse(row.proposal)

	def test_provider_errors_are_said_in_plain_words_without_the_key(self):
		cases = (
			(
				settings.ANTHROPIC,
				anthropic_error(401, "authentication_error", f"invalid x-api-key {STAND_IN_KEY}"),
				"key",
			),
			(settings.OPENAI, openai_error(401, "invalid_api_key", "Incorrect API key provided."), "key"),
			(settings.ANTHROPIC, anthropic_error(404, "not_found_error", "model: claude-nonesuch"), "model"),
			(
				settings.OPENAI,
				openai_error(429, "insufficient_quota", "You exceeded your current quota."),
				"billing",
			),
		)
		for provider, answer, words in cases:
			self.switch_on(provider)
			stand_in = StandIn(answer)
			row = self.run_doc(self.run_with(stand_in)).products[0]
			self.assertEqual(row.status, "Failed")
			self.assertIn(words, row.message)
			self.assertNotIn(STAND_IN_KEY, row.message)
			self.assertEqual(len(stand_in.calls), 1)  # a billing refusal is not tried again

	def test_a_certificate_that_cannot_be_checked_is_said_and_not_tried_again(self):
		calls = []

		def untrusted(url, headers, body, timeout):
			calls.append(url)
			raise requests.exceptions.SSLError("certificate verify failed: self-signed certificate in chain")

		run = self.run_doc(self.run_with(untrusted))
		row = run.products[0]
		self.assertEqual(row.status, "Failed")
		self.assertIn("certificate could not be checked", row.message)
		self.assertEqual(len(calls), 1)
		self.assertEqual((row.cost, run.reserved), (0, 0))

	def test_a_busy_provider_is_tried_again(self):
		stand_in = StandIn(
			anthropic_error(529, "overloaded_error", "Overloaded"),
			anthropic_error(500, "api_error", "Internal error"),
			anthropic_ok(good_answer()),
		)
		result = self.run_with(stand_in)
		self.assertEqual(len(stand_in.calls), 3)
		self.assertTrue(self.proposal_of(result))
		stand_in = StandIn(*(anthropic_error(529, "overloaded_error", "Overloaded") for _ in range(3)))
		row = self.run_doc(self.run_with(stand_in)).products[0]
		self.assertEqual((row.status, len(stand_in.calls)), ("Failed", 3))
		self.assertIn("busy", row.message)

	def test_a_run_stops_before_the_monthly_limit_and_says_so(self):
		self.switch_on(monthly_limit=0.001)
		stand_in = StandIn()
		run = self.run_doc(self.run_with(stand_in))
		self.assertEqual(run.status, "Stopped at the limit")
		self.assertEqual(run.products[0].status, "Not started")
		self.assertIn("spending limit", run.message)
		self.assertEqual(stand_in.calls, [])

	def test_many_products_in_one_run_stop_cleanly_at_the_run_limit(self):
		for product in (self.other.name,):
			evidence_service.add_evidence(product, "note", text="A saw for wood, 1200 W.")
		third = make_model("aiw_grinder", "Write-up Grinder", self.family.name)
		evidence_service.add_evidence(third.name, "note", text="An angle grinder.")
		empty = make_model("aiw_empty", "Write-up Empty", self.family.name)
		# Each call costs US$0.017 here (1,000 tokens in, 8,000 out), and the most one can cost is
		# about US$0.019. The limit lets two through: the third would pass US$0.045.
		self.switch_on(run_limit=0.045, max_output_tokens=8000)
		stand_in = StandIn(*(anthropic_ok(good_answer(), tokens_in=1000, tokens_out=8000) for _ in range(3)))
		self.as_user(self.manager)
		result = self.run_with(stand_in, [self.product.name, self.other.name, third.name, empty.name])
		self.assertEqual(result["products"], 3)
		self.assertEqual([item["product"] for item in result["left_out"]], [empty.name])
		run = self.run_doc(result)
		statuses = {row.product_model: row.status for row in run.products}
		self.assertEqual(statuses[self.product.name], "Proposal made")
		self.assertEqual(statuses[self.other.name], "Proposal made")
		self.assertEqual(statuses[third.name], "Not started")
		self.assertEqual(statuses[empty.name], "Left out")
		self.assertEqual(run.status, "Stopped at the limit")
		self.assertIn("limit per run", run.message)
		self.assertEqual(len(stand_in.calls), 2)
		self.assertAlmostEqual(run.cost, 0.034, places=6)

	def test_too_much_evidence_for_one_product_is_left_out(self):
		with patch.object(settings, "MAX_INPUT_TOKENS", 50), patch.object(proposals, "MAX_INPUT_TOKENS", 50):
			stand_in = StandIn()
			row = self.run_doc(self.run_with(stand_in)).products[0]
		self.assertEqual(row.status, "Left out")
		self.assertIn("too much", row.message)
		self.assertEqual(stand_in.calls, [])

	def test_a_product_with_no_ticked_evidence_is_not_started(self):
		frappe.db.set_value(
			"PIM Product Evidence", {"product_model": self.product.name}, "use_in_write_ups", 0
		)
		with self.assertRaisesRegex(frappe.ValidationError, "No evidence is ticked"):
			self.run_with(StandIn())


class TestDecisions(WriteUpCase):
	def setUp(self):
		super().setUp()
		self.proposal = self.proposal_of(self.run_with(StandIn(anthropic_ok(good_answer()))))

	def decide(self, label, decision, **values):
		row = self.value(frappe.get_doc("PIM AI Proposal", self.proposal.name), label)
		return decisions.decide(self.proposal.name, row.name, decision, **values)

	def test_an_editor_accepts_a_text_and_it_becomes_draft_content(self):
		revision = frappe.db.get_value("PIM Product Model", self.product.name, "editorial_revision")
		self.as_user(self.editor)
		view = self.decide("Short description (English)", "accept")
		content = frappe.get_doc(
			"PIM Localized Content", {"product_model": self.product.name, "locale": "en-GH"}
		)
		self.assertEqual(content.short_description, "A cordless drill for drilling wood and metal.")
		self.assertGreater(
			frappe.db.get_value("PIM Product Model", self.product.name, "editorial_revision"), revision
		)
		row = next(value for value in view["values"] if value["label"] == "Short description (English)")
		self.assertEqual(row["decision"], "Accepted")
		self.assertEqual(row["current"], "A cordless drill for drilling wood and metal.")

	def test_an_editor_accepts_a_choice_and_changes_a_text_specification(self):
		self.as_user(self.editor)
		self.decide("Colour", "accept")
		self.decide("Material", "change", value="Steel chuck, plastic body")
		product = frappe.get_doc("PIM Product Model", self.product.name)
		lines = {row.attribute: row for row in product.attribute_values}
		self.assertEqual(lines["aiw_colour"].value_option, "aiw_colour-cream")
		self.assertEqual(lines["aiw_material"].value_text, "Steel chuck, plastic body")
		material = self.value(frappe.get_doc("PIM AI Proposal", self.proposal.name), "Material")
		self.assertEqual((material.decision, material.decided_by), ("Changed and accepted", self.editor.name))

	def test_a_french_text_goes_on_the_french_text(self):
		# The English title names "18V", so the French title is for a specialist as well (the
		# checker's fault 4, 30 Nov 2026): a Manager accepts it, with a note.
		self.as_user(self.manager)
		self.decide("Title (French)", "accept", note="Same title as the English one, read on the box.")
		self.assertEqual(
			frappe.db.get_value(
				"PIM Localized Content", {"product_model": self.product.name, "locale": "fr"}, "title"
			),
			"Perceuse sans fil Total",
		)

	def test_a_refused_value_changes_nothing(self):
		self.as_user(self.editor)
		self.decide("Title (French)", "refuse")
		self.assertFalse(frappe.db.exists("PIM Localized Content", {"product_model": self.product.name}))
		row = self.value(frappe.get_doc("PIM AI Proposal", self.proposal.name), "Title (French)")
		self.assertEqual(row.decision, "Refused")
		with self.assertRaisesRegex(frappe.ValidationError, "already decided"):
			self.decide("Title (French)", "accept")

	def test_an_editor_cannot_accept_a_value_for_a_specialist(self):
		self.as_user(self.editor)
		for label in ("Voltage", "Title (English)"):
			with self.assertRaisesRegex(frappe.PermissionError, "specialist"):
				self.decide(label, "accept")
		# The Editor's own text names a rating: the message says so (the checker's W33).
		with self.assertRaisesRegex(
			frappe.PermissionError, r"Your text names an electrical rating \(230 V\)"
		):
			self.decide("Short description (English)", "change", value="A drill rated 230 V for wood.")
		view = decisions.proposal_view(self.proposal.name)
		voltage = next(value for value in view["values"] if value["label"] == "Voltage")
		self.assertFalse(voltage["may_accept"])
		self.assertTrue(voltage["may_refuse"])
		self.assertEqual(voltage["risk"], "Electrical rating")
		self.decide("Voltage", "refuse")

	def test_a_manager_accepts_a_value_for_a_specialist_with_a_note(self):
		self.as_user(self.manager)
		with self.assertRaisesRegex(frappe.ValidationError, "note"):
			self.decide("Voltage", "accept")
		self.decide("Voltage", "accept", note="Read on the rating plate, picture of the box.")
		line = next(
			row
			for row in frappe.get_doc("PIM Product Model", self.product.name).attribute_values
			if row.attribute == "aiw_voltage"
		)
		self.assertEqual((line.measurement_value, line.measurement_uom), (18, "Volt"))
		row = self.value(frappe.get_doc("PIM AI Proposal", self.proposal.name), "Voltage")
		self.assertEqual(row.note, "Read on the rating plate, picture of the box.")

	def test_a_reviewer_reads_the_proposal_and_cannot_decide(self):
		self.as_user(self.reviewer)
		view = decisions.proposal_view(self.proposal.name)
		self.assertFalse(view["may_decide"])
		self.assertTrue(all(not value["may_accept"] and not value["may_refuse"] for value in view["values"]))
		with self.assertRaises(frappe.PermissionError):
			self.decide("Colour", "accept")

	def test_text_keeps_still_while_the_product_waits_for_review(self):
		frappe.db.set_value("PIM Product Model", self.product.name, "editorial_state", "Ready for Review")
		self.as_user(self.editor)
		view = decisions.proposal_view(self.proposal.name)
		self.assertTrue(any("Request Changes" in lock for lock in view["locks"]))
		short = next(value for value in view["values"] if value["label"] == "Short description (English)")
		self.assertFalse(short["may_accept"])
		with self.assertRaisesRegex(frappe.ValidationError, "Request Changes"):
			self.decide("Short description (English)", "accept")
		self.assertFalse(frappe.db.exists("PIM Localized Content", {"product_model": self.product.name}))

	def test_specifications_change_only_in_draft_or_enrichment(self):
		frappe.db.set_value("PIM Product Model", self.product.name, "editorial_state", "Approved")
		self.as_user(self.editor)
		view = decisions.proposal_view(self.proposal.name)
		self.assertTrue(view["approved_note"])
		with self.assertRaisesRegex(frappe.ValidationError, "Reopen"):
			self.decide("Colour", "accept")
		# Text after approval goes through, as it always has, and the approval is then out of date.
		self.decide("Short description (English)", "accept")

	def test_the_proposal_is_all_decided_when_every_value_is(self):
		self.as_user(self.manager)
		for row in frappe.get_doc("PIM AI Proposal", self.proposal.name).get("values"):
			decisions.decide(self.proposal.name, row.name, "refuse")
		self.assertEqual(frappe.db.get_value("PIM AI Proposal", self.proposal.name, "status"), "All decided")

	def test_a_proposal_is_not_changed_from_its_form(self):
		self.as_user(self.editor)
		doc = frappe.get_doc("PIM AI Proposal", self.proposal.name)
		doc.get("values")[0].proposed_value = "Something else"
		with self.assertRaisesRegex(frappe.ValidationError, "Accept, Change or Refuse"):
			doc.save()
		doc.flags[WRITER_FLAG] = False


def _png_bytes(size=(400, 300), background=(250, 250, 250), box=(120, 80, 280, 220), colour=(200, 30, 30)):
	from PIL import Image, ImageDraw

	image = Image.new("RGB", size, background)
	ImageDraw.Draw(image).rectangle(box, fill=colour)
	buffer = io.BytesIO()
	image.save(buffer, format="PNG")
	return buffer.getvalue()


def _add_picture(case, product, role="primary_image", content=None, file_name="drill.png"):
	"""A picture placed on the product the way the Pictures menu places it."""
	from cetech_pim.services.media import add_product_picture

	file_doc = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": file_name,
			"content": content or _png_bytes(),
			"is_private": 1,
			"attached_to_doctype": "PIM Product Model",
			"attached_to_name": product,
			"decode": False,
		}
	).insert(ignore_permissions=True)
	add_product_picture(product, file_doc.name, role)
	return file_doc
