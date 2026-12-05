# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The write-up screens after the checker's look on 30 Nov 2026 (lane 4, faults 1 to 6 and the
wording rows W32 to W46). Against the stand-in provider of `test_ai_writeups`: no test reaches a
provider, and write-ups are switched on only inside each test's own transaction."""

import frappe

from cetech_pim.services import evidence as evidence_service
from cetech_pim.services import picture_copies
from cetech_pim.services.ai import decisions, prompts, proposals, risk
from cetech_pim.tests.test_ai_writeups import StandIn, WriteUpCase, _add_picture, anthropic_ok, good_answer


def text(field, value, evidence=("E1",), mark="none"):
	return {"field": field, "value": value, "evidence": list(evidence), "risk": mark}


def answer(texts=(), questions=()):
	return {
		"texts": list(texts),
		"specifications": [],
		"google_category": {"id": "", "evidence": []},
		"questions": list(questions),
	}


class ScreenCase(WriteUpCase):
	def propose(self, data):
		return self.proposal_of(self.run_with(StandIn(anthropic_ok(data))))

	def row(self, proposal, label):
		return self.value(frappe.get_doc("PIM AI Proposal", proposal.name), label)

	def decide(self, proposal, label, decision, **values):
		return decisions.decide(proposal.name, self.row(proposal, label).name, decision, **values)

	def shown(self, view, label):
		return next(value for value in view["values"] if value["label"] == label)

	def content(self, field, locale="en-GH"):
		return frappe.db.get_value(
			"PIM Localized Content", {"product_model": self.product.name, "locale": locale}, field
		)


class TestTextAndTags(ScreenCase):
	"""Fault 2 and W32: a long description is formatted; a plain box never receives a tag."""

	def setUp(self):
		super().setUp()
		self.proposal = self.propose(
			answer(
				[
					text(
						"short_description", "<p>A cordless drill for <strong>wood</strong> &amp; metal.</p>"
					),
					text(
						"long_description",
						'<p class="x" onclick="steal()">A drill.</p><img src="https://example.com/t.png">'
						"<ul><li><strong>Chuck:</strong> steel</li></ul><script>alert(1)</script>",
					),
				]
			)
		)

	def test_the_providers_tags_are_taken_out_of_a_short_description(self):
		short = self.row(self.proposal, "Short description (English)")
		self.assertEqual(short.proposed_value, "A cordless drill for wood & metal.")
		self.as_user(self.editor)
		self.decide(self.proposal, "Short description (English)", "accept")
		self.assertEqual(self.content("short_description"), "A cordless drill for wood & metal.")

	def test_a_long_description_is_shown_formatted_and_cleaned(self):
		self.as_user(self.editor)
		value = self.shown(decisions.proposal_view(self.proposal.name), "Long description (English)")
		self.assertTrue(value["rich"])
		self.assertIn("<ul><li><strong>Chuck:</strong> steel</li></ul>", value["proposed_html"])
		for unwanted in ("<img", "onclick", "class=", "<script", "steal"):
			self.assertNotIn(unwanted, value["proposed_html"])
		self.decide(self.proposal, "Long description (English)", "accept")
		self.assertIn("<li><strong>Chuck:</strong> steel</li>", self.content("long_description"))
		value = self.shown(decisions.proposal_view(self.proposal.name), "Long description (English)")
		self.assertIn("<li><strong>Chuck:</strong> steel</li>", value["current_html"])
		self.assertIn("<li><strong>Chuck:</strong> steel</li>", value["final_html"])

	def test_tags_typed_in_change_do_not_reach_a_plain_box(self):
		self.as_user(self.editor)
		self.decide(
			self.proposal,
			"Short description (English)",
			"change",
			value="<b>Cordless</b> drill.<br>For wood.",
		)
		self.assertEqual(self.content("short_description"), "Cordless drill.\nFor wood.")

	def test_a_proposal_kept_with_tags_before_is_shown_and_put_on_as_text(self):
		short = self.row(self.proposal, "Short description (English)")
		frappe.db.set_value("PIM AI Proposed Value", short.name, "proposed_value", "<p>Old <b>tags</b></p>")
		self.as_user(self.editor)
		value = self.shown(decisions.proposal_view(self.proposal.name), "Short description (English)")
		self.assertEqual(
			(value["proposed"], value["proposed_value"], value["rich"]), ("Old tags", "Old tags", False)
		)
		self.decide(self.proposal, "Short description (English)", "accept")
		self.assertEqual(self.content("short_description"), "Old tags")


class TestOwnTextForASpecialist(ScreenCase):
	"""Fault 3 and W33: the Editor's own text names a rating; the message says so and who accepts."""

	def setUp(self):
		super().setUp()
		self.proposal = self.propose(good_answer())

	def test_the_message_names_the_editors_own_words_and_the_value_still_waits(self):
		self.as_user(self.editor)
		with self.assertRaises(frappe.PermissionError) as refused:
			self.decide(
				self.proposal,
				"Short description (English)",
				"change",
				value="[Practice] Cordless drill, 18 V, with a steel chuck.",
			)
		message = str(refused.exception)
		self.assertIn("Your text names an electrical rating (18 V)", message)
		self.assertIn("a PIM Manager has to accept it, with a note", message)
		self.assertIn('Take "18 V" out of your text, or ask a PIM Manager to accept it.', message)
		self.assertNotIn("you may refuse it", message)
		self.assertEqual(self.row(self.proposal, "Short description (English)").decision, "Waiting")
		# Without the rating, the Editor's text is accepted.
		self.decide(
			self.proposal,
			"Short description (English)",
			"change",
			value="[Practice] Cordless drill with a steel chuck.",
		)
		self.assertEqual(self.content("short_description"), "[Practice] Cordless drill with a steel chuck.")

	def test_a_manager_is_asked_for_a_note_on_own_text_naming_a_rating(self):
		self.as_user(self.manager)
		with self.assertRaisesRegex(
			frappe.ValidationError, r"Your text names an electrical rating \(18 V\), so it needs a note"
		):
			self.decide(
				self.proposal, "Short description (English)", "change", value="A cordless drill, 18 V."
			)
		self.decide(
			self.proposal,
			"Short description (English)",
			"change",
			value="A cordless drill, 18 V.",
			note="Rating plate on the box, picture 2.",
		)
		self.assertEqual(self.content("short_description"), "A cordless drill, 18 V.")

	def test_the_words_found_are_given_for_each_kind(self):
		self.assertEqual(risk.text_risk_found("Cordless drill, 18 V."), ("electrical", "18 V"))
		self.assertEqual(
			risk.text_risk_found("Keep out of reach of children."), ("safety", "Keep out of reach")
		)
		self.assertEqual(risk.text_risk_found("A plain hammer."), ("", ""))


BOOTS = answer(
	[
		text("title", "Vaultex Leather Safety Boots", mark="safety"),
		text("short_description", "Leather safety boots with a steel toe cap.", mark="safety"),
		text("long_description", "<p>Leather safety boots with a steel toe cap.</p>", mark="safety"),
		text("title_fr", "Bottes en cuir Vaultex"),
		text("short_description_fr", "Bottes en cuir avec un embout en acier."),
		text("long_description_fr", "<p>Bottes en cuir avec un embout en acier.</p>"),
	]
)


class TestBothLanguagesMarked(ScreenCase):
	"""Fault 4: a value marked in one language is marked in the other, by the PIM's own rule."""

	FRENCH = ("Title (French)", "Short description (French)", "Long description (French)")

	def test_french_text_of_a_safety_product_needs_a_manager_as_its_english_does(self):
		proposal = self.propose(BOOTS)
		for label in self.FRENCH:
			self.assertEqual(self.row(proposal, label).risk, "safety", label)
		self.as_user(self.editor)
		view = decisions.proposal_view(proposal.name)
		for label in self.FRENCH:
			shown = self.shown(view, label)
			self.assertEqual(
				(shown["risk"], shown["may_accept"], shown["may_refuse"]), ("Safety", False, True)
			)
			with self.assertRaisesRegex(frappe.PermissionError, "for a specialist"):
				self.decide(proposal, label, "accept")
		frappe.set_user(self.manager.name)
		self.decide(proposal, "Title (French)", "accept", note="Box label, French side.")
		self.assertEqual(self.content("title", "fr"), "Bottes en cuir Vaultex")

	def test_a_proposal_kept_before_the_rule_is_marked_when_shown_and_decided(self):
		proposal = self.propose(BOOTS)
		for label in self.FRENCH:
			frappe.db.set_value("PIM AI Proposed Value", self.row(proposal, label).name, "risk", "")
		self.as_user(self.editor)
		self.assertEqual(
			self.shown(decisions.proposal_view(proposal.name), "Title (French)")["risk"], "Safety"
		)
		with self.assertRaisesRegex(frappe.PermissionError, "for a specialist"):
			self.decide(proposal, "Title (French)", "accept")

	def test_french_words_are_read_as_english_ones_are(self):
		proposal = self.propose(answer([text("title_fr", "Bottes de sécurité Vaultex")]))
		self.assertEqual(self.row(proposal, "Title (French)").risk, "safety")
		self.assertEqual(risk.text_risk("Gants de protection"), "safety")
		self.assertEqual(risk.text_risk("Gants conformes à la norme EN 388"), "certificate")
		self.assertEqual(risk.text_risk("Tension nominale indiquée sur la plaque"), "electrical")
		self.assertEqual(risk.text_risk("Peinture inflammable"), "chemical")


class TestStatusAndCount(ScreenCase):
	"""Fault 5 and W41: the server returns the new status; the list counts what still waits."""

	def test_the_status_and_the_count_follow_each_decision(self):
		proposal = self.propose(good_answer())
		total = len(proposal.get("values"))
		self.assertEqual(proposal.values_waiting, total)
		self.as_user(self.manager)
		rows = frappe.get_doc("PIM AI Proposal", proposal.name).get("values")
		view = None
		for index, row in enumerate(rows, start=1):
			view = decisions.decide(proposal.name, row.name, "refuse")
			self.assertEqual(
				frappe.db.get_value("PIM AI Proposal", proposal.name, "values_waiting"), total - index
			)
			if index < total:
				self.assertEqual(view["status"], "Waiting for decisions")
		self.assertEqual(view["status"], "All decided")
		self.assertEqual(view["waiting"], 0)

	def test_the_count_is_filled_for_proposals_made_before(self):
		from cetech_pim.patches.v0_20 import backfill_proposal_values_waiting

		proposal = self.propose(good_answer())
		self.as_user(self.manager)
		first = proposal.get("values")[0]
		decisions.decide(proposal.name, first.name, "refuse")
		frappe.set_user("Administrator")
		frappe.db.set_value("PIM AI Proposal", proposal.name, "values_waiting", 0, update_modified=False)
		backfill_proposal_values_waiting.execute()
		self.assertEqual(
			frappe.db.get_value("PIM AI Proposal", proposal.name, "values_waiting"),
			len(proposal.get("values")) - 1,
		)

	def test_the_list_shows_one_product_column_the_provider_and_the_count(self):
		meta = frappe.get_meta("PIM AI Proposal")
		in_list = [df.fieldname for df in meta.fields if df.in_list_view]
		# Frappe shows the title, the product's name, as the first column; the product's code is
		# not shown a second time beside it.
		self.assertEqual(meta.title_field, "product_name")
		self.assertNotIn("product_model", in_list)
		self.assertNotIn("product_name", in_list)
		for fieldname in ("provider", "values_waiting", "status"):
			self.assertIn(fieldname, in_list)


class TestSwitchedOff(ScreenCase):
	"""Fault 6 and W38: while write-ups are off, the screen is told so before any question."""

	def test_the_state_says_off_and_who_switches_them_on(self):
		self.switch_on(enabled=0)
		self.as_user(self.editor)
		state = proposals.write_up_state(self.product.name)
		self.assertFalse(state["switched_on"])
		self.assertIn("switched off", state["message"])
		self.assertIn(
			"A PIM Manager switches them on in AI Settings (Write-ups by AI > AI Settings)", state["message"]
		)
		self.assertEqual(state["chosen"], 2)

	def test_the_state_says_on_with_nothing_to_say(self):
		self.as_user(self.manager)
		state = proposals.write_up_state()
		self.assertEqual((state["switched_on"], state["message"]), (True, ""))

	def test_a_reviewer_is_not_told_the_state(self):
		self.as_user(self.reviewer)
		with self.assertRaises(frappe.PermissionError):
			proposals.write_up_state(self.product.name)


class TestQuestionsInStaffWords(ScreenCase):
	"""W35: what a question is about is named by the PIM's own words, or Other."""

	def test_the_providers_words_are_mapped(self):
		proposal = self.propose(
			answer(
				[text("title", "Write-up Drill")],
				[
					{"field": "brand", "question": "Which brand is it?"},
					{"field": "primary_image", "question": "Is there a clear picture?"},
					{"field": "risk", "question": "Is it safe for children?"},
					{"field": "box weight", "question": "What does the box weigh?"},
					{"field": "aiw_weight", "question": "What does the drill weigh?"},
					{"field": "weight", "question": "Does it weigh more than 2 kilograms?"},
					{"field": "", "question": "Where is it made?"},
				],
			)
		)
		labels = [row.label for row in proposal.get("questions")]
		self.assertEqual(
			labels, ["Brand", "Main picture", "Other", "Other", "Weight", "Weight", "The product"]
		)

	def test_a_proposal_kept_before_shows_the_new_words(self):
		proposal = self.propose(
			answer([text("title", "Write-up Drill")], [{"field": "brand", "question": "Which brand?"}])
		)
		question = proposal.get("questions")[0]
		frappe.db.set_value("PIM AI Question", question.name, "label", "brand:")
		view = decisions.proposal_view(proposal.name)
		self.assertEqual(view["questions"][0]["label"], "Brand")


class TestLockSaysWho(ScreenCase):
	"""W44: the lock line says who sends the product back."""

	def _locks_as(self, proposal, user):
		frappe.set_user(user.name)
		try:
			return decisions.proposal_view(proposal.name)["locks"]
		finally:
			frappe.set_user("Administrator")

	def test_the_reviewer_or_the_manager_is_named_by_stage(self):
		# Read by an Editor, who may not send it back at either stage.
		proposal = self.propose(good_answer())
		frappe.db.set_value("PIM Product Model", self.product.name, "editorial_state", "Ready for Review")
		locks = self._locks_as(proposal, self.editor)
		self.assertTrue(
			any("A PIM Reviewer sends it back with Actions > Request Changes" in lock for lock in locks)
		)
		frappe.db.set_value("PIM Product Model", self.product.name, "editorial_state", "Reviewed")
		locks = self._locks_as(proposal, self.editor)
		self.assertTrue(
			any("A PIM Manager sends it back with Actions > Request Changes" in lock for lock in locks)
		)

	def test_the_person_who_may_send_it_back_is_told_to(self):
		"""W53: the Reviewer while it waits for review, the Manager once reviewed."""
		proposal = self.propose(good_answer())
		for state, sender, other in (
			("Ready for Review", self.reviewer, self.manager),
			("Reviewed", self.manager, self.reviewer),
		):
			frappe.db.set_value("PIM Product Model", self.product.name, "editorial_state", state)
			with self.subTest(state=state):
				locks = self._locks_as(proposal, sender)
				self.assertTrue(locks)
				self.assertTrue(
					all(
						"send it back with Actions > Request Changes on the product" in lock for lock in locks
					),
					locks,
				)
				self.assertFalse(any("PIM Reviewer" in lock or "PIM Manager" in lock for lock in locks))
				# The other role is told whom to ask, as before.
				who = "A PIM Reviewer" if state == "Ready for Review" else "A PIM Manager"
				self.assertTrue(
					all(
						f"{who} sends it back with Actions > Request Changes" in lock
						for lock in self._locks_as(proposal, other)
					)
				)


class TestEvidenceAndRunWords(ScreenCase):
	"""W39, W40, W45: the evidence is cut at a word; a run shows names, not record codes."""

	def test_a_long_text_is_cut_at_the_end_of_a_word(self):
		long_text = "Title on the shop: Vaultex Leather Safety Boots/Shoes Categories on the shop: Work Safety Protective Gear Brand on the shop: Vaultex"
		summary = evidence_service.text_summary(long_text)
		self.assertTrue(summary.endswith("..."))
		self.assertLessEqual(len(summary), evidence_service.SUMMARY_LENGTH)
		self.assertTrue(long_text.startswith(summary[:-3]))
		# The cut is at the end of a word, never inside one.
		self.assertFalse(long_text[len(summary) - 3].isalnum())
		note = evidence_service.add_evidence(self.product.name, "note", text=long_text, source="Shop page")
		frappe.db.set_value("PIM Product Evidence", note, "summary", long_text[:117] + "...")
		rows = evidence_service.product_evidence(self.product.name)["evidence"]
		self.assertEqual(next(row for row in rows if row.name == note).summary, summary)

	def test_a_run_says_which_instructions_and_what_evidence_in_words(self):
		result = self.run_with(StandIn(anthropic_ok(good_answer())))
		run = self.run_doc(result)
		self.assertEqual(run.instructions, f"Product write-up, version {prompts.WRITE_UP_VERSION}")
		self.assertEqual(run.as_dict()["instructions"], run.instructions)
		line = run.products[0]
		self.assertIn("Shop text: TOTAL cordless drill 18V", line.evidence_sent)
		self.assertIn("Note: Label on the box: 18 V, colour cream.", line.evidence_sent)
		self.assertNotIn("PIM-EVI", line.evidence_sent)
		self.assertEqual(self.proposal_of(result).instructions, run.instructions)
		meta = frappe.get_meta("PIM AI Run")
		for fieldname in ("prompt_name", "prompt_version"):
			self.assertTrue(meta.get_field(fieldname).hidden)
		self.assertTrue(meta.get_field("tokens_in").description)
		self.assertTrue(frappe.get_meta("PIM AI Run Product").get_field("request_id").description)

	def test_a_cleaned_copy_is_named_in_the_product_pages_words(self):
		_add_picture(self, self.product.name)
		self.as_user(self.editor)
		picture_copies.make_picture_copies(self.product.name)
		copy = picture_copies.picture_copies(self.product.name)["copies"][0]
		self.assertEqual(copy.kind, "Main picture")
		asset = picture_copies.decide_picture_copy(copy.name, "accept")["media_asset"]
		self.assertEqual(
			frappe.db.get_value("PIM Media Asset", asset, "asset_name"),
			"Write-up Drill, main picture (cleaned copy)",
		)


class TestSearchWords(ScreenCase):
	"""W34: the product text form and the proposal use the same staff words for the search boxes."""

	def test_the_form_and_the_quality_rules_say_search_title_and_search_description(self):
		meta = frappe.get_meta("PIM Localized Content")
		self.assertEqual(meta.get_label("seo_title"), "Search Title")
		self.assertEqual(meta.get_label("meta_description"), "Search Description")
		for fieldname in ("seo_title", "meta_description"):
			self.assertNotIn("metadata", (meta.get_field(fieldname).description or "").lower())
		from cetech_pim.services.quality import default_quality_rules

		names = {rule["rule_code"]: rule["rule_name"] for rule in default_quality_rules()}
		self.assertEqual(names["missing_seo_title"], "Search Title Missing")
		self.assertEqual(names["missing_meta_description"], "Search Description Missing")

	def test_a_site_keeps_a_rule_name_its_manager_chose(self):
		from cetech_pim.patches.v0_20 import search_words_in_quality_rules

		frappe.db.set_value("PIM Quality Rule", "missing_seo_title", "rule_name", "SEO Title Missing")
		frappe.db.set_value("PIM Quality Rule", "missing_meta_description", "rule_name", "Our own name")
		search_words_in_quality_rules.execute()
		self.assertEqual(
			frappe.db.get_value("PIM Quality Rule", "missing_seo_title", "rule_name"), "Search Title Missing"
		)
		self.assertEqual(
			frappe.db.get_value("PIM Quality Rule", "missing_meta_description", "rule_name"), "Our own name"
		)
