# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""White backgrounds for photos taken on a plain surface (D46)."""

import io
from unittest.mock import patch

import frappe
from PIL import Image, ImageDraw, ImageFilter

from cetech_pim.services import cut_out, picture_copies, simple
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.test_picture_copies import TestPictureCopies

SIDE = (900, 700)
BOX = (300, 200, 600, 480)


def photo(background=(190, 175, 150), product=(170, 30, 40), shadow=True):
	"""A box on a table: light falls off to one side, the surface has a grain, and there is a shadow."""
	light = Image.linear_gradient("L").rotate(90).resize(SIDE).point(lambda value: 225 + value // 9)
	image = Image.composite(Image.new("RGB", SIDE, background), Image.new("RGB", SIDE), light)
	if shadow:
		dark = Image.new("L", SIDE, 0)
		ImageDraw.Draw(dark).ellipse((270, 440, 640, 520), fill=110)
		image.paste((0, 0, 0), (0, 0), dark.filter(ImageFilter.GaussianBlur(18)))
	ImageDraw.Draw(image).rectangle(BOX, fill=product)
	grain = Image.effect_noise(SIDE, 6).convert("RGB")
	return Image.blend(image, grain, 0.03)


def found_share(mask):
	"""How much of what was found and of the real box is the same, from 0 to 1."""
	real = Image.new("1", mask.size)
	ImageDraw.Draw(real).rectangle(BOX, fill=1)
	pairs = list(zip(real.tobytes("raw", "L"), mask.point(lambda v: 255 * (v > 127)).tobytes(), strict=True))
	return sum(bool(a and b) for a, b in pairs) / sum(bool(a or b) for a, b in pairs)


class TestFinding(PIMTestCase):
	def test_the_product_is_found_on_a_plain_surface_without_its_shadow(self):
		for background, product in (
			((190, 175, 150), (170, 30, 40)),
			((190, 175, 150), (245, 245, 245)),
			((225, 225, 222), (30, 30, 32)),
			((120, 90, 60), (240, 170, 20)),
		):
			mask, reason = cut_out.find(photo(background, product))
			self.assertIsNone(reason, (background, product))
			self.assertGreater(found_share(mask), 0.93, (background, product))

	def test_a_product_of_the_same_colour_is_refused(self):
		self.assertEqual(
			cut_out.find(photo((200, 200, 200), (201, 201, 201), shadow=False)), (None, cut_out.TOO_ALIKE)
		)

	def test_a_busy_background_is_refused(self):
		busy = photo()
		draw = ImageDraw.Draw(busy)
		for at in range(0, SIDE[0], 60):
			draw.rectangle((at, 0, at + 30, SIDE[1]), fill=(40, 90, 120 + at % 100))
		draw.rectangle(BOX, fill=(170, 30, 40))
		self.assertEqual(cut_out.find(busy), (None, cut_out.NOT_PLAIN))

	def test_the_product_keeps_its_own_colours(self):
		image = photo()
		data, found = picture_copies.clean_picture(_bytes(image), 1200, clear=True)
		self.assertTrue(found["cleared"])
		copy = Image.open(io.BytesIO(data)).convert("RGB")
		self.assertEqual(copy.getpixel((3, 3)), (255, 255, 255))
		was, now = image.getpixel((450, 340)), copy.getpixel((600, 600))
		self.assertLess(max(abs(a - b) for a, b in zip(was, now, strict=True)), 12)


def _bytes(image):
	buffer = io.BytesIO()
	image.save(buffer, format="PNG")
	return buffer.getvalue()


class TestWhiteBackgrounds(TestPictureCopies):
	"""The tests of the copies run here too: a picture that is white already is treated as before."""

	def setUp(self):
		super().setUp()
		self.switch(1)

	def switch(self, on):
		frappe.db.set_single_value("PIM Settings", picture_copies.SWITCH, on)

	def with_photo(self, image):
		"""Puts this photo in the place of the product's picture file."""
		data = _bytes(image)
		file = frappe.db.get_value("PIM Media Asset", self.original.media_asset, "file")
		with open(frappe.get_doc("File", file).get_full_path(), "wb") as kept:
			kept.write(data)
		return data

	def test_switched_off_the_page_and_the_copies_are_as_before(self):
		data = self.with_photo(photo())
		self.switch(0)
		self.as_user(self.editor)
		with patch.object(cut_out, "find", side_effect=AssertionError("not to be used")):
			before, _found = picture_copies.clean_picture(data, 1200)
			picture_copies.make_picture_copies(self.product.name)
			record = frappe.get_last_doc("PIM Picture Copy")
			self.assertEqual(record.background_removed, 0)
			self.assertIn("The background was not removed", record.notes)
			self.assertEqual(before, picture_copies.clean_picture(data, 1200)[0])
			self.assertNotIn("white_backgrounds", simple.product(self.product.name))
			with self.assertRaisesRegex(frappe.ValidationError, "switched off"):
				picture_copies.make_white_backgrounds(self.product.name)
		# It starts off.
		self.assertEqual(frappe.get_meta("PIM Settings").get_field(picture_copies.SWITCH).default, "0")

	def test_an_editor_makes_one_on_the_page_and_chooses_it(self):
		self.with_photo(photo())
		self.as_user(self.editor)
		answer = picture_copies.make_white_backgrounds(self.product.name)
		self.assertEqual((answer["made"], answer["not_cleared"]), (1, []))
		[copy] = answer["product"]["white_backgrounds"]["copies"]
		record = frappe.get_doc("PIM Picture Copy", copy["name"])
		self.assertEqual((record.background_removed, record.made_by_ai), (1, 0))
		self.assertIn("Nothing on the product was drawn", record.notes)
		# The product keeps its photo until a person chooses.
		self.assertTrue(frappe.db.get_value("PIM Product Media", self.original.name, "enabled"))
		page = picture_copies.choose_white_background(copy["name"], "accept")
		self.assertEqual(page["white_backgrounds"]["copies"], [])
		self.assertFalse(frappe.db.get_value("PIM Product Media", self.original.name, "enabled"))
		self.assertTrue(frappe.db.get_value("PIM Media Asset", self.original.media_asset, "enabled"))

	def test_one_picture_is_made_white_by_itself(self):
		from cetech_pim.tests.test_ai_writeups import _add_picture

		self.with_photo(photo())
		_add_picture(
			self, self.product.name, role="alternate_image", content=_bytes(photo()), file_name="wb-side.png"
		)
		side = frappe.db.get_value(
			"PIM Product Media",
			{"product_model": self.product.name, "media_role": "alternate_image", "enabled": 1},
		)
		self.as_user(self.editor)
		answer = picture_copies.make_white_backgrounds(self.product.name, product_media=side)
		self.assertEqual((answer["made"], answer["not_cleared"]), (1, []))
		[copy] = answer["product"]["white_backgrounds"]["copies"]
		self.assertEqual(frappe.db.get_value("PIM Picture Copy", copy["name"], "product_media"), side)
		# The main picture was not touched: it has no copy, and can still be asked for.
		self.assertEqual(frappe.db.count("PIM Picture Copy", {"product_media": self.original.name}), 0)
		self.assertEqual(picture_copies.make_white_backgrounds(self.product.name)["made"], 1)

	def test_a_photo_that_cannot_be_cleared_gives_a_reason_and_no_copy(self):
		self.with_photo(photo((200, 200, 200), (201, 201, 201), shadow=False))
		self.as_user(self.editor)
		answer = picture_copies.make_white_backgrounds(self.product.name)
		self.assertEqual(answer["made"], 0)
		self.assertIn("nearly the same colour", answer["not_cleared"][0]["why"])
		self.assertEqual(answer["product"]["white_backgrounds"]["copies"], [])

	def test_a_white_background_is_left_alone(self):
		self.as_user(self.editor)
		answer = picture_copies.make_white_backgrounds(self.product.name)
		self.assertEqual((answer["made"], answer["already"], answer["not_cleared"]), (0, 1, []))

	def test_a_reviewer_makes_and_chooses_none(self):
		self.as_user(self.reviewer)
		self.assertFalse(simple.product(self.product.name)["white_backgrounds"]["may"])
		with self.assertRaises(frappe.PermissionError):
			picture_copies.make_white_backgrounds(self.product.name)
