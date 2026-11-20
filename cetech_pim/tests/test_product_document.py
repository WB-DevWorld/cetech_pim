# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""A manual, a datasheet or a certificate is added to a product in one step.

As for pictures since 0.9: one upload from the product's page, and the PIM makes the Media
Asset and the placement under the person's own rights. The file has to be a PDF attached to
this same product. Removing a document disables its placement; nothing is deleted.
"""

import frappe

from cetech_pim.services.media import (
	add_product_document,
	add_product_picture,
	add_product_video,
	product_documents,
	remove_product_document,
	remove_product_picture,
	use_product_document,
)
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import make_attribute, make_family, make_group, make_model, make_user


def _pdf(title):
	"""A real one-page PDF: Frappe reads a PDF when it is uploaded and refuses a broken one."""
	from io import BytesIO

	from pypdf import PdfWriter

	writer = PdfWriter()
	writer.add_blank_page(width=72, height=72)
	writer.add_metadata({"/Title": title})
	out = BytesIO()
	writer.write(out)
	return out.getvalue()


class TestProductDocument(PIMTestCase):
	def setUp(self):
		super().setUp()
		group = make_group("doc_group", "Document")
		note = make_attribute("doc_note", "Note", group.name, "Text")
		family = make_family("doc_family", "Document Family", [{"attribute": note.name}])
		self.model = make_model(
			"doc_drill", "Document Drill", family.name, [{"attribute": note.name, "value_text": "x"}]
		)
		self.other = make_model(
			"doc_saw", "Document Saw", family.name, [{"attribute": note.name, "value_text": "y"}]
		)
		self.family, self.note = family, note
		self.editor = make_user("doc.editor@example.com", "PIM Editor")
		self.reviewer = make_user("doc.reviewer@example.com", "PIM Reviewer")
		self.viewer = make_user("doc.viewer@example.com", "PIM Viewer")
		self.manager = make_user("doc.manager@example.com", "PIM Manager")
		frappe.clear_cache()

	def _upload(self, file_name="drill-manual.pdf", product=None, attached=True, owner=None):
		"""Stands for the upload box: a private file attached to the product."""
		fields = {
			"doctype": "File",
			"file_name": file_name,
			"content": _pdf(file_name) if file_name.endswith(".pdf") else b"pim-test-" + file_name.encode(),
			"is_private": 1,
			"decode": False,
		}
		if attached:
			fields["attached_to_doctype"] = "PIM Product Model"
			fields["attached_to_name"] = (product or self.model).name
		file_doc = frappe.get_doc(fields)
		file_doc.insert(ignore_permissions=True)
		if owner:
			frappe.db.set_value("File", file_doc.name, "owner", owner, update_modified=False)
		return file_doc

	def _as(self, user):
		frappe.set_user(user.name)
		self.addCleanup(frappe.set_user, "Administrator")

	def test_a_product_with_a_code_from_the_pim_takes_a_document(self):
		product = frappe.get_doc(
			{
				"doctype": "PIM Product Model",
				"product_name": "Document Grinder",
				"product_family": self.family.name,
				"lifecycle_status": "Active",
				"enabled": 1,
				"attribute_values": [{"attribute": self.note.name, "value_text": "z"}],
			}
		).insert()
		self.assertTrue(product.name.startswith("PIM-PM-"), product.name)
		manual = self._upload("grinder-manual.pdf", product=product, owner=self.editor.name)
		self._as(self.editor)
		result = add_product_document(product.name, manual.name, "manual")
		self.assertEqual(result["media_asset"], product.name.lower().replace("-", "_") + "_manual")

	def test_editor_adds_a_manual_in_one_call(self):
		manual = self._upload(owner=self.editor.name)
		self._as(self.editor)
		result = add_product_document(self.model.name, manual.name, "manual")
		frappe.set_user("Administrator")

		asset = frappe.get_doc("PIM Media Asset", result["media_asset"])
		self.assertEqual(asset.asset_code, "doc_drill_manual")
		self.assertEqual(asset.asset_name, "Document Drill (Manual)")
		self.assertEqual((asset.asset_kind, asset.source_type), ("Document", "Frappe File"))
		self.assertEqual(asset.file, manual.name)
		self.assertEqual(asset.owner, self.editor.name)
		placement = frappe.get_doc("PIM Product Media", result["product_media"])
		self.assertEqual(
			(placement.product_model, placement.media_asset, placement.media_role, placement.enabled),
			(self.model.name, asset.name, "manual", 1),
		)
		# The file was not adopted, moved, or made public.
		row = frappe.db.get_value(
			"File", manual.name, ["is_private", "attached_to_name", "owner"], as_dict=True
		)
		self.assertEqual(
			(row.is_private, row.attached_to_name, row.owner), (1, self.model.name, self.editor.name)
		)

	def test_the_page_is_told_the_documents_in_the_order_of_their_kinds_and_who_may_change_them(self):
		self._as(self.editor)
		add_product_document(self.model.name, self._upload("b-certificate.pdf").name, "certificate")
		add_product_document(self.model.name, self._upload("a-datasheet.pdf").name, "datasheet")
		add_product_document(self.model.name, self._upload("second-datasheet.pdf").name, "datasheet")
		told = product_documents(self.model.name)
		self.assertTrue(told["can_change"])
		self.assertEqual(
			[(document["kind"], document["label"]) for document in told["documents"]],
			[
				("Datasheet", "a-datasheet.pdf"),
				("Datasheet", "second-datasheet.pdf"),
				("Certificate", "b-certificate.pdf"),
			],
		)
		self.assertTrue(all(document["url"].startswith("/private/files/") for document in told["documents"]))
		kinds = [kind["media_role"] for kind in told["kinds"]]
		for role in ("datasheet", "manual", "sds", "certificate", "installation_guide"):
			self.assertIn(role, kinds)
		# A kind that takes pictures or a video only is not offered.
		self.assertNotIn("primary_image", kinds)
		self.assertNotIn("video", kinds)
		# A second document of one kind got a code of its own.
		self.assertTrue(frappe.db.exists("PIM Media Asset", "doc_drill_datasheet_2"))
		frappe.set_user(self.reviewer.name)
		seen = product_documents(self.model.name)
		self.assertEqual(len(seen["documents"]), 3)
		self.assertFalse(seen["can_change"])
		# Another product has none of them.
		frappe.set_user(self.editor.name)
		self.assertEqual(product_documents(self.other.name)["documents"], [])

	def test_only_a_pdf_attached_to_this_product_and_a_kind_that_takes_documents_are_accepted(self):
		loose = self._upload("loose.pdf", attached=False)
		elsewhere = self._upload("elsewhere.pdf", product=self.other)
		word = self._upload("manual.docx")
		good = self._upload("good.pdf")
		self._as(self.editor)
		before = frappe.db.count("PIM Media Asset")
		for file_name, role, words in (
			(loose.name, "manual", "this product's own page"),
			(elsewhere.name, "manual", "this product's own page"),
			(word.name, "manual", "Choose a PDF file. A Word or Excel file has to be saved as a PDF first."),
			("no-such-file", "manual", "was not uploaded"),
			(good.name, "primary_image", "Choose what kind of document this is"),
			(good.name, "no_such_kind", "Choose what kind of document this is"),
		):
			with self.subTest(file=file_name, role=role):
				with self.assertRaises(frappe.ValidationError) as caught:
					add_product_document(self.model.name, file_name, role)
				self.assertIn(words, str(caught.exception))
		with self.assertRaises(frappe.ValidationError):
			add_product_document("no-such-product", good.name, "manual")
		self.assertEqual(frappe.db.count("PIM Media Asset"), before)
		self.assertEqual(frappe.db.count("PIM Product Media", {"product_model": self.model.name}), 0)

	def test_viewer_and_reviewer_cannot_add_a_document_and_manager_can(self):
		manual = self._upload("refused.pdf")
		for user in (self.viewer, self.reviewer):
			frappe.set_user(user.name)
			try:
				with self.subTest(user=user.name):
					with self.assertRaises(frappe.PermissionError) as caught:
						add_product_document(self.model.name, manual.name, "manual")
					self.assertIn("may not add documents to products", str(caught.exception))
			finally:
				frappe.set_user("Administrator")
		self.assertEqual(frappe.db.count("PIM Product Media", {"product_model": self.model.name}), 0)
		self._as(self.manager)
		self.assertEqual(
			add_product_document(self.model.name, manual.name, "manual")["media_asset"], "doc_drill_manual"
		)

	def test_a_missing_document_points_at_the_one_step_route(self):
		from cetech_pim.services.quality_findings import _context
		from cetech_pim.services.quality_presentation import destination_for

		self._as(self.editor)
		context = _context(self.model.name, [])
		for role in ("manual", "datasheet", "sds", "certificate", "installation_guide"):
			with self.subTest(role=role):
				self.assertIn(role, context["document_roles"])
				found = destination_for({"fieldname": "media", "finding_key": f"media:{role}"}, context)
				self.assertEqual(found["kind"], "here")
				self.assertEqual(
					found["label"], "Use Documents and videos, Add a document, at the top of this product"
				)
		# A video and a picture of another kind have their one step too, and are sent to it.
		for role, label in (
			("video", "Use Documents and videos, Add a video, at the top of this product"),
			("alternate_image", "Use Pictures, Add more pictures, at the top of this product"),
			("in_use_image", "Use Pictures, Add pictures of another kind, at the top of this product"),
		):
			with self.subTest(role=role):
				self.assertNotIn(role, context["document_roles"])
				found = destination_for({"fieldname": "media", "finding_key": f"media:{role}"}, context)
				self.assertEqual((found["kind"], found["label"]), ("here", label))
		# A kind that takes a picture or a document keeps the full form.
		self.assertNotIn("flyer", context["document_roles"] | context["picture_roles"])
		found = destination_for({"fieldname": "media", "finding_key": "media:flyer"}, context)
		self.assertEqual(found["kind"], "new")
		# Someone who cannot create the asset cannot use the one-step route and is not sent to it.
		placer = dict(context, creatable={"PIM Product Media"})
		found = destination_for({"fieldname": "media", "finding_key": "media:manual"}, placer)
		self.assertEqual(found["kind"], "new")

	def test_a_document_the_pim_already_holds_goes_on_another_product_without_a_second_upload(self):
		self._as(self.editor)
		added = add_product_document(self.model.name, self._upload().name, "manual")
		assets, files = frappe.db.count("PIM Media Asset"), frappe.db.count("File")
		placed = use_product_document(self.other.name, added["media_asset"], "manual")
		self.assertEqual(placed["media_asset"], added["media_asset"])
		self.assertNotEqual(placed["product_media"], added["product_media"])
		# Nothing was uploaded or copied: both products show the same file.
		self.assertEqual((frappe.db.count("PIM Media Asset"), frappe.db.count("File")), (assets, files))
		first = product_documents(self.model.name)["documents"]
		second = product_documents(self.other.name)["documents"]
		self.assertEqual([(d["kind"], d["url"]) for d in second], [(d["kind"], d["url"]) for d in first])
		# The same document may also be another kind on the same product.
		use_product_document(self.other.name, added["media_asset"], "installation_guide")
		with self.assertRaises(frappe.ValidationError) as caught:
			use_product_document(self.other.name, added["media_asset"], "manual")
		self.assertIn("This document is already on this product as its Manual.", str(caught.exception))
		# Taken off and used again: the earlier placement is switched back on, not doubled.
		remove_product_document(placed["product_media"])
		again = use_product_document(self.other.name, added["media_asset"], "manual")
		self.assertEqual(again["product_media"], placed["product_media"])
		self.assertEqual(frappe.db.get_value("PIM Product Media", placed["product_media"], "enabled"), 1)

	def test_only_a_document_that_is_switched_on_is_taken_and_only_from_someone_who_may_add_one(self):
		self._as(self.editor)
		added = add_product_document(self.model.name, self._upload().name, "manual")
		picture = add_product_picture(self.model.name, self._upload("drill.png").name)
		for asset, role, words in (
			(picture["media_asset"], "manual", "Choose a document that is already in the PIM"),
			("no-such-asset", "manual", "Choose a document that is already in the PIM"),
			("", "manual", "Choose a document that is already in the PIM"),
			(added["media_asset"], "primary_image", "Choose what kind of document this is"),
		):
			with self.subTest(asset=asset, role=role):
				with self.assertRaises(frappe.ValidationError) as caught:
					use_product_document(self.other.name, asset, role)
				self.assertIn(words, str(caught.exception))
		frappe.db.set_value("PIM Media Asset", added["media_asset"], "enabled", 0)
		with self.assertRaises(frappe.ValidationError):
			use_product_document(self.other.name, added["media_asset"], "manual")
		frappe.db.set_value("PIM Media Asset", added["media_asset"], "enabled", 1)
		for user in (self.viewer, self.reviewer):
			frappe.set_user(user.name)
			with self.subTest(user=user.name):
				with self.assertRaises(frappe.PermissionError) as caught:
					use_product_document(self.other.name, added["media_asset"], "manual")
				self.assertIn("may not add documents to products", str(caught.exception))
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.count("PIM Product Media", {"product_model": self.other.name}), 0)

	def test_a_video_goes_on_a_product_by_its_web_address(self):
		"""Nothing is uploaded: the address is kept, and the video is listed after the documents."""
		address = "https://videos.example.com/watch?v=drill-in-use"
		self._as(self.editor)
		add_product_document(self.model.name, self._upload().name, "manual")
		added = add_product_video(self.model.name, f"  {address} ")
		self.assertEqual(added["media_asset"], "doc_drill_video")
		self.assertEqual(added["media_role"], "video")
		asset = frappe.get_doc("PIM Media Asset", added["media_asset"])
		self.assertEqual(
			(asset.asset_kind, asset.source_type, asset.external_url, asset.asset_name),
			("Video", "External URL", address, "Document Drill (Video)"),
		)
		told = product_documents(self.model.name)
		self.assertTrue(told["can_add_video"])
		self.assertEqual(
			[(each["kind"], each["label"], each["url"], each["is_video"]) for each in told["documents"]],
			[
				("Manual", "drill-manual.pdf", told["documents"][0]["url"], False),
				("Video", address, address, True),
			],
		)
		# The same video twice on one product is refused.
		with self.assertRaises(frappe.ValidationError) as caught:
			add_product_video(self.model.name, address)
		self.assertIn("already on this product", str(caught.exception))
		# On another product it is the same record, not a second one.
		assets = frappe.db.count("PIM Media Asset")
		elsewhere = add_product_video(self.other.name, address)
		self.assertEqual(elsewhere["media_asset"], added["media_asset"])
		self.assertEqual(frappe.db.count("PIM Media Asset"), assets)
		# Removed like a document; the page is told it was a video. Added again, the same
		# placement is switched on again.
		removed = remove_product_document(added["product_media"])
		self.assertTrue(removed["is_video"])
		self.assertEqual(frappe.db.get_value("PIM Product Media", added["product_media"], "enabled"), 0)
		self.assertEqual(len(product_documents(self.model.name)["documents"]), 1)
		again = add_product_video(self.model.name, address)
		self.assertEqual(again["product_media"], added["product_media"])
		with self.assertRaises(frappe.ValidationError):
			remove_product_picture(again["product_media"])

	def test_a_video_needs_a_full_web_address_and_a_login_that_may_add_one(self):
		self._as(self.editor)
		before = frappe.db.count("PIM Media Asset")
		for wrong in ("", "videos.example.com/watch", "ftp://videos.example.com/a.mp4", "drill video"):
			with self.subTest(address=wrong):
				with self.assertRaises(frappe.ValidationError) as caught:
					add_product_video(self.model.name, wrong)
				self.assertIn("starting with https://", str(caught.exception))
		with self.assertRaises(frappe.ValidationError):
			add_product_video("no-such-product", "https://videos.example.com/a")
		for user in (self.reviewer, self.viewer):
			frappe.set_user(user.name)
			with self.assertRaises(frappe.PermissionError):
				add_product_video(self.model.name, "https://videos.example.com/a")
		self.assertEqual(frappe.db.count("PIM Media Asset"), before)
		# With the kind switched off nothing is offered and nothing is taken.
		frappe.set_user("Administrator")
		frappe.db.set_value("PIM Media Role", "video", "enabled", 0)
		frappe.set_user(self.manager.name)
		self.assertFalse(product_documents(self.model.name)["can_add_video"])
		with self.assertRaises(frappe.ValidationError) as caught:
			add_product_video(self.model.name, "https://videos.example.com/a")
		self.assertIn("the kind Video is switched off", str(caught.exception))

	def test_removing_a_document_switches_its_placement_off_and_keeps_the_records(self):
		self._as(self.editor)
		added = add_product_document(self.model.name, self._upload().name, "manual")
		picture = add_product_picture(self.model.name, self._upload("drill.png").name)
		removed = remove_product_document(added["product_media"])
		self.assertEqual(removed["product_model"], self.model.name)
		self.assertEqual(frappe.db.get_value("PIM Product Media", added["product_media"], "enabled"), 0)
		self.assertTrue(frappe.db.exists("PIM Media Asset", added["media_asset"]))
		self.assertEqual(product_documents(self.model.name)["documents"], [])
		# Removing it again changes nothing and is not an error.
		remove_product_document(added["product_media"])
		# Each kind is removed in its own place, and says where the other is.
		with self.assertRaises(frappe.ValidationError) as caught:
			remove_product_document(picture["product_media"])
		self.assertIn("A picture is removed under the product's pictures", str(caught.exception))
		again = add_product_document(self.model.name, self._upload("new.pdf").name, "manual")
		with self.assertRaises(frappe.ValidationError):
			remove_product_picture(again["product_media"])
		frappe.set_user(self.reviewer.name)
		with self.assertRaises(frappe.PermissionError):
			remove_product_document(again["product_media"])
		self.assertEqual(frappe.db.get_value("PIM Product Media", again["product_media"], "enabled"), 1)
