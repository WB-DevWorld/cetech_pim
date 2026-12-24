# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Drawings from measured sizes (D45)."""

import io

import frappe

from cetech_pim.services import pack_sizes, simple, size_drawings
from cetech_pim.tests import test_pack_sizes
from cetech_pim.tests.factories import ensure_measured_uom


class TestSizeDrawings(test_pack_sizes.TestPackSizes):
	"""The size tests run here too: they hold with the switch on."""

	def setUp(self):
		super().setUp()
		self.switch(1)
		self.offers = [row["offer"] for row in pack_sizes.read(self.product)["rows"]]

	def switch(self, on):
		frappe.db.set_single_value("PIM Settings", size_drawings.SWITCH, on)

	def drawings(self):
		return [
			row for row in simple.product(self.product)["pictures"] if row["media_role"] == size_drawings.ROLE
		]

	def test_switched_off_nothing_is_offered_drawn_or_kept(self):
		self.switch(0)
		before = {name: frappe.db.count(name) for name in ("File", "PIM Media Asset", "PIM Product Media")}
		page = self.save(self.offers[0], every=1, **self.full())
		self.assertNotIn("drawings", page)
		with self.assertRaises(frappe.ValidationError):
			size_drawings.make(self.product)
		self.assertEqual(self.drawings(), [])
		self.assertEqual({name: frappe.db.count(name) for name in before}, before)
		# It starts off.
		self.assertEqual(frappe.get_meta("PIM Settings").get_field(size_drawings.SWITCH).default, "0")

	def test_one_size_for_every_version_is_one_drawing(self):
		page = self.save(self.offers[0], every=1, **self.full())
		self.assertEqual((page["drawings"]["possible"], page["drawings"]["missing"]), (1, 1))
		size_drawings.make(self.product)
		[drawing] = self.drawings()
		self.assertEqual(
			drawing["alt_text"], "Drawing of the pack with its length, width and height: 20 by 20 by 25.5 cm"
		)
		self.assertEqual(drawing["versions"], [])
		self.assertEqual(pack_sizes.read(self.product)["drawings"]["missing"], 0)
		# A second press makes no second drawing.
		size_drawings.make(self.product)
		self.assertEqual(len(self.drawings()), 1)

	def test_versions_with_their_own_size_get_their_own_drawing(self):
		self.save(self.offers[0], **self.full())
		self.save(self.offers[1], **self.full(sizes=["40", "20", "25.5"]))
		size_drawings.make(self.product)
		drawings = self.drawings()
		self.assertEqual({row["versions"][0]["label"] for row in drawings}, {"Red", "Blue"})
		for row in drawings:
			first = "40" if "40 by" in row["alt_text"] else "20"
			label = pack_sizes.read(self.product)["rows"][1 if first == "40" else 0]["label"]
			self.assertIn(row["versions"][0]["label"], label)

	def test_a_size_that_was_not_measured_is_never_drawn(self):
		for source in ("Estimated", "From Supplier"):
			page = self.save(self.offers[0], every=1, **self.full(source=source))
			self.assertEqual(page["drawings"]["possible"], 0)
			with self.assertRaises(frappe.ValidationError):
				size_drawings.make(self.product)

	def test_a_drawing_goes_when_its_size_changes(self):
		self.save(self.offers[0], every=1, **self.full())
		size_drawings.make(self.product)
		# The weight is not on it.
		self.save(self.offers[0], every=1, **self.full(weight="6"))
		self.assertEqual(len(self.drawings()), 1)
		page = self.save(self.offers[0], every=1, **self.full(sizes=["21", "20", "25.5"]))
		self.assertEqual(self.drawings(), [])
		self.assertEqual(page["drawings"]["missing"], 1)
		size_drawings.make(self.product)
		self.assertIn("21 by", self.drawings()[0]["alt_text"])
		frappe.set_user("Administrator")
		for offer in self.offers:
			frappe.delete_doc("PIM Offer Logistics", offer)
		self.assertEqual(self.drawings(), [])

	def test_the_size_of_the_product_comes_before_that_of_its_pack(self):
		self.save(self.offers[0], every=1, **self.full())
		frappe.set_user("Administrator")
		for sku in frappe.get_all("PIM SKU", filters={"product_model": self.product}, pluck="name"):
			frappe.get_doc(
				{
					"doctype": "PIM SKU Logistics",
					"sku": sku,
					"length": 150,
					"width": 100,
					"height": 200,
					"dimension_uom": ensure_millimetre(),
					"measurement_source": "Measured",
				}
			).insert()
		[drawing] = size_drawings.plan(self.product).values()
		self.assertEqual((drawing["kind"], drawing["sizes"]), ("product", [15, 10, 20]))

	def test_a_viewer_makes_none(self):
		self.save(self.offers[0], every=1, **self.full())
		frappe.set_user(self.viewer)
		with self.assertRaises(frappe.PermissionError):
			size_drawings.make(self.product)

	def test_the_picture_is_square_and_white_at_its_edges(self):
		from PIL import Image

		for sizes in ([20, 20, 25], [600, 2, 2], [0.5, 80, 1.25]):
			image = Image.open(io.BytesIO(size_drawings.draw(sizes, pack=True)))
			self.assertEqual(image.size, (size_drawings.SIDE, size_drawings.SIDE))
			edge = [image.getpixel((at, y)) for at in range(0, image.width, 7) for y in (0, image.height - 1)]
			edge += [
				image.getpixel((x, at)) for at in range(0, image.height, 7) for x in (0, image.width - 1)
			]
			self.assertEqual(set(edge), {(255, 255, 255)})


def ensure_millimetre():
	ensure_measured_uom("Millimeter", "Length")
	return "Millimeter"
