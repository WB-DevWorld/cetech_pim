# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Cleaned copies of product pictures: made on the site, offered beside the original, used only
when a person accepts them. No outside call."""

import io
import json

import frappe

from cetech_pim.services import picture_copies, unit_pictures
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	make_attribute,
	make_family,
	make_group,
	make_item,
	make_model,
	make_offer,
	make_sku,
	make_user,
)
from cetech_pim.tests.test_ai_writeups import _add_picture, _png_bytes


def _image(data):
	from PIL import Image

	return Image.open(io.BytesIO(data))


class TestCleaning(PIMTestCase):
	def test_a_picture_is_trimmed_and_set_on_a_white_square(self):
		data, found = picture_copies.clean_picture(_png_bytes(size=(1600, 1000)), 1200)
		image = _image(data)
		self.assertEqual(image.format, "JPEG")
		self.assertEqual(image.size, (1200, 1200))
		self.assertTrue(found["trimmed"])
		self.assertTrue(found["white_background"])
		self.assertFalse(found["enlarged"])
		for corner in ((0, 0), (1199, 0), (0, 1199), (1199, 1199)):
			self.assertTrue(all(channel >= 245 for channel in image.convert("RGB").getpixel(corner)), corner)
		# The red box now fills the square, less the margin.
		red, green, _blue = image.convert("RGB").getpixel((600, 600))
		self.assertGreater(red, 150)
		self.assertLess(green, 90)

	def test_a_small_or_dark_picture_is_said_to_be_so(self):
		_data, found = picture_copies.clean_picture(
			_png_bytes(size=(400, 300), background=(90, 90, 90)), 1200
		)
		self.assertTrue(found["enlarged"])
		self.assertFalse(found["white_background"])
		notes = picture_copies._notes(found, 1200)
		self.assertIn("The background was not removed", notes)
		self.assertIn("not white and was kept", notes)
		self.assertIn("may look soft", notes)

	def test_a_copy_still_says_that_the_picture_was_made_with_ai(self):
		said = b'<x:xmpmeta><rdf:li Iptc4xmpExt:DigitalSourceType="trainedAlgorithmicMedia"/></x:xmpmeta>'
		out = io.BytesIO()
		_image(_png_bytes()).convert("RGB").save(out, "JPEG", xmp=said)
		data, _found = picture_copies.clean_picture(out.getvalue(), 1200)
		self.assertEqual(_image(data).info["xmp"], said)
		# Only in signed Content Credentials, which a copy cannot keep.
		word = b"http://cv.iptc.org/newscodes/digitalsourcetype/trainedAlgorithmicMedia"
		block = b"\x71digitalSourceType\x78\x45" + word + b"\x6b"
		out = io.BytesIO()
		_image(_png_bytes()).convert("RGB").save(out, "JPEG")
		plain = out.getvalue()
		signed = plain[:2] + b"\xff\xeb" + (len(block) + 2).to_bytes(2, "big") + block + plain[2:]
		data, _found = picture_copies.clean_picture(signed, 1200)
		self.assertIn(b"DigitalSourceType>" + word + b"<", _image(data).info["xmp"])
		data, _found = picture_copies.clean_picture(_png_bytes(), 1200)
		self.assertNotIn("xmp", _image(data).info)


class TestPictureCopies(PIMTestCase):
	def setUp(self):
		super().setUp()
		group = make_group("pcp_group", "Copies")
		note = make_attribute("pcp_note", "Note", group.name, "Text")
		family = make_family("pcp_family", "Copy Family", [{"attribute": note.name}])
		self.product = make_model("pcp_drill", "Copy Drill", family.name)
		self.editor = make_user("pcp.editor@example.com", "PIM Editor")
		self.reviewer = make_user("pcp.reviewer@example.com", "PIM Reviewer")
		frappe.clear_cache()
		_add_picture(self, self.product.name)
		self.original = frappe.get_all(
			"PIM Product Media",
			filters={"product_model": self.product.name, "media_role": "primary_image", "enabled": 1},
			fields=["name", "media_asset"],
		)[0]

	def as_user(self, user):
		frappe.set_user(user.name)
		self.addCleanup(frappe.set_user, "Administrator")

	def test_an_editor_makes_a_copy_and_accepts_it_the_original_is_kept(self):
		self.as_user(self.editor)
		made = picture_copies.make_picture_copies(self.product.name)
		self.assertEqual((made["made"], made["already"]), (1, 0))
		self.assertEqual(picture_copies.make_picture_copies(self.product.name)["already"], 1)
		listed = picture_copies.picture_copies(self.product.name)
		self.assertTrue(listed["may_decide"])
		copy = listed["copies"][0]
		self.assertIn("The background was not removed", copy.notes)
		record = frappe.get_doc("PIM Picture Copy", copy.name)
		self.assertEqual((record.background_removed, record.made_by_ai, record.copy_size), (0, 0, 1200))
		self.assertEqual(_image(frappe.get_doc("File", record.copy_file).get_content()).size, (1200, 1200))
		# Nothing on the product changed yet.
		self.assertTrue(frappe.db.get_value("PIM Product Media", self.original.name, "enabled"))
		answer = picture_copies.decide_picture_copy(copy.name, "accept")
		self.assertEqual(answer["status"], "Accepted")
		self.assertFalse(frappe.db.get_value("PIM Product Media", self.original.name, "enabled"))
		self.assertTrue(frappe.db.get_value("PIM Media Asset", self.original.media_asset, "enabled"))
		main = frappe.get_all(
			"PIM Product Media",
			filters={"product_model": self.product.name, "media_role": "primary_image", "enabled": 1},
			pluck="media_asset",
		)
		self.assertEqual(main, [answer["media_asset"]])
		# The accepted copy is not copied again.
		self.assertEqual(picture_copies.make_picture_copies(self.product.name)["made"], 0)

	def test_a_copy_is_made_of_one_picture_by_itself(self):
		_add_picture(self, self.product.name, role="alternate_image", file_name="drill-side.png")
		side = frappe.db.get_value(
			"PIM Product Media",
			{"product_model": self.product.name, "media_role": "alternate_image", "enabled": 1},
		)
		self.as_user(self.editor)
		made = picture_copies.make_picture_copies(self.product.name, product_media=side)
		self.assertEqual((made["made"], made["already"]), (1, 0))
		copies = picture_copies.picture_copies(self.product.name)["copies"]
		self.assertEqual([copy.product_media for copy in copies], [side])
		# Asked for again, it is there already; the other picture still has none.
		self.assertEqual(
			picture_copies.make_picture_copies(self.product.name, product_media=side)["already"], 1
		)
		self.assertEqual(picture_copies.make_picture_copies(self.product.name)["made"], 1)
		with self.assertRaisesRegex(frappe.ValidationError, "no longer on the product"):
			picture_copies.make_picture_copies(self.product.name, product_media="PIM-PMED-NONE")
		frappe.set_user(self.reviewer.name)
		with self.assertRaises(frappe.PermissionError):
			picture_copies.make_picture_copies(self.product.name, product_media=side)

	def test_a_copy_keeps_the_pack_its_picture_shows(self):
		"""D77: what people said of the picture is as true of its cleaned copy."""
		sku = make_sku(self.product.name, make_item("PCP-ITEM", item_name="Copy Drill").name).name
		make_offer("pcp-one", sku, "1 piece")
		make_offer("pcp-box", sku, "Box of 12", quantity=12, pack_unit="Box")
		self.as_user(self.editor)
		unit_pictures.mark(self.original.name, json.dumps(["12 box"]))
		picture_copies.make_picture_copies(self.product.name)
		copy = picture_copies.picture_copies(self.product.name)["copies"][0]
		answer = picture_copies.decide_picture_copy(copy.name, "accept")
		placed = frappe.get_doc("PIM Product Media", {"media_asset": answer["media_asset"], "enabled": 1})
		self.assertEqual(
			[(row.unit_key, row.unit_label) for row in placed.shown_units], [("12 box", "Box of 12")]
		)

	def test_a_refused_copy_changes_nothing(self):
		self.as_user(self.editor)
		picture_copies.make_picture_copies(self.product.name)
		copy = picture_copies.picture_copies(self.product.name)["copies"][0]
		self.assertEqual(picture_copies.decide_picture_copy(copy.name, "refuse")["status"], "Refused")
		self.assertTrue(frappe.db.get_value("PIM Product Media", self.original.name, "enabled"))
		with self.assertRaisesRegex(frappe.ValidationError, "already decided"):
			picture_copies.decide_picture_copy(copy.name, "accept")

	def test_a_reviewer_cannot_make_or_accept_copies(self):
		picture_copies.make_picture_copies(self.product.name)
		copy = picture_copies.picture_copies(self.product.name)["copies"][0]
		self.as_user(self.reviewer)
		self.assertFalse(picture_copies.picture_copies(self.product.name)["may_decide"])
		with self.assertRaises(frappe.PermissionError):
			picture_copies.make_picture_copies(self.product.name)
		with self.assertRaises(frappe.PermissionError):
			picture_copies.decide_picture_copy(copy.name, "accept")

	def test_a_copy_is_not_accepted_outside_draft_and_enrichment(self):
		picture_copies.make_picture_copies(self.product.name)
		copy = picture_copies.picture_copies(self.product.name)["copies"][0]
		frappe.db.set_value("PIM Product Model", self.product.name, "editorial_state", "Ready for Review")
		self.as_user(self.editor)
		self.assertIn(
			"ask a PIM Reviewer to send it back with Actions > Request Changes",
			picture_copies.picture_copies(self.product.name)["lock"],
		)
		with self.assertRaisesRegex(frappe.ValidationError, "Draft or Enrichment"):
			picture_copies.decide_picture_copy(copy.name, "accept")
		self.assertTrue(frappe.db.get_value("PIM Product Media", self.original.name, "enabled"))
