# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Private papers (D53): proof that customers and the AI provider never get."""

import io
import os

import frappe
from pypdf import PdfWriter

from cetech_pim.publication.contract import build_publication_contract
from cetech_pim.services import evidence
from cetech_pim.services.media import add_product_document, use_product_document
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import make_listing, make_private_file, make_user
from cetech_pim.tests.test_french import FrenchCatalogue

PAPER = "PIM Private Paper"


def pdf(title):
	out = io.BytesIO()
	writer = PdfWriter()
	writer.add_blank_page(100, 100)
	writer.add_metadata({"/Title": title})
	writer.write(out)
	return out.getvalue()


INVOICE = pdf("An invoice nobody else may see")


class TestPrivatePapers(FrenchCatalogue, PIMTestCase):
	def setUp(self):
		super().setUp()
		self.built = self.french_catalogue("papers")
		self.product = self.built.model.name
		self.editor = make_user("papers-editor@example.com", "PIM Editor").name
		self.other = make_user("papers-other@example.com", "PIM Editor").name
		self.viewer = make_user("papers-viewer@example.com", "PIM Viewer").name
		self.reviewer = make_user("papers-reviewer@example.com", "PIM Reviewer").name

	def file(self, name="invoice.pdf", content=INVOICE, is_private=1, on_product=False):
		file = make_private_file(name, content=content, is_private=is_private)
		file.db_set("owner", self.editor)
		if on_product:
			file.db_set({"attached_to_doctype": "PIM Product Model", "attached_to_name": self.product})
		return file

	def paper(self, user=None, **values):
		frappe.set_user(user or self.editor)
		try:
			return frappe.get_doc(
				{
					"doctype": PAPER,
					"product_model": self.product,
					"kind": "Supplier's invoice",
					**values,
				}
			).insert()
		finally:
			frappe.set_user("Administrator")

	def test_an_editor_adds_one_and_only_those_who_check_see_them_all(self):
		paper = self.paper(paper_file=self.file().file_url)
		self.assertEqual((paper.added_by, bool(paper.content_hash)), (self.editor, True))
		may_read = {
			user: frappe.has_permission(PAPER, "read", doc=paper, user=user)
			for user in (self.editor, self.other, self.viewer, self.reviewer)
		}
		self.assertEqual(
			may_read, {self.editor: True, self.other: False, self.viewer: False, self.reviewer: True}
		)
		kept = frappe.get_doc("File", {"attached_to_doctype": PAPER, "attached_to_name": paper.name})
		self.assertTrue(kept.has_permission("read", user=self.reviewer))
		self.assertFalse(kept.has_permission("read", user=self.other))
		frappe.set_user(self.other)
		self.assertEqual(frappe.get_list(PAPER, filters={"product_model": self.product}), [])

	def test_nobody_else_finds_opens_or_publishes_its_file(self):
		paper = self.paper(paper_file=self.file().file_url)
		files = {"attached_to_doctype": PAPER, "attached_to_name": paper.name}
		kept = frappe.get_doc("File", files)
		self.assertEqual((kept.is_private, kept.file_url.startswith("/private/files/")), (1, True))
		for user, found in ((self.other, 0), (self.viewer, 0), (self.editor, 1), (self.reviewer, 1)):
			with self.subTest(user):
				frappe.set_user(user)
				self.assertEqual(len(frappe.get_list("File", filters=files)), found)
				self.assertEqual(kept.is_downloadable(), bool(found))
				if user == self.viewer:
					self.assertRaises(frappe.PermissionError, frappe.get_list, PAPER)
				else:
					self.assertEqual(len(frappe.get_list(PAPER)), found)
		frappe.set_user("Guest")
		self.assertFalse(kept.is_downloadable())
		self.assertRaises(frappe.PermissionError, frappe.get_list, PAPER)
		# Not by the one who added it either, nor by a manager.
		for user in (self.editor, "Administrator"):
			frappe.set_user(user)
			kept.reload()
			kept.is_private = 0
			self.assertRaises(frappe.ValidationError, kept.save)
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value("File", kept.name, "is_private"), 1)
		self.assertTrue(os.path.exists(frappe.get_doc("File", kept.name).get_full_path()))

	def test_only_the_roles_named_may_read_it(self):
		readers = {row.role for row in frappe.get_meta(PAPER).permissions if row.read and not row.if_owner}
		self.assertEqual(readers, {"System Manager", "PIM Manager", "PIM Reviewer"})
		own = {row.role for row in frappe.get_meta(PAPER).permissions if row.if_owner}
		self.assertEqual(own, {"PIM Editor"})

	def test_the_same_file_never_becomes_a_document_or_evidence(self):
		self.paper(paper_file=self.file().file_url)
		again = self.file("letter.pdf", on_product=True)
		self.assertRaises(
			frappe.ValidationError, add_product_document, self.product, again.name, "certificate"
		)
		self.assertRaises(
			frappe.ValidationError,
			evidence.add_evidence,
			self.product,
			"document",
			file_url=again.file_url,
		)
		self.assertEqual(evidence.chosen_evidence(self.product), [])

	def test_a_file_customers_see_is_not_a_private_paper_until_it_is_removed(self):
		shown = self.file("manual.pdf", on_product=True)
		placed = add_product_document(self.product, shown.name, "manual")
		with self.assertRaises(frappe.ValidationError) as caught:
			self.paper(paper_file=shown.file_url)
		self.assertIn("customers can see it", str(caught.exception))
		frappe.db.set_value("PIM Product Media", placed["product_media"], "enabled", 0)
		self.paper(paper_file=shown.file_url)
		# It does not come back through the list of documents already in the PIM.
		self.assertRaises(
			frappe.ValidationError, use_product_document, self.product, placed["media_asset"], "manual"
		)

	def test_only_an_uploaded_private_file_is_taken(self):
		for address in (
			"https://example.com/invoice.pdf",
			self.file("open.pdf", pdf("Open"), is_private=0).file_url,
			self.file("invoice.txt", b"words").file_url,
		):
			with self.subTest(address):
				self.assertRaises(frappe.ValidationError, self.paper, paper_file=address)

	def test_a_sealed_copy_says_nothing_about_it(self):
		listing = make_listing(
			self.built.offer.name, self.built.surface.name, locale="en-GH", audiences=["retail"]
		)
		before = frappe.as_json(build_publication_contract(listing.name))
		self.paper(paper_file=self.file().file_url)
		self.assertEqual(frappe.as_json(build_publication_contract(listing.name)), before)
		# Other apps, such as the Bridge that sends to the shops, take the PIM only through its api.
		with open(frappe.get_app_path("cetech_pim", "api.py")) as handle:
			self.assertNotRegex(handle.read(), r"(?i)private.?paper")
