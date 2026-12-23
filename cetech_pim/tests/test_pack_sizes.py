# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Packed size and weight on the simple page (D40), as the people who fill them in."""

import json

import frappe

from cetech_pim.services import pack_sizes, simple
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	ensure_language,
	ensure_measured_uom,
	make_attribute,
	make_family,
	make_group,
	make_item,
	make_option,
	make_user,
)


class TestPackSizes(PIMTestCase):
	def setUp(self):
		super().setUp()
		ensure_language("en-GH")
		ensure_measured_uom("Centimeter", "Length")
		# As ERPNext files it on every site its setup wizard has run on.
		ensure_measured_uom("Kg", "Mass")
		group = make_group("ps_group", "Pack sizes")
		make_attribute("ps_colour", "Colour", group.name, "Select")
		options = [make_option("ps_colour", code, code.title()).name for code in ("red", "blue")]
		make_family(
			"ps_paint", "Pack Paint", [{"attribute": "ps_colour", "required": 1, "variant_dimension": 1}]
		)
		items = [make_item(f"PS-ITEM-{number}").name for number in range(2)]
		self.editor = make_user("ps.editor@example.com", "PIM Editor").name
		self.other = make_user("ps.other@example.com", "PIM Editor").name
		self.viewer = make_user("ps.viewer@example.com", "PIM Viewer").name
		frappe.set_user(self.editor)
		self.product = simple.add_product("Pack gloss paint", "ps_paint")["name"]
		simple.add_versions(
			self.product,
			json.dumps(
				[
					{"values": {"ps_colour": option}, "erp_item": item}
					for option, item in zip(options, items, strict=True)
				]
			),
		)

	def save(self, offer, every=0, **values):
		return pack_sizes.save(self.product, offer, json.dumps(values), every)

	def full(self, **changes):
		return {
			"sizes": ["20", "20", "25.5"],
			"size_unit": "Centimeter",
			"weight": "5.2",
			"weight_unit": "Kg",
			"source": "Measured",
			**changes,
		}

	def test_a_measured_pack_keeps_who_measured_it(self):
		page = pack_sizes.read(self.product)
		self.assertEqual(len(page["rows"]), 2)
		self.assertTrue(page["can_edit"])
		self.assertIn("Kg", page["weight_units"])
		offer = page["rows"][0]["offer"]
		row = self.save(offer, **self.full(fragile=1))["rows"][0]
		self.assertEqual(row["sizes"], [20, 20, 25.5])
		self.assertEqual((row["weight"], row["weight_unit"], row["fragile"]), (5.2, "Kg", 1))
		self.assertEqual(frappe.db.get_value("PIM Offer Logistics", offer, "measured_by"), self.editor)
		# Someone else ticks a box: the sizes are still the first person's.
		frappe.set_user(self.other)
		self.save(offer, **self.full(fragile=0))
		self.assertEqual(frappe.db.get_value("PIM Offer Logistics", offer, "measured_by"), self.editor)
		self.save(offer, **self.full(weight="5.3"))
		self.assertEqual(frappe.db.get_value("PIM Offer Logistics", offer, "measured_by"), self.other)
		row = self.save(offer, **self.full(source="Estimated"))["rows"][0]
		self.assertEqual(row["measured"], "")

	def test_the_same_for_every_version(self):
		offer = pack_sizes.read(self.product)["rows"][0]["offer"]
		rows = self.save(offer, every=1, **self.full())["rows"]
		self.assertEqual([row["weight"] for row in rows], [5.2, 5.2])

	def test_what_is_missing_is_said_and_empty_boxes_clear_it(self):
		offer = pack_sizes.read(self.product)["rows"][0]["offer"]
		for changes, words in (
			({"sizes": ["20", "", ""]}, "together"),
			({"source": ""}, "how you know"),
			({"weight": "heavy"}, "in figures"),
			({"weight": "-1"}, "in figures"),
			({"weight": "nan"}, "in figures"),
		):
			with self.assertRaisesRegex(frappe.ValidationError, words):
				self.save(offer, **self.full(**changes))
		self.save(offer, **self.full())
		row = self.save(offer, sizes=["", "", ""], weight="", source="Measured")["rows"][0]
		self.assertEqual((row["sizes"], row["weight"], row["source"]), ([None] * 3, None, ""))

	def test_only_who_may_and_only_this_products_packs(self):
		offer = pack_sizes.read(self.product)["rows"][0]["offer"]
		with self.assertRaises(frappe.ValidationError):
			self.save("no-such-offer", **self.full())
		frappe.set_user(self.viewer)
		self.assertFalse(pack_sizes.read(self.product)["can_edit"])
		with self.assertRaises(frappe.PermissionError):
			self.save(offer, **self.full())
		frappe.set_user("Administrator")
		frappe.db.set_value("PIM Product Model", self.product, "editorial_state", "Approved")
		with self.assertRaisesRegex(frappe.ValidationError, "approved"):
			self.save(offer, **self.full())
