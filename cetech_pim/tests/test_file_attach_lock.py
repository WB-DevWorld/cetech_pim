# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""After 0.20.2: no file is added to a product once it is sent for review.

0.20.2 stopped a product's files being deleted outside Draft and Enrichment. Adding was left out:
the side panel's "+" still took a new file on a product waiting for review or approved, because
Frappe asks only for the right to change the product, and an Editor and a Reviewer keep that right
at every stage. The Pictures and Documents menus already refused (0.18.3). The server now refuses
a new File on a product that is not open, with the lock's own words, before the file is written;
and a saved File cannot be moved onto or off such a product. A System Manager, the Administrator
and the example products are not held back, nor are the PIM's own picture steps in Draft and
Enrichment, nor the store app's take-in.
"""

import io
import os

import frappe
from frappe.client import attach_file
from frappe.client import insert as client_insert
from frappe.handler import upload_file
from frappe.utils import get_files_path
from werkzeug.test import EnvironBuilder
from werkzeug.wrappers import Request

from cetech_pim.services.examples import REMOVAL_FLAG
from cetech_pim.services.media import add_product_picture, closed_product_message
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import make_attribute, make_family, make_group, make_model, make_user

PRODUCT = "PIM Product Model"
CLOSED = ("Ready for Review", "Reviewed", "Approved")
OPEN = ("Draft", "Enrichment")
FORM_KEYS = ("doctype", "docname", "is_private", "folder", "file_url", "file_name")


class TestFileAttachLock(PIMTestCase):
	def setUp(self):
		super().setUp()
		group = make_group("alock_group", "Attach Lock")
		note = make_attribute("alock_note", "Note", group.name, "Text")
		family = make_family("alock_family", "Attach Lock Family", [{"attribute": note.name}])
		self.model = make_model(
			"alock_drill", "Attach Lock Drill", family.name, [{"attribute": note.name, "value_text": "x"}]
		)
		self.other = make_model(
			"alock_saw", "Attach Lock Saw", family.name, [{"attribute": note.name, "value_text": "y"}]
		)
		self.editor = make_user("alock.editor@example.com", "PIM Editor").name
		self.reviewer = make_user("alock.reviewer@example.com", "PIM Reviewer").name
		self.manager = make_user("alock.manager@example.com", "PIM Manager").name
		self.system_manager = make_user("alock.system@example.com", "System Manager").name
		frappe.clear_cache()

	def tearDown(self):
		for key in FORM_KEYS:
			frappe.form_dict.pop(key, None)
		if hasattr(frappe.local, "request"):
			del frappe.local.request
		super().tearDown()

	def _stage(self, state, product=None):
		frappe.db.set_value(
			PRODUCT, product or self.model.name, "editorial_state", state, update_modified=False
		)

	def _files(self, product=None):
		return set(
			frappe.get_all(
				"File",
				filters={"attached_to_doctype": PRODUCT, "attached_to_name": product or self.model.name},
				pluck="name",
			)
		)

	def _upload_as(self, user, file_name, product=None):
		"""The side panel's "+", a dropped file and the PIM's own picture buttons: Frappe's `upload_file`."""
		content = b"pim-attach-lock-" + file_name.encode() + user.encode()
		builder = EnvironBuilder(
			path="/api/method/upload_file",
			method="POST",
			data={"file": (io.BytesIO(content), file_name)},
		)
		frappe.local.request = Request(builder.get_environ())
		# `frappe.set_user` empties the form, so the person comes first.
		frappe.set_user(user)
		frappe.form_dict.update(
			{
				"doctype": PRODUCT,
				"docname": product or self.model.name,
				"is_private": 1,
				"folder": "Home/Attachments",
			}
		)
		try:
			return upload_file()
		finally:
			frappe.set_user("Administrator")
			for key in FORM_KEYS:
				frappe.form_dict.pop(key, None)
			del frappe.local.request

	def _words_for(self, user, state, product=None):
		"""The lock's words as this person reads them: they depend on who reads them (W53)."""
		frappe.set_user(user)
		try:
			return closed_product_message(state, product or self.model.name)
		finally:
			frappe.set_user("Administrator")

	def _file(self, file_name, product=None, **extra):
		values = {
			"doctype": "File",
			"file_name": file_name,
			"content": b"pim-attach-lock-" + file_name.encode(),
			"is_private": 1,
			"decode": False,
			"attached_to_doctype": PRODUCT,
			"attached_to_name": product or self.model.name,
		}
		values.update(extra)
		return values

	def _not_written(self, file_name):
		for path in (
			get_files_path(file_name, is_private=1),
			get_files_path(".temp-" + file_name, is_private=1),
		):
			self.assertFalse(os.path.exists(path), path)

	def test_the_side_panel_upload_is_refused_once_the_product_is_sent_for_review(self):
		before = self._files()
		for state in CLOSED:
			self._stage(state)
			for user in (self.editor, self.reviewer, self.manager):
				file_name = f"alock-{state[:5].strip()}-{user[:9]}.png"
				with self.subTest(state=state, user=user):
					with self.assertRaises(frappe.ValidationError) as refused:
						self._upload_as(user, file_name)
					expected = self._words_for(user, state)
					self.assertEqual(str(refused.exception), expected)
					# Whoever may send it back at this stage is told to (W53).
					if (state, user) in (("Ready for Review", self.reviewer), ("Reviewed", self.manager)):
						self.assertTrue(
							expected.endswith("To change them, send it back with Actions > Request Changes.")
						)
					self.assertEqual(self._files(), before)
					# Refused before Frappe wrote anything: no file on the disk, no half upload.
					self._not_written(file_name)
					frappe.clear_messages()

	def test_while_the_product_is_open_the_side_panel_upload_works_as_before(self):
		for state in OPEN:
			self._stage(state)
			for user in (self.editor, self.manager):
				with self.subTest(state=state, user=user):
					file_doc = self._upload_as(user, f"alock-open-{state}-{user[:9]}.png")
					self.assertEqual(file_doc.attached_to_doctype, PRODUCT)
					self.assertEqual(file_doc.attached_to_name, self.model.name)
					self.assertIn(file_doc.name, self._files())

	def test_the_pim_picture_step_in_enrichment_still_works(self):
		self._stage("Enrichment")
		file_doc = self._upload_as(self.editor, "alock-main.png")
		frappe.set_user(self.editor)
		try:
			placed = add_product_picture(self.model.name, file_doc.name)
		finally:
			frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value("PIM Media Asset", placed["media_asset"], "file"), file_doc.name)

	def test_attach_file_and_insert_are_refused_with_the_same_words(self):
		self._stage("Approved")
		before = self._files()
		frappe.set_user(self.editor)
		try:
			with self.assertRaises(frappe.ValidationError) as refused:
				attach_file(
					filename="alock-attach.txt",
					filedata="cGltLWF0dGFjaC1sb2Nr",
					doctype=PRODUCT,
					docname=self.model.name,
					decode_base64=1,
					is_private=1,
				)
			self.assertEqual(str(refused.exception), closed_product_message("Approved"))
			frappe.clear_messages()
			# `frappe.client.insert`, as the REST API's POST of a File does.
			with self.assertRaises(frappe.ValidationError) as refused:
				client_insert(self._file("alock-insert.txt"))
			self.assertEqual(str(refused.exception), closed_product_message("Approved"))
			frappe.clear_messages()
			with self.assertRaises(frappe.ValidationError):
				frappe.get_doc(self._file("alock-doc.txt")).insert()
		finally:
			frappe.set_user("Administrator")
		self.assertEqual(self._files(), before)
		self._not_written("alock-attach.txt")

	def test_a_saved_file_is_not_moved_onto_or_off_a_product_that_is_not_open(self):
		self._stage("Ready for Review")
		self._stage("Enrichment", self.other.name)
		frappe.set_user(self.editor)
		try:
			loose = frappe.get_doc(
				self._file("alock-loose.txt", attached_to_doctype=None, attached_to_name=None)
			)
			loose.insert()
			on_open = frappe.get_doc(self._file("alock-on-open.txt", self.other.name)).insert()
		finally:
			frappe.set_user("Administrator")
		self._stage("Enrichment")
		on_closed = self._upload_as(self.editor, "alock-on-closed.png")
		self._stage("Ready for Review")

		def move(file_name, product):
			frappe.set_user(self.editor)
			try:
				doc = frappe.get_doc("File", file_name)
				doc.attached_to_doctype = PRODUCT if product else None
				doc.attached_to_name = product
				doc.save()
			finally:
				frappe.set_user("Administrator")

		for name, product in (
			(loose.name, self.model.name),
			(on_open.name, self.model.name),
			(on_closed.name, None),
		):
			with self.subTest(file=name, onto=product):
				with self.assertRaises(frappe.ValidationError) as refused:
					move(name, product)
				self.assertEqual(str(refused.exception), self._words_for(self.editor, "Ready for Review"))
				frappe.clear_messages()
		self.assertEqual(self._files(), {on_closed.name})
		self.assertEqual(self._files(self.other.name), {on_open.name})

		# A file that stays where it is may still be saved, and one may go onto an open product.
		frappe.set_user(self.editor)
		try:
			frappe.get_doc("File", on_closed.name).save()
			self.assertTrue(frappe.has_permission("File", "write", doc=on_closed.name))
		finally:
			frappe.set_user("Administrator")
		move(loose.name, self.other.name)
		self.assertEqual(self._files(self.other.name), {on_open.name, loose.name})

	def test_a_system_manager_and_the_administrator_are_not_held_back(self):
		self._stage("Approved")
		file_doc = self._upload_as(self.system_manager, "alock-system.png")
		self.assertIn(file_doc.name, self._files())
		admin_doc = frappe.get_doc(self._file("alock-admin.txt")).insert()
		self.assertIn(admin_doc.name, self._files())

	def test_the_example_products_are_not_held_back(self):
		self._stage("Approved")
		frappe.set_user(self.manager)
		try:
			doc = frappe.get_doc(self._file("alock-example.txt"))
			doc.flags[REMOVAL_FLAG] = True
			doc.insert()
		finally:
			frappe.set_user("Administrator")
		self.assertIn(doc.name, self._files())

	def test_the_store_app_take_in_way_still_works_in_draft(self):
		# As the store app's take-in does (v0.13.1, `take_in_imported._fetch_pictures`): the File is
		# made with permission checks off, then placed with the PIM's own step.
		self._stage("Draft")
		frappe.set_user(self.manager)
		try:
			saved = frappe.get_doc(self._file("alock-taken.png")).insert(ignore_permissions=True)
			placed = add_product_picture(self.model.name, saved.name)
		finally:
			frappe.set_user("Administrator")
		self.assertTrue(frappe.db.exists("PIM Product Media", placed["product_media"]))

	def test_a_question_about_another_login_is_answered_and_nothing_else_changes(self):
		self._stage("Reviewed")
		unsaved = frappe.get_doc(self._file("alock-question.txt"))
		# Asked as the Administrator about the Editor (as Frappe's permission inspector does): no message.
		self.assertFalse(frappe.has_permission("File", "create", doc=unsaved, user=self.editor))
		self.assertTrue(frappe.has_permission("File", "create", doc=unsaved, user=self.system_manager))
		self.assertEqual(frappe.local.message_log, [])
		self._stage("Enrichment")
		self.assertTrue(frappe.has_permission("File", "create", doc=unsaved, user=self.editor))
		# A file for any other record is not this rule's business.
		self._stage("Approved")
		elsewhere = frappe.get_doc(
			self._file("alock-user.txt", attached_to_doctype="User", attached_to_name=self.editor)
		)
		self.assertTrue(frappe.has_permission("File", "create", doc=elsewhere, user=self.editor))
