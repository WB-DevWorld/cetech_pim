# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""W53: the lock lines say what the person reading them does.

While a product waits for review or for approval its text, its specifications, its pictures,
documents and videos are locked, and the lock line says who sends it back. Seen on the laptop on
5 Dec 2026: a PIM Reviewer was told to "ask a PIM Reviewer to send it back". Whoever the review
workflow lets send the product back at that stage is now told to send it back; everyone else is
told whom to ask, as before. The first half of each line is unchanged.
"""

from unittest.mock import patch

import frappe
from frappe.model.workflow import apply_workflow, get_transitions, get_workflow_name

from cetech_pim.services import picture_copies
from cetech_pim.services.ai import decisions
from cetech_pim.services.content import refuse_text_change_during_review
from cetech_pim.services.media import closed_product_message
from cetech_pim.services.review import may_send_back
from cetech_pim.services.workflows import OTHER_PERSON_CONDITION
from cetech_pim.tests.factories import make_user
from cetech_pim.tests.test_after_pilot_followups import PilotFollowupCase

PRODUCT = "PIM Product Model"
# The lines for a person who may send the product back at this stage.
SENDS_IT_BACK = {
	"text": "To change it, send the product back with Actions > Request Changes; once it is in Enrichment its text can be changed again.",
	"pictures": "They can be changed while the product is in Draft or Enrichment. To change them, send it back with Actions > Request Changes.",
	"cleaned copies": "They can be changed while the product is in Draft or Enrichment. To change them, send it back with Actions > Request Changes.",
	"proposal text": "To change it, send it back with Actions > Request Changes on the product; a text can be accepted here once it is in Enrichment.",
	"proposal specifications": "To change them, send it back with Actions > Request Changes on the product; a specification can be accepted here once it is in Enrichment.",
}
# The first half of each line, the same for every reader.
FIRST_HALF = {
	"text": "This product is at the stage {0}, so its text cannot be changed now: someone is reading it for review or approval.",
	"pictures": "This product is at the stage {0}, so its pictures, documents and videos cannot be changed now.",
	"cleaned copies": "This product is at the stage {0}, so its pictures, documents and videos cannot be changed now.",
	"proposal text": "This product is at the stage {0}, so its text cannot be changed now: someone is reading it for review or approval.",
	"proposal specifications": "This product is at the stage {0}, so its specifications cannot be changed now.",
}


def asks(who):
	"""The lines for everyone else: whom to ask, as since 0.20.2 (W3, W4, W44)."""
	return {
		"text": f"To change it, ask {who} to send the product back with Actions > Request Changes; once it is in Enrichment its text can be changed again.",
		"pictures": f"They can be changed while the product is in Draft or Enrichment: ask {who} to send it back with Actions > Request Changes.",
		"cleaned copies": f"They can be changed while the product is in Draft or Enrichment: ask {who} to send it back with Actions > Request Changes.",
		"proposal text": f"{who[0].upper()}{who[1:]} sends it back with Actions > Request Changes on the product; a text can be accepted here once it is in Enrichment.",
		"proposal specifications": f"{who[0].upper()}{who[1:]} sends it back with Actions > Request Changes on the product; a specification can be accepted here once it is in Enrichment.",
	}


class TestLockLineSaysWhatThisReaderDoes(PilotFollowupCase):
	def setUp(self):
		super().setUp()
		# An Editor other than the one who sent the product for review.
		self.other_editor = make_user("w53.editor@example.com", "PIM Editor")
		# One person with two roles, who sends a product for review and may also review others'.
		self.both = make_user("w53.both@example.com", "PIM Editor")
		self.both.add_roles("PIM Reviewer")
		self.model = self._submit(self._product("w53_pump"))
		self.assertEqual(self.model.submitted_by, self.editor.name)

	def _lines(self, model, user):
		"""Every lock line of the product, as this person is shown it."""
		frappe.set_user(user.name)
		try:
			state = frappe.db.get_value(PRODUCT, model.name, "editorial_state")
			text = frappe.get_doc("PIM Localized Content", {"product_model": model.name, "locale": "en-GH"})
			text.short_description = "Changed while it is being read."
			with self.assertRaises(frappe.ValidationError) as refused:
				refuse_text_change_during_review(text)
			locks = decisions._locks(state, model.name)
			return {
				"text": str(refused.exception),
				"pictures": closed_product_message(state, model.name),
				"cleaned copies": picture_copies.picture_copies(model.name)["lock"],
				"proposal text": locks["text"],
				"proposal specifications": locks["specs"],
			}
		finally:
			frappe.clear_messages()
			frappe.set_user("Administrator")

	def _check(self, model, user, expected):
		state = frappe.db.get_value(PRODUCT, model.name, "editorial_state")
		for where, line in self._lines(model, user).items():
			with self.subTest(state=state, reader=user.name, where=where):
				self.assertTrue(line.startswith(FIRST_HALF[where].format(state)), line)
				self.assertTrue(line.endswith(expected[where]), line)

	def test_while_it_waits_for_review_the_reviewer_is_told_to_send_it_back(self):
		self.assertEqual(self.model.editorial_state, "Ready for Review")
		for reader in (self.editor, self.other_editor, self.manager):
			self._check(self.model, reader, asks("a PIM Reviewer"))
		self._check(self.model, self.reviewer, SENDS_IT_BACK)

	def test_once_reviewed_the_manager_is_told_to_send_it_back(self):
		model = self._act(self.model, "Mark Reviewed", self.reviewer)
		self.assertEqual(model.editorial_state, "Reviewed")
		for reader in (self.editor, self.other_editor, self.reviewer):
			self._check(model, reader, asks("a PIM Manager"))
		self._check(model, self.manager, SENDS_IT_BACK)

	def test_the_person_who_sent_it_for_review_is_told_what_the_workflow_lets_them_do(self):
		# An Editor alone may not send it back, so is told whom to ask (as the other Editors).
		self._check(self.model, self.editor, asks("a PIM Reviewer"))
		# With the Reviewer role too, the review rule keeps this person from Mark Reviewed on their
		# own product, not from Request Changes: the workflow offers it, so they are told to use it.
		started = self._act(self._product("w53_both"), "Begin Enrichment", self.both)
		mine = self._act(started, "Submit for Review", self.both)
		self.assertEqual(mine.submitted_by, self.both.name)
		frappe.set_user(self.both.name)
		try:
			offered = {step["action"] for step in get_transitions(frappe.get_doc(PRODUCT, mine.name))}
		finally:
			frappe.set_user("Administrator")
		self.assertIn("Request Changes", offered)
		self.assertNotIn("Mark Reviewed", offered)
		self._check(mine, self.both, SENDS_IT_BACK)
		# And the step is really theirs to take.
		self._act(mine, "Request Changes", self.both)
		self.assertEqual(frappe.db.get_value(PRODUCT, mine.name, "editorial_state"), "Enrichment")

	def test_a_condition_on_the_step_is_followed(self):
		"""Were Request Changes barred to the person who sent the product, as Mark Reviewed is, that
		person would be told whom to ask, and another Reviewer still to send it back."""
		started = self._act(self._product("w53_rule"), "Begin Enrichment", self.both)
		mine = self._act(started, "Submit for Review", self.both)
		workflow = frappe.get_doc("Workflow", get_workflow_name(PRODUCT))
		for step in workflow.transitions:
			if step.action == "Request Changes":
				step.condition = OTHER_PERSON_CONDITION
		cached = frappe.get_cached_doc

		def with_condition(doctype, *args, **kwargs):
			return workflow if doctype == "Workflow" else cached(doctype, *args, **kwargs)

		with patch("frappe.get_cached_doc", side_effect=with_condition):
			self._check(mine, self.both, asks("a PIM Reviewer"))
			self._check(mine, self.reviewer, SENDS_IT_BACK)
			# Without the product the condition cannot be answered: whom to ask, as before.
			frappe.set_user(self.reviewer.name)
			try:
				self.assertFalse(may_send_back("Ready for Review"))
				self.assertTrue(may_send_back("Ready for Review", mine.name))
			finally:
				frappe.set_user("Administrator")

	def test_who_may_send_it_back_follows_the_workflow(self):
		expected = {
			"Ready for Review": {self.reviewer.name, self.both.name, "Administrator"},
			"Reviewed": {self.manager.name, "Administrator"},
		}
		readers = (self.editor, self.other_editor, self.reviewer, self.manager, self.viewer, self.both)
		for state, allowed in expected.items():
			for user in [reader.name for reader in readers] + ["Administrator"]:
				frappe.set_user(user)
				try:
					with self.subTest(state=state, user=user):
						self.assertEqual(may_send_back(state, self.model.name), user in allowed)
				finally:
					frappe.set_user("Administrator")
		# Nobody sends back what is not waiting for review or approval.
		for state in ("Draft", "Enrichment", "Approved", "", None):
			self.assertFalse(may_send_back(state, self.model.name), state)

	def test_the_manager_saving_text_once_reviewed_is_told_to_send_it_back(self):
		"""The real save of the text form, not only the message."""
		model = self._act(self.model, "Mark Reviewed", self.reviewer)
		frappe.set_user(self.manager.name)
		try:
			text = frappe.get_doc("PIM Localized Content", {"product_model": model.name, "locale": "en-GH"})
			text.short_description = "Changed after the review."
			with self.assertRaises(frappe.ValidationError) as refused:
				text.save()
		finally:
			frappe.set_user("Administrator")
		self.assertEqual(
			str(refused.exception),
			FIRST_HALF["text"].format("Reviewed") + " " + SENDS_IT_BACK["text"],
		)
		# Approved: Request Changes is no longer a step, and the picture line names the Manager's Reopen.
		model = self._act(model, "Approve", self.manager)
		frappe.set_user(self.manager.name)
		try:
			self.assertFalse(may_send_back("Approved", model.name))
			self.assertTrue(
				closed_product_message("Approved", model.name).endswith(
					"a PIM Manager reopens it with Actions > Reopen."
				)
			)
		finally:
			frappe.set_user("Administrator")
