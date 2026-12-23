# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""What the PIM learned from Matlao's AI (D38), against the stand-in provider: runs that wait and
carry on, the key check, spending by use, search phrases, and which texts the AI wrote."""

import json
from unittest.mock import patch

import frappe
import requests
from frappe.utils import add_to_date, now_datetime

from cetech_pim import hooks
from cetech_pim.pim.doctype.pim_ai_run.pim_ai_run import WRITER_FLAG
from cetech_pim.services import search_phrases
from cetech_pim.services.ai import caller, decisions, key_check, page, prompts, proposals, settings, waiting
from cetech_pim.services.ai.written import written_with_ai
from cetech_pim.services.locales import primary_locale
from cetech_pim.tests.test_ai_writeups import (
	STAND_IN_KEY,
	StandIn,
	WriteUpCase,
	anthropic_error,
	anthropic_ok,
	good_answer,
	openai_error,
	openai_ok,
)


def busy():
	return [anthropic_error(529, "overloaded_error", "Overloaded") for _ in range(caller.TRIES)]


class TestWaiting(WriteUpCase):
	def change(self, run, **values):
		frappe.db.set_value("PIM AI Run", run.name, values, update_modified=False)

	def carry_on(self, stand_in):
		with patch.object(caller, "_post", stand_in), patch.object(caller, "_sleep", lambda seconds: None):
			waiting.carry_on()

	def wait_for(self, *answers, products=None):
		run = self.run_doc(self.run_with(StandIn(*answers), products))
		self.assertEqual(run.status, waiting.WAITING)
		return run

	def test_it_is_tried_every_few_minutes(self):
		self.assertIn(
			"cetech_pim.services.ai.waiting.carry_on", hooks.scheduler_events["cron"]["*/5 * * * *"]
		)

	def test_a_run_waits_and_carries_on_as_the_person_who_started_it(self):
		self.as_user(self.editor)
		run = self.wait_for(*busy())
		frappe.set_user("Administrator")
		self.assertEqual((run.products[0].status, run.reserved), ("Waiting", 0))
		self.assertIn("tries again by itself", run.message)
		self.assertGreater(run.carry_on_after, now_datetime())
		self.assertFalse(run.finished_on)
		state = page.suggestions(self.product.name)
		self.assertTrue(state["writing"])
		self.assertEqual(state["waits"], waiting.for_staff())
		self.assertNotIn("Start again", run.message)
		self.assertIn("Overloaded", run.message)
		# Not before its time.
		self.carry_on(StandIn())
		self.change(run, carry_on_after=add_to_date(now_datetime(), minutes=-1))
		who = []

		def answer(*args):
			who.append(frappe.session.user)
			return anthropic_ok(good_answer())

		self.carry_on(answer)
		self.assertEqual(who, [self.editor.name])
		self.assertEqual(frappe.session.user, "Administrator")
		run.reload()
		self.assertEqual((run.status, run.products[0].status), ("Finished", "Proposal made"))
		self.assertFalse(run.carry_on_after)
		self.assertEqual(page.suggestions(self.product.name)["waits"], "")

	def test_what_was_done_before_the_wait_is_kept(self):
		from cetech_pim.services import evidence as evidence_service

		evidence_service.add_evidence(self.other.name, "note", text="A saw for wood.")
		run = self.wait_for(
			anthropic_ok(good_answer()), *busy(), products=[self.product.name, self.other.name]
		)
		self.assertEqual([row.status for row in run.products], ["Proposal made", "Waiting"])
		self.change(run, carry_on_after=now_datetime())
		stand_in = StandIn(anthropic_ok(good_answer()))
		self.carry_on(stand_in)
		self.assertEqual(len(stand_in.calls), 1)
		run.reload()
		self.assertEqual([row.status for row in run.products], ["Proposal made", "Proposal made"])

	def test_each_wait_is_longer_and_after_two_days_it_ends(self):
		run = self.wait_for(*busy())
		waits = []
		for _again in range(6):
			self.change(run, carry_on_after=now_datetime())
			self.carry_on(StandIn(*busy()))
			run.reload()
			waits.append(round((run.carry_on_after - now_datetime()).total_seconds() / 60))
		self.assertEqual(waits, [20, 40, 80, 160, 240, 240])
		self.change(run, carry_on_after=now_datetime(), started_on=add_to_date(now_datetime(), hours=-49))
		self.carry_on(StandIn(*busy()))
		run.reload()
		self.assertEqual((run.status, run.products[0].status), ("Finished", "Failed"))
		self.assertIn("busy", run.products[0].message)

	def test_an_account_without_credit_and_no_connection_wait_a_wrong_key_does_not(self):
		self.switch_on(settings.OPENAI)
		run = self.wait_for(openai_error(429, "insufficient_quota", "You exceeded your current quota."))
		self.assertIn("billing", run.message)

		def unreachable(*args):
			raise requests.exceptions.ConnectionError()

		self.assertEqual(self.run_doc(self.run_with(unreachable)).status, waiting.WAITING)
		wrong = self.run_doc(self.run_with(StandIn(openai_error(401, "invalid_api_key", "Incorrect key."))))
		self.assertEqual((wrong.status, wrong.products[0].status), ("Finished", "Failed"))

	def test_nothing_is_sent_while_switched_off_and_the_limit_still_holds(self):
		run = self.wait_for(*busy())
		self.change(run, carry_on_after=now_datetime())
		self.switch_on(enabled=0)
		self.carry_on(StandIn())
		run.reload()
		self.assertEqual(run.status, waiting.WAITING)
		self.switch_on(monthly_limit=0.001)
		self.carry_on(StandIn())
		run.reload()
		self.assertEqual(run.status, "Stopped at the limit")

	def test_it_ends_when_the_person_may_no_longer_start_write_ups(self):
		self.as_user(self.editor)
		run = self.wait_for(*busy())
		frappe.set_user("Administrator")
		self.change(run, carry_on_after=now_datetime())
		frappe.db.set_value("User", self.editor.name, "enabled", 0)
		self.carry_on(StandIn())
		run.reload()
		self.assertEqual((run.status, run.products[0].status), ("Failed", "Not started"))

	def test_a_run_whose_worker_was_stopped_is_picked_up(self):
		run = self.wait_for(*busy())
		self.change(
			run,
			status="Running",
			reserved=0.5,
			carry_on_after=None,
			modified=add_to_date(now_datetime(), hours=-6),
		)
		self.carry_on(StandIn(anthropic_ok(good_answer())))
		run.reload()
		self.assertEqual((run.status, run.reserved), ("Finished", 0))


class TestKeyCheckAndSpending(WriteUpCase):
	def check(self, stand_in):
		with patch.object(caller, "_post", stand_in), patch.object(caller, "_sleep", lambda seconds: None):
			return key_check.check()

	def test_a_manager_checks_the_key_with_one_short_question(self):
		self.switch_on(settings.OPENAI)
		self.as_user(self.manager)
		stand_in = StandIn(openai_ok({"ready": "yes"}, tokens_in=60, tokens_out=20))
		result = self.check(stand_in)
		self.assertTrue(result["works"], result)
		self.assertEqual((result["provider"], result["model"]), ("OpenAI", "gpt-6-luna"))
		self.assertEqual(len(stand_in.calls), 1)
		self.assertNotIn("Write-up Drill", json.dumps(stand_in.calls[0]["body"]))
		self.assertEqual(settings.spending_by_use()[0]["use"], "Key check")

	def test_what_is_wrong_is_said_at_once(self):
		self.switch_on(settings.OPENAI)
		for answer, words in (
			(openai_error(401, "invalid_api_key", f"Incorrect API key {STAND_IN_KEY}"), "key"),
			(openai_error(404, "model_not_found", "No such model"), "model"),
			(openai_error(429, "insufficient_quota", "You exceeded your current quota."), "billing"),
		):
			result = self.check(StandIn(answer))
			self.assertFalse(result["works"])
			self.assertIn(words, result["message"])
			self.assertNotIn(STAND_IN_KEY, result["message"])
		self.assertFalse(
			frappe.db.exists("PIM AI Run", {"status": waiting.WAITING, "prompt_name": "key_check"})
		)

	def test_it_sends_nothing_while_switched_off_and_is_a_managers(self):
		self.switch_on(enabled=0)
		with self.assertRaises(frappe.ValidationError):
			self.check(StandIn())
		self.switch_on()
		self.as_user(self.editor)
		with self.assertRaises(frappe.PermissionError):
			self.check(StandIn())
		with self.assertRaises(frappe.PermissionError):
			settings.spending_by_use()


class TestSearchPhrases(WriteUpCase):
	def add(self, lines, language="en", country=None):
		return search_phrases.add_many(lines, language, "Google Keyword Planner", "2026-12-01", country)

	def test_pasted_lines_are_read(self):
		lines, skipped = search_phrases.read_lines(
			"Keyword\tAvg. monthly searches\ncordless drill\t1,900\ndrill price\tGHS\t1K \u2013 10K\n"
			"10 mm drill bit\nsaw;320\nSaw;400\n!!!\n\n"
		)
		self.assertEqual(
			lines, [("cordless drill", 1900), ("drill price", 1000), ("10 mm drill bit", 0), ("Saw", 400)]
		)
		self.assertEqual(skipped, 1)

	def test_an_editor_adds_them_and_a_viewer_does_not(self):
		self.as_user(self.editor)
		self.assertEqual(self.add("aiw drill\t5")["added"], 1)
		self.assertEqual(self.add("aiw drill\t9"), {"added": 0, "changed": 1, "skipped": 0})
		self.assertEqual(frappe.db.get_value("PIM Search Phrase", {"phrase": "aiw drill"}, "searches"), 9)
		self.assertEqual(self.add("aiw drill\t9", language="English")["changed"], 1)  # its name, typed
		self.as_user(self.viewer)
		with self.assertRaises(frappe.PermissionError):
			self.add("other")

	def test_only_phrases_that_fit_the_product_are_used(self):
		# The product is "Write-up Drill" of the family "Write-up Drills".
		self.add(
			"write up drill price in ghana\t90\nwrite up drills\t50\npaint\t900\ndrill oil can\t70",
			country="Ghana",
		)
		self.add("write up drill togo\t10", country="Togo")
		self.add("perceuse\t10", language="fr")
		found = [row.phrase for row in search_phrases.for_product(self.product.name, "en")]
		self.assertEqual(found, ["write up drill price in ghana", "write up drills", "write up drill togo"])
		ghana = [row.phrase for row in search_phrases.for_product(self.product.name, "en", "Ghana")]
		self.assertNotIn("write up drill togo", ghana)

	def test_the_write_up_is_given_them(self):
		request = prompts.build_request(self.product.name, settings.load_settings())
		self.assertNotIn("SEARCH PHRASES", request.parts[0]["text"])
		self.add("write up drill\t90")
		request = prompts.build_request(self.product.name, settings.load_settings())
		self.assertIn(
			"SEARCH PHRASES (language: phrases):\n- " + primary_locale() + ": write up drill",
			request.parts[0]["text"],
		)


class TestWrittenWithAI(WriteUpCase):
	def test_an_accepted_text_counts_until_a_person_writes_it_afresh(self):
		proposal = self.proposal_of(self.run_with(StandIn(anthropic_ok(good_answer()))))
		texts = {
			"title": "Total 18V Cordless Drill - For Wood and Metal",
			"short_description": "A cordless drill for drilling wood and metal.",
		}
		product = self.product.name
		self.assertEqual(written_with_ai(product, texts), [])  # nothing accepted yet
		self.as_user(self.manager)
		title = self.value(proposal, "Title (English)")
		short = self.value(proposal, "Short description (English)")
		decisions.decide(proposal.name, title.name, "accept", note="On the label")
		decisions.decide(proposal.name, short.name, "refuse")
		self.assertEqual(written_with_ai(product, texts), ["title"])
		touched = {"title": "Total 18V Cordless Drill - for Wood, Metal"}
		self.assertEqual(written_with_ai(product, touched), ["title"])
		self.assertEqual(written_with_ai(product, {"title": "Drill you can take anywhere"}), [])
		self.assertEqual(written_with_ai(product, {"title": ""}), [])


class TestDeletedMeanwhile(WriteUpCase):
	def test_a_run_whose_photos_were_deleted_sends_nothing(self):
		run = frappe.get_doc(
			{
				"doctype": "PIM AI Run",
				"status": "Waiting",
				"started_by": "Administrator",
				"started_on": now_datetime(),
				"prompt_name": "photo_reading",
				"products": [{"status": "Waiting"}],
			}
		)
		run.flags[WRITER_FLAG] = True
		run.insert(ignore_permissions=True)
		with patch.object(caller, "_post", StandIn()):
			proposals.run_write_ups(run.name)
		run.reload()
		self.assertEqual(run.products[0].status, "Left out")
