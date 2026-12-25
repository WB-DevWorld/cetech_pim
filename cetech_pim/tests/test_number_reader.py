# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""One reader for typed numbers (D63): what it understands, and that every place uses it."""

import json
from pathlib import Path

import frappe

from cetech_pim.patches.v0_35 import numbers_below_zero
from cetech_pim.services import bulk_items, from_items, number_reader, pack_sizes, product_import, simple
from cetech_pim.services.ai.proposals import typed_value
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	ensure_language,
	ensure_measured_uom,
	make_attribute,
	make_family,
	make_group,
	make_user,
)

WAYS = json.loads((Path(__file__).parent / "number_ways.json").read_text(encoding="utf-8"))["ways"]
Refused = frappe.ValidationError


class TestTheTable(PIMTestCase):
	def test_every_way_of_writing_a_number(self):
		self.assertGreater(len(WAYS), 20)
		for typed, means in WAYS:
			with self.subTest(typed=typed):
				number, problem = number_reader.understood(typed)
				if isinstance(means, list):
					self.assertIsNone(number)
					for reading in means:
						self.assertIn(f"{reading:g}" if abs(reading) < 1000 else str(reading), problem)
				elif means is None:
					self.assertIsNone(number)
					self.assertTrue(problem)
				else:
					self.assertEqual((number, problem), (means, ""))

	def test_a_number_that_is_one_already_stays_what_it_is(self):
		for value, means in ((4, 4), (2.5, 2.5), (1250.125, 1250.125), (0.00001, 0.00001), (-3, -3)):
			self.assertEqual(number_reader.understood(value), (means, ""))
		for value in (float("nan"), float("inf"), None, ""):
			self.assertTrue(number_reader.understood(value)[1])

	def test_an_unclear_one_is_asked_with_both_readings(self):
		with self.assertRaisesRegex(Refused, "two ways, as 1250 or as 1.25.*without a comma"):
			number_reader.read_number("1,250")

	def test_below_zero_is_refused_unless_it_is_allowed(self):
		with self.assertRaisesRegex(Refused, "below zero"):
			number_reader.read_number("-5")
		self.assertEqual(number_reader.read_number("-5", below_zero=True), -5)


class TestEveryPlaceReadsAlike(PIMTestCase):
	def setUp(self):
		super().setUp()
		ensure_language("en-GH")
		self.litre = ensure_measured_uom("NR Litre", "Volume")
		self.celsius = ensure_measured_uom("NR Celsius", "Temperature")
		group = make_group("nr_group", "Numbers").name
		make_attribute("nr_volts", "Volts", group, "Decimal")
		make_attribute("nr_pieces", "Pieces", group, "Integer")
		make_attribute("nr_volume", "Volume", group, "Measurement")
		make_attribute("nr_heat", "Lowest heat", group, "Measurement")
		make_attribute("nr_offset", "Offset", group, "Decimal", can_be_below_zero=1)
		codes = ("nr_volts", "nr_pieces", "nr_volume", "nr_heat", "nr_offset")
		make_family("nr_tool", "Number tool", [{"attribute": code} for code in codes])
		self.editor = make_user("nr.editor@example.com", "PIM Editor").name
		frappe.set_user(self.editor)
		self.product = simple.add_product("Number drill", "nr_tool")["name"]

	def saved(self, attribute, value):
		page = simple.save(self.product, {"details": {attribute: value}})
		return next(row["value"] for row in page["details"] if row["attribute"] == attribute)

	def test_the_page(self):
		self.assertEqual(self.saved("nr_volts", "1,5"), 1.5)
		self.assertEqual(self.saved("nr_volts", "12,50"), 12.5)
		self.assertEqual(self.saved("nr_volts", "1 250,5"), 1250.5)
		self.assertEqual(self.saved("nr_pieces", "1,250,000"), 1250000)
		self.assertEqual(self.saved("nr_volume", {"value": "2,5", "uom": self.litre}), 2.5)
		for value, words in (("1,250", "two ways"), ("nan", "not a number"), ("inf", "not a number")):
			with self.assertRaisesRegex(Refused, words):
				self.saved("nr_volts", value)
		with self.assertRaisesRegex(Refused, "whole number"):
			self.saved("nr_pieces", "1,5")

	def test_below_zero_only_where_the_detail_takes_it(self):
		self.assertEqual(self.saved("nr_heat", {"value": "-18", "uom": self.celsius}), -18)
		self.assertEqual(self.saved("nr_offset", "-2,5"), -2.5)
		with self.assertRaisesRegex(Refused, "Can Be Below Zero"):
			self.saved("nr_volts", "-5")
		with self.assertRaisesRegex(Refused, "below zero"):
			self.saved("nr_volume", {"value": "-5", "uom": self.litre})

	def test_an_attribute_that_holds_one_already_goes_on_taking_it(self):
		self.saved("nr_volts", "5")
		frappe.db.set_value(
			"PIM Product Attribute Value",
			{"parent": self.product, "attribute": "nr_volts"},
			"value_decimal",
			-5,
		)
		numbers_below_zero.execute()
		numbers_below_zero.execute()
		ticked = frappe.get_all(
			"PIM Attribute", filters={"name": ["like", "nr_%"], "can_be_below_zero": 1}, pluck="name"
		)
		self.assertEqual(sorted(ticked), ["nr_offset", "nr_volts"])
		self.assertEqual(self.saved("nr_volts", "-7"), -7)

	def test_the_boxes_for_size_and_weight(self):
		figures = pack_sizes.read_figures(
			{"sizes": ["1,5", "12,50", "3"], "size_unit": "Centimeter", "weight": "0,25", "weight_unit": "Kg"}
		)
		self.assertEqual((figures["sizes"], figures["weight"]), ([1.5, 12.5, 3], 0.25))
		with self.assertRaisesRegex(Refused, "two ways"):
			pack_sizes.read_figures({"weight": "1,250"})

	def test_a_sheet(self):
		column = {"label": "Volts", "data_type": "Decimal", "attribute": "nr_volts"}
		self.assertEqual(product_import._typed(column, "1,5"), {"value_decimal": 1.5})
		self.assertEqual(
			product_import._typed(column, product_import._cell(0.00001)), {"value_decimal": 0.00001}
		)
		with self.assertRaisesRegex(Refused, "^Volts: 1,250 can be read in two ways"):
			product_import._typed(column, "1,250")
		with self.assertRaisesRegex(Refused, "^Volts: -5 is below zero"):
			product_import._typed(column, "-5")

	def test_a_version_typed_on_the_page(self):
		dimension = frappe._dict(attribute="nr_volts", attribute_name="Volts", data_type="Decimal")
		self.assertEqual(bulk_items._typed(dimension, "1,5"), {"value_decimal": 1.5})
		with self.assertRaisesRegex(Refused, "two ways"):
			bulk_items._typed(dimension, "1,250")
		whole = frappe._dict(attribute="nr_pieces", attribute_name="Pieces", data_type="Integer")
		with self.assertRaisesRegex(Refused, "whole number"):
			bulk_items._typed(whole, "1,5")

	def test_an_item_from_erpnext(self):
		dimension = frappe._dict(attribute="nr_volume", attribute_name="Volume", data_type="Measurement")
		self.assertEqual(
			from_items._as_pim_value(dimension, "Size", "2,5 NR Litre"), {"value": "2.5", "uom": self.litre}
		)
		with self.assertRaisesRegex(Refused, "two ways"):
			from_items._as_pim_value(dimension, "Size", "1,250 NR Litre")

	def test_a_value_the_ai_read(self):
		volts = {"attribute": "nr_volts", "data_type": "Decimal"}
		self.assertEqual(typed_value(volts, "1,5"), {"value": "1.5"})
		self.assertIn("comma", typed_value(volts, "1,250")["error"])
		self.assertIn("not a number", typed_value(volts, "nan")["error"])
