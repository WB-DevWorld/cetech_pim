# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""0.20.2: a file on a product cannot be deleted once the product is sent for review.

Seen on the live site by the checker on 4 Dec 2026: after the product was sent for review, the
side panel's list of attachments still offered the remove mark on its picture file. Frappe lets
the person who uploaded a file delete it, whatever the stage of the record it is on, so the lock on
pictures, documents and videos (0.18.3) could be gone round. The server now refuses, with the
lock's own words, before anything is deleted; the file stays on the disk too. A product that is
deleted still takes its files with it, and a System Manager and Remove example products are not
held back.
"""

import os

import frappe
from frappe.desk.form.utils import remove_attach

from cetech_pim.services.examples import REMOVAL_FLAG
from cetech_pim.services.media import closed_product_message
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import make_attribute, make_family, make_group, make_model, make_user

PRODUCT = "PIM Product Model"
CLOSED = ("Ready for Review", "Reviewed", "Approved")


class TestFileLock(PIMTestCase):
	def setUp(self):
		super().setUp()
		group = make_group("flock_group", "File Lock")
		note = make_attribute("flock_note", "Note", group.name, "Text")
		family = make_family("flock_family", "File Lock Family", [{"attribute": note.name}])
		self.model = make_model(
			"flock_drill", "File Lock Drill", family.name, [{"attribute": note.name, "value_text": "x"}]
		)
		self.editor = make_user("flock.editor@example.com", "PIM Editor").name
		self.manager = make_user("flock.manager@example.com", "PIM Manager").name
		self.system_manager = make_user("flock.system@example.com", "System Manager").name
		frappe.clear_cache()

	def _upload(self, owner, file_name="flock.png", product=None):
		"""A file attached to the product, uploaded by `owner`, as the side panel's upload makes it."""
		frappe.set_user(owner)
		try:
			return frappe.get_doc(
				{
					"doctype": "File",
					"file_name": file_name,
					"content": b"pim-file-lock-" + file_name.encode() + owner.encode(),
					"is_private": 1,
					"decode": False,
					"attached_to_doctype": PRODUCT,
					"attached_to_name": product or self.model.name,
				}
			).insert(ignore_permissions=True)
		finally:
			frappe.set_user("Administrator")

	def _stage(self, state):
		frappe.db.set_value(PRODUCT, self.model.name, "editorial_state", state, update_modified=False)

	def _remove_as(self, user, file_doc):
		"""The remove mark of the side panel: Frappe's `remove_attach`, as that person."""
		frappe.set_user(user)
		try:
			frappe.form_dict.update({"fid": file_doc.name, "dt": PRODUCT, "dn": self.model.name})
			remove_attach()
		finally:
			frappe.form_dict.pop("fid", None)
			frappe.set_user("Administrator")

	def test_the_person_who_uploaded_it_cannot_delete_it_once_the_product_is_sent_for_review(self):
		for state in CLOSED:
			self._stage(state)
			for user in (self.editor, self.manager):
				file_doc = self._upload(user, f"flock-{state[:5]}-{user[:8]}.png")
				path = file_doc.get_full_path()
				with self.subTest(state=state, user=user):
					with self.assertRaises(frappe.ValidationError) as refused:
						self._remove_as(user, file_doc)
					# The words as that person reads them (W53: they depend on who reads them).
					frappe.set_user(user)
					try:
						expected = closed_product_message(state)
					finally:
						frappe.set_user("Administrator")
					self.assertEqual(str(refused.exception), expected)
					if state == "Reviewed" and user == self.manager:
						self.assertTrue(
							expected.endswith("To change them, send it back with Actions > Request Changes.")
						)
					self.assertTrue(frappe.db.exists("File", file_doc.name))
					# Refused before Frappe removed anything: the file is still on the disk.
					self.assertTrue(os.path.exists(path))
					frappe.clear_messages()

	def test_while_the_product_is_open_the_file_can_be_removed_as_before(self):
		for state in ("Draft", "Enrichment"):
			self._stage(state)
			file_doc = self._upload(self.editor, f"flock-open-{state}.png")
			self._remove_as(self.editor, file_doc)
			self.assertFalse(frappe.db.exists("File", file_doc.name), state)

	def test_a_system_manager_is_not_held_back(self):
		self._stage("Ready for Review")
		file_doc = self._upload(self.system_manager)
		self._remove_as(self.system_manager, file_doc)
		self.assertFalse(frappe.db.exists("File", file_doc.name))

	def test_remove_example_products_is_not_held_back(self):
		self._stage("Approved")
		file_doc = self._upload(self.manager)
		frappe.set_user(self.manager)
		try:
			frappe.delete_doc("File", file_doc.name, flags={REMOVAL_FLAG: True})
		finally:
			frappe.set_user("Administrator")
		self.assertFalse(frappe.db.exists("File", file_doc.name))

	def test_a_product_deleted_while_waiting_for_review_takes_its_files_with_it(self):
		# Never approved, so a PIM Manager may delete it (D27); its files go with it.
		self._stage("Ready for Review")
		file_doc = self._upload(self.editor)
		frappe.set_user(self.manager)
		try:
			frappe.delete_doc(PRODUCT, self.model.name)
		finally:
			frappe.set_user("Administrator")
		self.assertFalse(frappe.db.exists(PRODUCT, self.model.name))
		self.assertFalse(frappe.db.exists("File", file_doc.name))

	def test_a_question_about_another_login_is_answered_and_nothing_else_changes(self):
		self._stage("Ready for Review")
		file_doc = self._upload(self.editor)
		# Asked as the Administrator about the Editor (as Frappe's permission inspector does): no message.
		self.assertFalse(frappe.has_permission("File", "delete", doc=file_doc, user=self.editor))
		self.assertTrue(frappe.has_permission("File", "read", doc=file_doc, user=self.editor))
		self.assertTrue(frappe.has_permission("File", "write", doc=file_doc, user=self.editor))
		self.assertTrue(frappe.has_permission("File", "delete", doc=file_doc, user=self.system_manager))
		# A file on any other record is not this rule's business.
		other = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": "flock-note.txt",
				"content": b"pim-file-lock-note",
				"is_private": 1,
				"decode": False,
				"attached_to_doctype": "User",
				"attached_to_name": self.editor,
			}
		)
		frappe.set_user(self.editor)
		try:
			other.insert(ignore_permissions=True)
			self.assertTrue(frappe.has_permission("File", "delete", doc=other))
		finally:
			frappe.set_user("Administrator")
