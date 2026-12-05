# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""0.18.3: a product's pictures, documents and videos lock with its fields.

Seen in the second team's pilot on 24 Nov 2026: once the Sika was sent for review, its fields
could not be changed, but the Pictures and the Documents and videos menus were still offered to
the Editor, and the server took a change. A Reviewer could then approve pictures nobody reviewed.
"""

import frappe

from cetech_pim.services.media import (
	add_product_document,
	add_product_picture,
	add_product_video,
	product_documents,
	product_is_open,
	product_pictures,
	remove_product_document,
	remove_product_picture,
	replace_main_picture,
	use_product_document,
)
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import make_attribute, make_family, make_group, make_model, make_user
from cetech_pim.tests.test_product_document import _pdf

CLOSED = ("Ready for Review", "Reviewed", "Approved")
# Who may open the product again at each stage, as the workflow gives the step.
WHO_OPENS_IT = {
	"Ready for Review": "ask a PIM Reviewer to send it back with Actions > Request Changes.",
	"Reviewed": "ask a PIM Manager to send it back with Actions > Request Changes.",
	"Approved": "a PIM Manager reopens it with Actions > Reopen.",
}
# W53: a person who may send it back at that stage is told to do so, not whom to ask.
SENDS_IT_BACK = "To change them, send it back with Actions > Request Changes."
MAY_SEND_BACK = {("Reviewed", "lock.manager@example.com")}


class TestMediaLock(PIMTestCase):
	def setUp(self):
		super().setUp()
		group = make_group("lock_group", "Lock")
		note = make_attribute("lock_note", "Note", group.name, "Text")
		family = make_family("lock_family", "Lock Family", [{"attribute": note.name}])
		self.model = make_model(
			"lock_drill", "Lock Drill", family.name, [{"attribute": note.name, "value_text": "x"}]
		)
		self.other = make_model(
			"lock_saw", "Lock Saw", family.name, [{"attribute": note.name, "value_text": "y"}]
		)
		self.editor = make_user("lock.editor@example.com", "PIM Editor")
		self.manager = make_user("lock.manager@example.com", "PIM Manager")
		frappe.clear_cache()

	def _upload(self, file_name, product=None):
		fields = {
			"doctype": "File",
			"file_name": file_name,
			"content": _pdf(file_name) if file_name.endswith(".pdf") else b"pim-lock-" + file_name.encode(),
			"is_private": 1,
			"decode": False,
			"attached_to_doctype": "PIM Product Model",
			"attached_to_name": (product or self.model).name,
		}
		file_doc = frappe.get_doc(fields)
		file_doc.insert(ignore_permissions=True)
		return file_doc

	def _stage(self, state, product=None):
		frappe.db.set_value(
			"PIM Product Model", (product or self.model).name, "editorial_state", state, update_modified=False
		)

	def _as(self, user):
		frappe.set_user(user.name)
		self.addCleanup(frappe.set_user, "Administrator")

	def _placements(self):
		return frappe.get_all(
			"PIM Product Media",
			filters={"product_model": self.model.name},
			fields=["name", "enabled"],
			order_by="name",
		)

	def _filled(self):
		"""A main picture, another picture, a manual and a video, placed while the product is open."""
		self._as(self.editor)
		main = add_product_picture(self.model.name, self._upload("lock-main.png").name)
		side = add_product_picture(self.model.name, self._upload("lock-side.png").name, "alternate_image")
		manual = add_product_document(self.model.name, self._upload("lock-manual.pdf").name, "manual")
		video = add_product_video(self.model.name, "https://videos.example.com/watch?v=lock")
		frappe.set_user("Administrator")
		return main, side, manual, video

	def test_every_change_is_refused_once_the_product_is_sent_for_review(self):
		main, side, manual, _video = self._filled()
		held = add_product_document(self.other.name, self._upload("other.pdf", self.other).name, "manual")
		for state in CLOSED:
			self._stage(state)
			before = self._placements()
			for user in (self.editor, self.manager):
				frappe.set_user(user.name)
				attempts = {
					"add a picture": lambda: add_product_picture(
						self.model.name, self._upload("late.png").name, "alternate_image"
					),
					"replace the main picture": lambda: replace_main_picture(
						self.model.name, self._upload("late-main.png").name
					),
					"remove a picture": lambda: remove_product_picture(side["product_media"]),
					"add a document": lambda: add_product_document(
						self.model.name, self._upload("late.pdf").name, "datasheet"
					),
					"use a document": lambda: use_product_document(
						self.model.name, held["media_asset"], "datasheet"
					),
					"add a video": lambda: add_product_video(
						self.model.name, "https://videos.example.com/watch?v=late"
					),
					"remove a document": lambda: remove_product_document(manual["product_media"]),
				}
				for what, attempt in attempts.items():
					with self.subTest(state=state, user=user.name, what=what):
						with self.assertRaises(frappe.ValidationError) as refused:
							attempt()
						message = str(refused.exception)
						self.assertIn(state, message)
						self.assertIn("Draft or Enrichment", message)
						# Who opens it again, by stage, as the workflow has it (W3, W4, W44, W53).
						if (state, user.name) in MAY_SEND_BACK:
							self.assertIn(SENDS_IT_BACK, message)
						else:
							self.assertIn(WHO_OPENS_IT[state], message)
				frappe.set_user("Administrator")
			self.assertEqual(self._placements(), before, state)
		self.assertTrue(frappe.db.get_value("PIM Product Media", main["product_media"], "enabled"))

	def test_the_page_is_told_nothing_can_be_changed_while_the_product_is_closed(self):
		self._filled()
		self._as(self.editor)
		self.assertTrue(product_pictures(self.model.name)["can_change"])
		self.assertTrue(product_documents(self.model.name)["can_change"])
		self.assertTrue(product_is_open(self.model.name))
		for state in CLOSED:
			self._stage(state)
			with self.subTest(state=state):
				pictures = product_pictures(self.model.name)
				documents = product_documents(self.model.name)
				self.assertFalse(pictures["can_change"])
				self.assertFalse(documents["can_change"])
				self.assertFalse(product_is_open(self.model.name))
				# Still shown: the Reviewer and the approver read them.
				self.assertEqual(len(pictures["pictures"]), 2)
				self.assertEqual(len(documents["documents"]), 2)

	def test_sent_back_to_enrichment_the_product_takes_changes_again(self):
		_main, side, manual, _video = self._filled()
		self._stage("Ready for Review")
		self._stage("Enrichment")
		self._as(self.editor)
		add_product_picture(self.model.name, self._upload("again.png").name, "alternate_image")
		remove_product_picture(side["product_media"])
		remove_product_document(manual["product_media"])
		self.assertFalse(frappe.db.get_value("PIM Product Media", side["product_media"], "enabled"))
		self.assertFalse(frappe.db.get_value("PIM Product Media", manual["product_media"], "enabled"))
		self.assertTrue(product_pictures(self.model.name)["can_change"])

	def test_a_picture_already_removed_is_no_change_and_is_not_refused(self):
		"""Pressing Remove on a picture another person has just removed changes nothing either way."""
		_main, side, _manual, _video = self._filled()
		self._as(self.editor)
		remove_product_picture(side["product_media"])
		frappe.set_user("Administrator")
		self._stage("Ready for Review")
		self._as(self.editor)
		self.assertEqual(
			remove_product_picture(side["product_media"])["product_media"], side["product_media"]
		)
