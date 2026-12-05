# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""W52 (checker, live site, 4 Dec 2026): Make cleaned copies while the product is locked.

The cleaned copies window offered "Make cleaned copies" beside the line saying the pictures cannot
be changed now. Tried on the laptop on 5 Dec 2026 before this change: the server made the copy and
attached its file to the product waiting for review, and then refused to accept it. Making copies
now follows the same lock as accepting them: only in Draft or Enrichment, with the lock's words.
"""

import frappe

from cetech_pim.services import picture_copies
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import make_attribute, make_family, make_group, make_model, make_user
from cetech_pim.tests.test_ai_writeups import _add_picture


class TestMakingCopiesFollowsTheLock(PIMTestCase):
	def setUp(self):
		super().setUp()
		group = make_group("pcl_group", "Copies lock")
		note = make_attribute("pcl_note", "Note", group.name, "Text")
		family = make_family("pcl_family", "Copy Lock Family", [{"attribute": note.name}])
		self.product = make_model("pcl_drill", "Copy Lock Drill", family.name)
		self.editor = make_user("pcl.editor@example.com", "PIM Editor")
		self.manager = make_user("pcl.manager@example.com", "PIM Manager")
		frappe.clear_cache()
		_add_picture(self, self.product.name)

	def as_user(self, user):
		frappe.set_user(user.name)
		self.addCleanup(frappe.set_user, "Administrator")

	def set_stage(self, state):
		frappe.db.set_value("PIM Product Model", self.product.name, "editorial_state", state)

	def files(self):
		return frappe.get_all(
			"File",
			filters={"attached_to_doctype": "PIM Product Model", "attached_to_name": self.product.name},
			pluck="name",
		)

	def test_no_copy_is_made_while_the_product_waits_for_review_reviewed_or_approved(self):
		expected = {
			"Ready for Review": "ask a PIM Reviewer to send it back with Actions > Request Changes",
			"Reviewed": "ask a PIM Manager to send it back with Actions > Request Changes",
			"Approved": "a PIM Manager reopens it with Actions > Reopen",
		}
		before = self.files()
		for state, words in expected.items():
			self.set_stage(state)
			for user in (self.editor, self.manager):
				self.as_user(user)
				with self.assertRaises(frappe.ValidationError) as refused:
					picture_copies.make_picture_copies(self.product.name)
				message = str(refused.exception)
				self.assertIn(f"This product is at the stage {state}", message)
				if state == "Reviewed" and user is self.manager:
					# The Manager may send it back at this stage, so is told to (W53).
					self.assertIn("To change them, send it back with Actions > Request Changes.", message)
				else:
					self.assertIn(words, message)
				frappe.set_user("Administrator")
			self.assertEqual(self.files(), before, state)
			self.assertEqual(
				frappe.db.count("PIM Picture Copy", {"product_model": self.product.name}), 0, state
			)

	def test_the_window_has_the_lock_line_and_no_copy_while_locked(self):
		self.set_stage("Ready for Review")
		self.as_user(self.editor)
		window = picture_copies.picture_copies(self.product.name)
		self.assertTrue(window["may_decide"])
		self.assertIn("ask a PIM Reviewer", window["lock"])
		self.assertEqual(window["copies"], [])

	def test_copies_are_still_made_in_draft_and_enrichment(self):
		for state in ("Draft", "Enrichment"):
			self.set_stage(state)
			self.as_user(self.editor)
			made = picture_copies.make_picture_copies(self.product.name)
			frappe.set_user("Administrator")
			self.assertEqual(made["made"] + made["already"], 1, state)
		self.assertEqual(
			frappe.db.count("PIM Picture Copy", {"product_model": self.product.name, "status": "Offered"}), 1
		)

	def test_a_copy_made_in_enrichment_waits_and_is_neither_remade_nor_accepted_once_locked(self):
		self.set_stage("Enrichment")
		self.as_user(self.editor)
		picture_copies.make_picture_copies(self.product.name)
		copy = picture_copies.picture_copies(self.product.name)["copies"][0]
		frappe.set_user("Administrator")
		self.set_stage("Ready for Review")
		self.as_user(self.editor)
		with self.assertRaisesRegex(frappe.ValidationError, "Draft or Enrichment"):
			picture_copies.make_picture_copies(self.product.name)
		with self.assertRaisesRegex(frappe.ValidationError, "Draft or Enrichment"):
			picture_copies.decide_picture_copy(copy.name, "accept")
		self.assertEqual(frappe.db.get_value("PIM Picture Copy", copy.name, "status"), "Offered")
