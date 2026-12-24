# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Voice notes with the photos of a check-in (D47). No test calls a provider."""

import frappe

from cetech_pim.services import check_in, voice_notes
from cetech_pim.services.ai import voice, waiting
from cetech_pim.tests.test_ai_writeups import FakeResponse, StandIn, caller, patch, settings
from cetech_pim.tests.test_check_in import CheckInCase


class VoiceStandIn(StandIn):
	def __call__(self, url, headers, body, timeout, files=None):
		answer = super().__call__(url, headers, body, timeout)
		self.calls[-1]["files"] = files
		return answer


def heard(text, seconds=30):
	return FakeResponse(200, {"text": text, "usage": {"type": "duration", "seconds": seconds}})


class TestVoiceNotes(CheckInCase):
	def setUp(self):
		super().setUp()
		self.switch(1)
		self.switch_on(provider=settings.OPENAI)
		self.sounds = 0

	def switch(self, on):
		frappe.db.set_single_value("PIM Settings", voice_notes.SWITCH, on)

	def recording(self, name, kind="webm", size=20000):
		self.sounds += 1
		return (
			frappe.get_doc(
				{
					"doctype": "File",
					"file_name": f"voice-note-{self.sounds}.{kind}",
					"content": bytes([self.sounds]) * size,
					"is_private": 1,
					"attached_to_doctype": "PIM Check In",
					"attached_to_name": name,
				}
			)
			.insert()
			.name
		)

	def say(self, name, *responses, seconds=30, **file):
		stand_in = VoiceStandIn(*responses)
		with patch.object(caller, "_post", stand_in), patch.object(caller, "_sleep", lambda seconds: None):
			page = voice_notes.add(name, self.recording(name, **file), seconds)
		return page["voice"], stand_in

	def test_switched_off_the_page_and_the_product_are_as_before(self):
		self.switch(0)
		self.switch_on(enabled=0)
		name, page = self.taken("pack_front")
		self.assertNotIn("voice", page)
		with self.assertRaisesRegex(frappe.ValidationError, "switched off"):
			voice_notes.add(name, self.recording(name))
		made = check_in.make_product(name, "Quiet Hammer", self.family.name)
		self.assertFalse(
			frappe.db.exists("PIM Product Evidence", {"product_model": made["name"], "kind": "Note"})
		)
		# It starts off.
		self.assertEqual(frappe.get_meta("PIM Settings").get_field(voice_notes.SWITCH).default, "0")

	def test_openai_writes_it_down_and_the_words_go_to_the_product(self):
		name, _page = self.taken("pack_front")
		note, sent = self.say(name, heard("Forty eight hammers, wooden handle.", seconds=60))
		self.assertEqual((note["state"], note["words"]), ("Written", "Forty eight hammers, wooden handle."))
		call = sent.calls[0]
		self.assertEqual(call["url"], caller.OPENAI_VOICE_URL)
		self.assertEqual(call["body"], {"model": "gpt-transcribe", "prompt": voice.ABOUT})
		self.assertEqual(call["files"]["file"][0], "note.webm")
		self.assertNotIn("Content-Type", call["headers"])
		run = frappe.get_last_doc("PIM AI Run")
		self.assertEqual(
			(run.status, run.model, run.message),
			("Finished", "gpt-transcribe", "The voice note was written down."),
		)
		self.assertAlmostEqual(run.cost, 0.0045)
		self.assertEqual(run.reserved, 0)
		# The reading of the photos is not touched by it.
		self.assertEqual(check_in.state(name)["read_state"], "Not read")
		self.switch_on(enabled=0)
		made = check_in.make_product(name, "Said Hammer", self.family.name)
		note = frappe.db.get_value(
			"PIM Product Evidence", {"product_model": made["name"], "kind": "Note"}, ["text", "source"]
		)
		self.assertEqual(note, ("Forty eight hammers, wooden handle.", "Said at check-in"))
		self.assertEqual(self.recordings(name), 0)

	def recordings(self, name):
		return frappe.db.count("File", {"attached_to_name": name, "file_name": ["like", "voice-note%"]})

	def test_without_openai_a_person_listens_and_types(self):
		for changes in ({"provider": settings.ANTHROPIC}, {"provider": settings.OPENAI, "enabled": 0}):
			self.switch_on(**changes)
			name, _page = self.taken("pack_front")
			note, sent = self.say(name)
			self.assertEqual((note["state"], note["writes"], sent.calls), ("", False, []))
			page = voice_notes.save_words(name, " Two sizes in one box ")
			self.assertEqual(page["voice"]["words"], "Two sizes in one box")

	def test_what_a_person_typed_is_not_replaced(self):
		name, _page = self.taken("pack_front")
		self.say(name, heard("First"))
		voice_notes.save_words(name, "Typed")
		url = frappe.db.get_value("PIM Check In", name, "voice_url")
		voice_notes.take_words(name, url, "Heard")
		self.assertEqual(check_in.state(name)["voice"]["words"], "Typed")
		voice_notes.take_words(name, "/private/files/an-older-one.webm", "Older")
		self.assertEqual(check_in.state(name)["voice"]["words"], "Typed")

	def test_a_new_note_takes_the_place_of_the_old_and_can_be_removed(self):
		name, _page = self.taken("pack_front")
		self.say(name, heard("First"))
		note, _sent = self.say(name, heard("Second"))
		self.assertEqual((note["words"], self.recordings(name)), ("Second", 1))
		self.assertEqual(voice_notes.remove(name)["voice"]["words"], "")
		self.assertEqual(self.recordings(name), 0)

	def test_a_busy_provider_is_waited_for_and_a_product_made_meanwhile_gets_the_words(self):
		name, _page = self.taken("pack_front")
		busy = [FakeResponse(503, {"error": {"message": "Overloaded"}}) for _ in range(caller.TRIES)]
		note, _sent = self.say(name, *busy)
		self.assertEqual(note["state"], "Writing")
		self.assertIn("tries again by itself", note["message"])
		self.assertEqual(check_in.state(name)["read_message"], "")
		run = frappe.get_last_doc("PIM AI Run")
		with patch("cetech_pim.services.check_in._suggest", return_value=False):
			made = check_in.make_product(name, "Late Hammer", self.family.name)
		with patch.object(caller, "_post", VoiceStandIn(heard("It came late."))):
			waiting._carry_on(run, settings.load_settings())
		run.reload()
		self.assertEqual((run.status, run.model), ("Finished", "gpt-transcribe"))
		self.assertTrue(
			frappe.db.exists("PIM Product Evidence", {"product_model": made["name"], "text": "It came late."})
		)

	def test_a_refusal_silence_and_the_limits_are_said_plainly(self):
		name, _page = self.taken("pack_front")
		note, _sent = self.say(name, FakeResponse(401, {"error": {"message": "bad key"}}))
		self.assertEqual(note["state"], "Could not write")
		self.assertIn("did not accept the key", note["message"])
		note, _sent = self.say(name, heard(" "))
		self.assertIn("No words were heard", note["message"])
		self.switch_on(provider=settings.OPENAI, monthly_limit=0.0001)
		note, sent = self.say(name)
		self.assertEqual((note["state"], sent.calls), ("Could not write", []))
		self.assertIn("limit", note["message"])

	def test_the_most_a_recording_can_cost_is_held_not_what_the_page_says(self):
		sound = voice.Recording("note.webm", b"0" * 90000, "audio/webm", voice.MODEL, 0.0045, 1)
		self.assertAlmostEqual(sound.most_cost, 0.009)

	def test_only_a_short_recording_of_this_check_in_is_taken(self):
		name, _page = self.taken("pack_front")
		other, _page = self.taken("pack_front")
		for file in (
			self.recording(other),
			self.recording(name, kind="txt"),
			self.recording(name, size=voice_notes.MOST_BYTES + 1),
		):
			with self.assertRaises(frappe.ValidationError):
				voice_notes.add(name, file)
		file = self.recording(name)
		self.as_user(self.viewer)
		with self.assertRaises(frappe.PermissionError):
			voice_notes.add(name, file)
