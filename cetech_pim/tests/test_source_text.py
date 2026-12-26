# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""A product's one checked source text (D72): put together, corrected, checked, and given to later work.

No test calls a provider: a stand-in answers in its place, as in `test_ai_writeups`. Each check
runs as the role named in it.
"""

import io
import json

import frappe

from cetech_pim.services import check_in, local_text, source_text, voice_notes
from cetech_pim.services import evidence as evidence_service
from cetech_pim.services.ai import decisions, in_source, prompts, proposals, reading
from cetech_pim.services.ai import page as ai_page
from cetech_pim.tests.factories import make_item, make_offer, make_sku
from cetech_pim.tests.test_ai_writeups import (
	StandIn,
	_add_picture,
	anthropic_error,
	anthropic_ok,
	caller,
	good_answer,
	patch,
)
from cetech_pim.tests.test_check_in import BARCODE, CheckInCase
from cetech_pim.tests.test_check_in import reading as photo_reading

READ_PHOTOS = [
	{"photo": "P1", "text": "INGCO CLAW HAMER 16oz\n\nDrop forged steel\nMade in PRC", "take_again": ""},
	{"photo": "P2", "text": "HCH0016", "take_again": ""},
]
SHEET = "SAFETY DATA SHEET\n\nSection 2 | Hazards\n- Flammable liquid and vapour"
LOCAL_ANSWER = {"title": "Perceuse Total", "short_description": "", "long_description": "", "note": ""}


def pdf_bytes():
	from pypdf import PdfWriter

	writer = PdfWriter()
	writer.add_blank_page(width=200, height=200)
	buffer = io.BytesIO()
	writer.write(buffer)
	return buffer.getvalue()


class SourceTextCase(CheckInCase):
	def from_photos(self):
		"""A product made from two photos the AI read, without the write-up that would follow."""
		name, _page = self.taken("pack_front", "pack_label")
		self.read(name, photo_reading(photos=READ_PHOTOS))
		self.switch_on(enabled=0)
		made = check_in.make_product(name, "16oz Ingco Claw Hammer", self.family.name)
		self.switch_on()
		return made["name"]

	def paper(self, product, file_name="data-sheet.pdf", content=None):
		"""A PDF on the product, as evidence. Returns the evidence row's name."""
		file = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": file_name,
				"content": content or pdf_bytes(),
				"is_private": 1,
				"attached_to_doctype": "PIM Product Model",
				"attached_to_name": product,
				"decode": False,
			}
		).insert(ignore_permissions=True)
		return evidence_service.add_evidence(product, "document", file_url=file.file_url)

	def read_note(self, product, words="Chuck: 13 mm keyless.", source=None):
		"""What the AI read from one paper of the product, kept as its note."""
		self.shade += 1
		source = source or self.paper(product, f"sheet {self.shade}.pdf")
		source_text.keep_reading(product, source, {"text": words})
		return frappe.db.get_value("PIM Product Evidence", {"read_from": source}, "name")

	def checked(self, product, words="Chuck: 13 mm keyless."):
		note = self.read_note(product, words)
		page = source_text.put_together(product)
		source_text.check(product, page["seen"])
		return note

	def write_up(self, product):
		stand_in = StandIn(anthropic_ok(good_answer()))
		with patch.object(caller, "_post", stand_in), patch.object(caller, "_sleep", lambda seconds: None):
			result = proposals.start_write_up(product)
		parts = [
			part["text"] for part in stand_in.calls[0]["body"]["messages"][0]["content"] if "text" in part
		]
		return parts, frappe.get_doc("PIM AI Run", result["run"])


class TestPuttingTogether(SourceTextCase):
	def test_what_was_read_is_put_together_under_a_heading_for_each_source(self):
		product = self.from_photos()
		evidence_service.add_evidence(
			product, "note", text="Two came in each carton & one spare.", source=voice_notes.words_source()
		)
		evidence_service.add_note(product, "A typed note that nobody read from anything.")
		page = source_text.view(product)
		self.assertEqual((page["name"], page["notes"], page["new_notes"]), ("", 2, 2))
		page = source_text.put_together(product)
		html = page["html"]
		places = [
			html.index(words)
			for words in (
				"<h3>Read from the check-in photos</h3>",
				BARCODE,
				"<h3>Front of the pack</h3>",
				"INGCO CLAW HAMER 16oz",
				"Drop forged steel<br>Made in PRC",
				"<h3>Label or barcode, close up</h3>",
				"<p>HCH0016</p>",
				"<h3>Said at check-in</h3>",
				"Two came in each carton &amp; one spare.",
			)
		]
		self.assertEqual(places, sorted(places))
		self.assertNotIn("typed note", html)
		self.assertEqual((page["checked"], page["new_notes"], page["theirs"]), (False, 0, False))
		self.assertEqual(
			frappe.db.count("PIM Product Evidence", {"product_model": product, "kind": "Source text"}), 1
		)
		self.assertIsNone(source_text.checked_source_text(product))

	def test_a_person_corrects_it_and_checks_it_and_a_change_takes_the_check_away(self):
		product = self.from_photos()
		page = source_text.put_together(product)
		page = source_text.save(product, page["html"].replace("HAMER", "HAMMER"), page["seen"])
		self.assertEqual((page["checked"], page["theirs"]), (False, True))
		self.assertIsNone(source_text.checked_source_text(product))
		page = source_text.check(product, page["seen"])
		self.assertEqual((page["checked"], page["checked_by"]), (True, self.editor.full_name))
		words = source_text.checked_source_text(product)
		self.assertIn("Front of the pack\nINGCO CLAW HAMMER 16oz\nDrop forged steel\nMade in PRC", words)
		self.assertNotIn("<", words.replace("<new>", ""))
		# Saved again with the same words, it stays checked. A changed word takes the check away.
		page = source_text.save(product, page["html"], page["seen"])
		self.assertTrue(page["checked"])
		page = source_text.save(product, page["html"].replace("16oz", "16 oz"), page["seen"])
		self.assertEqual((page["checked"], page["checked_by"], page["checked_on"]), (False, "", ""))
		self.assertIsNone(source_text.checked_source_text(product))

	def test_putting_together_again_never_writes_over_a_persons_text(self):
		product = self.from_photos()
		page = source_text.put_together(product)
		page = source_text.save(product, page["html"].replace("HAMER", "HAMMER"), page["seen"])
		self.assertIn("Nothing new", source_text.put_together(product)["message"])
		self.read_note(product, SHEET)
		self.assertEqual(source_text.view(product)["new_notes"], 1)
		html = source_text.put_together(product)["html"]
		self.assertIn("HAMMER", html)
		later = html.index("<h2>Read later</h2>")
		self.assertLess(html.index("HAMMER"), later)
		self.assertLess(later, html.index("SAFETY DATA SHEET"))
		self.assertEqual(html.count("Front of the pack"), 1)
		self.assertIn("Nothing new", source_text.put_together(product)["message"])
		# Only when the person says so is it made anew from what was read.
		html = source_text.put_together(product, start_again=1)["html"]
		self.assertIn("HAMER", html)
		self.assertNotIn("Read later", html)
		self.assertIn("SAFETY DATA SHEET", html)

	def test_a_checked_text_is_not_written_over_either_and_an_untouched_one_is_made_anew(self):
		product = self.from_photos()
		source_text.put_together(product)
		self.read_note(product, SHEET)
		page = source_text.put_together(product)
		self.assertNotIn("Read later", page["html"])
		self.assertIn("SAFETY DATA SHEET", page["html"])
		source_text.check(product, page["seen"])
		self.read_note(product, "Second sheet.")
		page = source_text.put_together(product)
		self.assertIn("<h2>Read later</h2>", page["html"])
		self.assertFalse(page["checked"])

	def test_a_pasted_text_keeps_its_headings_and_loses_links_pictures_and_scripts(self):
		self.as_user(self.editor)
		page = source_text.save(
			self.product.name,
			'<h1>Drill</h1><p style="color:red">18 V <a href="https://example.test/x">here</a></p>'
			'<img src="https://example.test/a.png"><script>alert(1)</script><ul><li>Two batteries</li></ul>',
		)
		html = page["html"]
		for kept in ("<h2>Drill</h2>", "18 V here", "<li>Two batteries</li>"):
			self.assertIn(kept, html)
		for gone in ("<a", "<img", "script", "alert", "style", "example.test"):
			self.assertNotIn(gone, html)
		self.assertEqual(source_text.as_plain(html), "Drill\n18 V here\n- Two batteries")
		with self.assertRaisesRegex(frappe.ValidationError, "at most 40000"):
			source_text.save(self.product.name, "<p>" + "word " * 9000 + "</p>", page["seen"])

	def test_a_product_has_one_source_text(self):
		self.as_user(self.editor)
		source_text.save(self.product.name, "<p>The first.</p>")
		with self.assertRaisesRegex(frappe.ValidationError, "already has its source text"):
			frappe.get_doc(
				{
					"doctype": "PIM Product Evidence",
					"product_model": self.product.name,
					"kind": "Source text",
					"text": "A second one.",
				}
			).insert()

	def test_two_people_at_one_text(self):
		self.as_user(self.editor)
		page = source_text.save(self.product.name, "<p>As the editor read it.</p>")
		self.as_user(self.manager)
		source_text.save(self.product.name, "<p>As the manager corrected it.</p>", page["seen"])
		self.as_user(self.editor)
		for step in (
			source_text.check,
			lambda product, seen: source_text.save(product, "<p>Mine.</p>", seen),
		):
			with self.assertRaisesRegex(frappe.ValidationError, "changed this text while you had it open"):
				step(self.product.name, page["seen"])
		self.assertIn("manager corrected", source_text.view(self.product.name)["html"])


class TestWhoMay(SourceTextCase):
	def test_an_editor_and_a_manager_write_and_check_a_reviewer_reads(self):
		for user in (self.editor, self.manager):
			self.as_user(user)
			page = source_text.save(self.product.name, f"<p>Read by {user.first_name}.</p>")
			self.assertTrue(page["can_change"])
			page = source_text.check(self.product.name, page["seen"])
			self.assertEqual(page["checked_by"], user.full_name)
			frappe.delete_doc("PIM Product Evidence", page["name"], ignore_permissions=True)
		self.as_user(self.manager)
		page = source_text.save(self.product.name, "<p>What the pack says.</p>")
		self.as_user(self.reviewer)
		seen = source_text.view(self.product.name)
		self.assertEqual((seen["can_change"], seen["reads"], seen["sources"]), (False, False, []))
		self.assertIn("What the pack says.", seen["html"])
		for step in (
			lambda: source_text.save(self.product.name, "<p>Changed.</p>", page["seen"]),
			lambda: source_text.check(self.product.name, page["seen"]),
			lambda: source_text.put_together(self.product.name),
			lambda: source_text.sources(self.product.name),
			lambda: source_text.read(self.product.name, "[]"),
		):
			with self.assertRaises(frappe.PermissionError):
				step()
		self.assertFalse(source_text.view(self.product.name)["checked"])

	def test_the_check_is_written_by_the_button_and_by_nothing_else(self):
		self.as_user(self.editor)
		page = source_text.save(self.product.name, "<p>What the pack says.</p>")
		doc = frappe.get_doc("PIM Product Evidence", page["name"])
		doc.checked_by = self.editor.name
		doc.checked_on = frappe.utils.now_datetime()
		doc.save()
		self.assertFalse(source_text.view(self.product.name)["checked"])
		# A note is never a checked text.
		note = frappe.get_doc("PIM Product Evidence", self.note)
		note.checked_on = frappe.utils.now_datetime()
		note.save()
		self.assertIsNone(frappe.db.get_value("PIM Product Evidence", self.note, "checked_on"))


class TestReadingPicturesAndPapers(SourceTextCase):
	def setUp(self):
		super().setUp()
		self.as_user(self.editor)
		_add_picture(self, self.product.name)
		self.sheet = self.paper(self.product.name)
		page = source_text.sources(self.product.name)
		self.picture = next(row["evidence"] for row in page["sources"] if row["kind"] == "Picture")
		self.assertEqual(
			[(row["label"], row["read"]) for row in page["sources"]],
			[("data-sheet.pdf", False), ("Write-up Drill (Primary Image)", False)],
		)

	def start(self, *answers, evidence=None, **wishes):
		stand_in = StandIn(*answers)
		with patch.object(caller, "_post", stand_in), patch.object(caller, "_sleep", lambda seconds: None):
			page = source_text.read(
				self.product.name, json.dumps(evidence or [self.sheet, self.picture]), **wishes
			)
		return page, stand_in

	def test_each_ticked_picture_and_paper_is_read_into_its_own_note(self):
		page, stand_in = self.start(
			anthropic_ok({"text": SHEET, "could_not_read": ""}),
			anthropic_ok({"text": "TOTAL 18V", "could_not_read": "The corner is torn."}),
		)
		first, second = (call["body"] for call in stand_in.calls)
		self.assertEqual(first["system"], reading.SYSTEM_PROMPT)
		self.assertEqual(first["output_config"]["format"]["schema"], reading.ANSWER_SCHEMA)
		self.assertEqual([part["type"] for part in first["messages"][0]["content"]], ["text", "document"])
		self.assertEqual(first["messages"][0]["content"][0]["text"], "DOCUMENT: data-sheet.pdf. It follows.")
		self.assertEqual([part["type"] for part in second["messages"][0]["content"]], ["text", "image"])
		notes = {
			row.read_from: row
			for row in frappe.get_all(
				"PIM Product Evidence",
				filters={"product_model": self.product.name, "read_from": ["is", "set"]},
				fields=["read_from", "text", "source", "kind", "use_in_write_ups"],
			)
		}
		self.assertEqual(
			(notes[self.sheet].text, notes[self.sheet].source), (SHEET, "Read from data-sheet.pdf")
		)
		self.assertEqual((notes[self.picture].text, notes[self.picture].kind), ("TOTAL 18V", "Note"))
		self.assertEqual([row["read"] for row in page["sources"]], [True, True])
		self.assertEqual((page["new_notes"], page["reading"]["state"]), (2, ""))
		run = frappe.get_last_doc("PIM AI Run")
		self.assertEqual(
			(run.prompt_name, run.instructions),
			("source_reading", "Reading of pictures and papers, version 2026-12-26.1"),
		)
		self.assertEqual([row.status for row in run.products], ["Read", "Read"])
		self.assertIn("2 pictures and papers were read.", run.message)
		self.assertIn("The corner is torn.", run.products[1].message)
		self.assertGreater(run.cost, 0)
		html = source_text.put_together(self.product.name)["html"]
		self.assertIn("<h3>data-sheet.pdf</h3><p>SAFETY DATA SHEET</p>", html)
		self.assertIn("Section 2 | Hazards<br>- Flammable liquid and vapour", html)
		self.assertIn("<h3>Write-up Drill (Primary Image)</h3><p>TOTAL 18V</p>", html)
		# The suggestions of the simple page are not said to be written while papers are read.
		self.assertFalse(ai_page.suggestions(self.product.name)["writing"])

	def test_read_again_its_note_is_written_again(self):
		self.start(anthropic_ok({"text": "First reading.", "could_not_read": ""}), evidence=[self.sheet])
		self.start(anthropic_ok({"text": "Second reading.", "could_not_read": ""}), evidence=[self.sheet])
		notes = frappe.get_all("PIM Product Evidence", filters={"read_from": self.sheet}, pluck="text")
		self.assertEqual(notes, ["Second reading."])

	def test_a_prompt_from_the_library_and_typed_wishes_go_with_it(self):
		prompt = frappe.get_doc(
			{
				"doctype": "PIM AI Prompt",
				"title": "ST safety sheet",
				"use": prompts.READING_USE,
				"instructions": "Keep each section's heading.",
			}
		).insert(ignore_permissions=True)
		_page, stand_in = self.start(
			anthropic_ok({"text": SHEET, "could_not_read": ""}),
			evidence=[self.sheet],
			prompt=prompt.name,
			extra_instructions="Look for the flash point.",
		)
		system = stand_in.calls[0]["body"]["system"]
		self.assertTrue(system.startswith(reading.SYSTEM_PROMPT))
		self.assertIn("Keep each section's heading.", system)
		self.assertIn("Look for the flash point.", system)
		self.assertEqual(frappe.get_last_doc("PIM AI Run").prompt_title, "ST safety sheet")

	def test_one_that_fails_does_not_cost_the_other(self):
		page, _calls = self.start(
			anthropic_ok({"text": "", "could_not_read": "Nothing is printed on it."}),
			anthropic_ok({"text": "TOTAL 18V", "could_not_read": ""}),
		)
		self.assertEqual([row["read"] for row in page["sources"]], [False, True])
		self.assertEqual(page["reading"]["state"], "failed")
		self.assertIn("1 could not be read: No words could be read on it.", page["reading"]["message"])

	def test_a_busy_provider_keeps_it_waiting_and_a_second_start_is_refused(self):
		busy = [anthropic_error(529, "overloaded_error", "Overloaded") for _ in range(caller.TRIES)]
		page, _calls = self.start(*busy, evidence=[self.sheet])
		self.assertEqual(page["reading"]["state"], "reading")
		self.assertIn("tries again by itself", page["reading"]["message"])
		with self.assertRaisesRegex(frappe.ValidationError, "being read already"):
			self.start(evidence=[self.picture])

	def refused(self, words, **changes):
		runs = frappe.db.count("PIM AI Run")
		with self.assertRaisesRegex(frappe.ValidationError, words):
			self.start(**changes)
		self.assertEqual(frappe.db.count("PIM AI Run"), runs)

	def test_what_is_over_the_limits_is_refused_by_name_before_anything_is_sent(self):
		with patch.object(prompts, "LARGEST_DOCUMENT_BYTES", 100):
			self.refused("data-sheet.pdf cannot be read: The document is larger than 10 MB. Untick it")
		with patch.object(reading, "MAX_INPUT_TOKENS", 2000):
			self.refused("data-sheet.pdf cannot be read: It is too long to be read in one go")
		with self.assertRaisesRegex(frappe.ValidationError, "Tick the pictures and papers to read."):
			source_text.read(self.product.name, "[]")
		self.refused("no longer there", evidence=[self.note])
		self.refused("no longer there", evidence=[self.sheet, "PIM-EVI-NONE"])
		self.refused("Tick at most 12", evidence=[f"PIM-EVI-{at}" for at in range(13)])

	def test_with_the_ai_off_nothing_is_read(self):
		self.switch_on(enabled=0)
		self.as_user(self.editor)
		page = source_text.view(self.product.name)
		self.assertEqual((page["reads"], page["sources"], page["prompts"]), (False, [], []))
		self.refused("switched off")
		# The text can still be written and checked by hand.
		page = source_text.save(self.product.name, "<p>Typed from the pack.</p>")
		self.assertTrue(source_text.check(self.product.name, page["seen"])["checked"])


class TestLaterWork(SourceTextCase):
	"""Later runs are given the checked text, and never one that nobody has checked."""

	def test_a_write_up_gets_the_checked_text_first_and_not_an_unchecked_one(self):
		self.as_user(self.editor)
		product = self.product.name
		sheet = self.paper(product, "sheet 1.pdf")
		as_it_was, _run = self.write_up(product)
		note = self.read_note(product, source=sheet)
		with_the_note, _run = self.write_up(product)
		page = source_text.put_together(product)
		page = source_text.save(product, page["html"].replace("keyless", "keyless, checked"), page["seen"])
		unchecked, run = self.write_up(product)
		# Nobody has checked it: the request is what it was without it.
		self.assertEqual(unchecked, with_the_note)
		self.assertEqual(unchecked[:-1], as_it_was)
		self.assertNotIn("stands in its place", run.products[0].message or "")
		page = source_text.check(product, page["seen"])
		checked, run = self.write_up(product)
		self.assertEqual(checked[:2], as_it_was[:2])
		self.assertTrue(checked[2].startswith("[E1] Source text, checked by a person"))
		self.assertIn("\n<<<\nsheet 1.pdf\nChuck", checked[2])
		self.assertIn("Chuck: 13 mm keyless, checked.", checked[2])
		# The rest of the evidence follows it; the note it was put together from stays behind.
		self.assertEqual([part[:4] for part in checked[3:]], ["[E2]", "[E3]", "[E4]"])
		self.assertEqual(checked[5], "[E4] Document. The document follows.")
		self.assertIn("TOTAL cordless drill 18V", checked[3])
		self.assertNotIn("Chuck: 13 mm keyless.", "".join(checked))
		self.assertIn(
			f"{note} was left out: The checked source text stands in its place.", run.products[0].message
		)
		self.assertEqual(run.products[0].evidence.split(",")[0], page["name"])
		# Unticked, it is left out like any evidence, and its note goes again.
		evidence_service.set_use_in_write_ups(page["name"], 0)
		unticked, _run = self.write_up(product)
		self.assertEqual(unticked, with_the_note)

	def test_a_value_read_from_the_checked_text_names_it(self):
		self.as_user(self.editor)
		self.checked(self.product.name)
		stand_in = StandIn(anthropic_ok(good_answer()))
		with patch.object(caller, "_post", stand_in):
			page = ai_page.ask(self.product.name)
		self.assertIn("Source text, checked by a person", json.dumps(stand_in.calls[0]["body"]["messages"]))
		title = next(row for row in page["rows"] if row["box"] == "text.title")
		self.assertEqual(title["read_from"][0]["label"], "Put together from what was read")

	def test_a_money_amount_in_the_checked_text_does_not_leave(self):
		self.as_user(self.editor)
		self.checked(self.product.name, "Sold at GHS 250 in most shops. Rated 18 V.")
		parts, run = self.write_up(self.product.name)
		self.assertNotIn("250", parts[2])
		self.assertIn(prompts.AMOUNT_REMOVED, parts[2])
		self.assertIn("18 V", parts[2])
		self.assertIn("1 money amount was taken out", run.products[0].message)

	def local_words(self, place):
		stand_in = StandIn(anthropic_ok(LOCAL_ANSWER))
		with patch.object(caller, "_post", stand_in):
			local_text.suggest(self.product.name, "fr", place)
		return stand_in.calls[0]["body"]

	def test_words_for_a_place_get_it_with_the_versions_and_what_it_is_sold_as(self):
		if not frappe.db.exists("Country", "Togo"):
			frappe.get_doc({"doctype": "Country", "country_name": "Togo", "code": "tg"}).insert()
		place = (
			frappe.get_doc(
				{
					"doctype": "PIM Place",
					"place_name": "ST Togo",
					"place_kind": "Country",
					"country": "Togo",
					"languages": [{"locale": "fr"}],
				}
			)
			.insert()
			.name
		)
		for size in (10, 13):
			item = make_item(f"ST-DRILL-{size}")
			sku = make_sku(
				self.product.name,
				item.name,
				variant_values=[{"attribute": "aiw_size", "value_integer": size}],
			)
			make_offer(f"st-each-{size}", sku.name, "1 piece")
		make_offer("st-box-13", sku.name, "Box of 6", quantity=6, base_uom=item.stock_uom)
		self.as_user(self.editor)
		as_it_was = self.local_words(place)
		note = self.read_note(self.product.name)
		page = source_text.put_together(self.product.name)
		self.assertEqual(self.local_words(place), as_it_was)
		source_text.check(self.product.name, page["seen"])
		body = self.local_words(place)
		self.assertEqual(body["system"], as_it_was["system"])
		sent = body["messages"][0]["content"][0]["text"]
		before = as_it_was["messages"][0]["content"][0]["text"]
		added = (
			"- Versions it comes in: 10; 13\n"
			f"- Sold as: 1 piece; Box of 6 (6 {item.stock_uom})\n"
			"- What its pack and papers say, read and checked by a person:\n<<<\n"
		)
		self.assertIn(added, sent)
		self.assertIn("Chuck: 13 mm keyless.\n>>>\n\nMAIN TEXT IN", sent)
		# Everything else is as it was, and no code of an item or an offer goes out.
		start, end = sent.index(added), sent.index(">>>\n") + 4
		self.assertEqual(sent[:start] + sent[end:], before)
		for code in ("ST-DRILL", "st-each", "st-box", note):
			self.assertNotIn(code, sent)
		self.assertEqual(
			source_text.checked_source_text(self.product.name, for_a_run=True)[-21:], "Chuck: 13 mm keyless."
		)
		evidence_service.set_use_in_write_ups(page["name"], 0)
		self.assertEqual(self.local_words(place), as_it_was)
		self.assertIsNone(source_text.checked_source_text(self.product.name, for_a_run=True))
		self.assertTrue(source_text.checked_source_text(self.product.name))

	def test_the_evidence_window_says_that_an_unchecked_text_is_not_sent(self):
		self.as_user(self.editor)
		page = source_text.save(self.product.name, "<p>What the pack says.</p>")
		window = evidence_service.product_evidence(self.product.name)
		row = next(row for row in window["evidence"] if row.kind == "Source text")
		self.assertTrue(row.summary.startswith("Not checked yet, so it is not sent:"))
		self.assertEqual(window["chosen"], 2)
		self.assertEqual(proposals.write_up_state(self.product.name)["chosen"], 2)
		source_text.check(self.product.name, page["seen"])
		window = evidence_service.product_evidence(self.product.name)
		self.assertEqual(window["chosen"], 3)
		row = next(row for row in window["evidence"] if row.kind == "Source text")
		self.assertEqual(row.summary, "What the pack says.")


class TestIsItInTheSource(SourceTextCase):
	"""Plain code looks for a suggested value's words in the sources it names. It only says so."""

	def test_words_are_compared_without_capitals_spacing_and_units(self):
		for value, text in (
			("Cream", "Label on the box: 18 V, colour CREAM."),
			("18", "Rated 18V"),
			("18 Volt", "18 V"),
			("1.5", "Weight 1,5 kg"),
			("1.50", "1.5 kg"),
			("1250", "1,250 pieces"),
			("Crème", "creme"),
			("Stainless steel", "steel, stainless"),
			("Yes", "Nothing about it"),
			("", "anything"),
		):
			self.assertTrue(in_source.found(value, text), (value, text))
		for value, text in (
			("24", "Rated 18 V"),
			("18", "Rated 180 V"),
			("1.5", "15 kg"),
			("Steel", "Stainless body"),
			("Cream", ""),
		):
			self.assertFalse(in_source.found(value, text), (value, text))

	def proposed(self, **changes):
		answer = good_answer()
		answer.update(changes)
		stand_in = StandIn(anthropic_ok(answer))
		with patch.object(caller, "_post", stand_in), patch.object(caller, "_sleep", lambda seconds: None):
			result = proposals.start_write_up(self.product.name)
		return self.proposal_of(result)

	def marks(self, proposal):
		view = decisions.proposal_view(proposal.name)
		self.assertFalse(any(row["not_found"] for row in view["values"] if row["target"] != proposals.SPEC))
		return {row["label"]: row["not_found"] for row in view["values"] if row["target"] == proposals.SPEC}

	def test_a_value_that_is_not_in_its_source_is_marked_and_stays(self):
		self.as_user(self.editor)
		# The box label says 18 V and cream. The shop's text names steel, and no plastic.
		marks = self.marks(self.proposed())
		self.assertEqual((marks["Voltage"], marks["Colour"], marks["Material"]), (False, False, True))
		wrong = [dict(row) for row in good_answer()["specifications"]]
		next(row for row in wrong if row["attribute"] == "aiw_voltage")["value"] = "24"
		proposal = self.proposed(specifications=wrong)
		self.assertTrue(self.marks(proposal)["Voltage"])
		# The value is all there, on the simple page too, and a person may still decide on it.
		page = ai_page.suggestions(self.product.name)
		tip = next(tip for tip in page["rows"] if tip["label"] == "Voltage")
		self.assertEqual((tip["not_found"], "24" in tip["value"]), (True, True))
		colour = next(tip for tip in page["rows"] if tip["label"] == "Colour")
		self.assertIs(colour["not_found"], False)
		# An electrical rating is a PIM Manager's to accept, marked or not.
		self.as_user(self.manager)
		decisions.decide(proposal.name, tip["row"], decisions.ACCEPT, note="Read on the motor plate.")
		view = decisions.proposal_view(proposal.name)
		decided = next(row for row in view["values"] if row["row"] == tip["row"])
		# Once a person has answered, the mark has done its work.
		self.assertEqual((decided["decision"], decided["not_found"]), ("Accepted", False))

	def test_a_picture_nobody_has_read_gives_no_mark_and_a_read_one_does(self):
		self.as_user(self.editor)
		_add_picture(self, self.product.name)
		page = source_text.sources(self.product.name)
		picture = next(row["evidence"] for row in page["sources"] if row["kind"] == "Picture")
		texts = in_source.texts_of([picture, self.note])
		self.assertIsNone(texts[picture])
		# The value may be on the picture: nothing can be said.
		self.assertFalse(in_source.not_found("24", [picture], texts))
		self.assertFalse(in_source.not_found("24", [picture, self.note], texts))
		self.assertTrue(in_source.not_found("24", [self.note], texts))
		self.assertFalse(in_source.not_found("18", [self.note], texts))
		source_text.keep_reading(self.product.name, picture, {"text": "TOTAL 18V cordless"})
		texts = in_source.texts_of([picture])
		self.assertTrue(in_source.not_found("24", [picture], texts))
		self.assertFalse(in_source.not_found("18", [picture], texts))
		self.assertFalse(in_source.not_found("24", [], texts))

	def test_the_checked_source_text_is_looked_into_without_its_tags(self):
		self.as_user(self.editor)
		page = source_text.save(
			self.product.name, "<h3>Label</h3><p>Chuck: <strong>13</strong> mm keyless</p>"
		)
		texts = in_source.texts_of([page["name"]])
		self.assertFalse(in_source.not_found("13", [page["name"]], texts))
		self.assertFalse(in_source.not_found("Keyless", [page["name"]], texts))
		self.assertTrue(in_source.not_found("strong", [page["name"]], texts))
