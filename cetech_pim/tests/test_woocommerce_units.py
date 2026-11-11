# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Store text keeps the unit of a measurement.

The plan builder is a pure function of snapshot payloads, so these tests
build payloads by hand and need no site data.
"""

import unittest

from cetech_pim.publication.woocommerce.transform import _option_text, build_woocommerce_plan


def _attribute(code, name, data_type, value, unit=None):
	return {
		"attribute_code": code,
		"attribute_name": name,
		"data_type": data_type,
		"value": value,
		"unit": unit,
		"option_code": None,
	}


def _payload(listing, item_code, label, attributes):
	return {
		"attributes": attributes,
		"content": {"title": "Cordless drill"},
		"erp_reference": {"item_code": item_code},
		"listing": {"listing": listing},
		"offer": {"display_label": label},
		"product": {"product_model_code": "drill", "family_code": "power_drills"},
	}


def _spec(topology, payloads, dimensions=()):
	return {
		"topology": topology,
		"profile": "PIM-WOO-TEST",
		"variant_dimensions": list(dimensions),
		"mappings": {},
		"snapshots": [
			{
				"name": f"SNAP-{index}",
				"snapshot_key": f"key-{index}",
				"payload_hash": f"hash-{index}",
				"current": True,
				"payload": payload,
			}
			for index, payload in enumerate(payloads)
		],
	}


def _options(document):
	return {row["name"]: row["options"] for row in document["attributes"]}


class TestWooCommerceUnits(unittest.TestCase):
	def test_option_text_appends_the_unit_to_a_measurement(self):
		self.assertEqual(_option_text(18.0, "V"), "18 V")
		self.assertEqual(_option_text(4.5, "Litre"), "4.5 Litre")
		self.assertEqual(_option_text(0.25, "Millimeter"), "0.25 Millimeter")
		self.assertEqual(_option_text(66.0, " Newton Meter "), "66 Newton Meter")

	def test_option_text_without_a_unit_is_unchanged(self):
		self.assertEqual(_option_text(18.0), "18")
		self.assertEqual(_option_text(18.0, None), "18")
		self.assertEqual(_option_text(18.0, ""), "18")
		self.assertEqual(_option_text(7), "7")
		self.assertEqual(_option_text("Brushless"), "Brushless")
		self.assertEqual(_option_text(True), "true")
		self.assertIsNone(_option_text(None, "V"))
		self.assertIsNone(_option_text({"doctype": "Item", "name": "X"}, "V"))

	def test_option_text_drops_trailing_zeros(self):
		self.assertEqual(_option_text(4.5), "4.5")
		self.assertEqual(_option_text(1.25, "Kg"), "1.25 Kg")

	def test_simple_plan_shows_units_on_specifications(self):
		payload = _payload(
			"PIM-LIST-1",
			"DRILL-18V",
			"1 unit",
			[
				_attribute("voltage", "Voltage", "Measurement", 18.0, "V"),
				_attribute("max_torque", "Maximum torque", "Measurement", 66.0, "Newton Meter"),
				_attribute("motor_type", "Motor type", "Select", "brushless"),
				_attribute("speeds", "Speeds", "Integer", 2),
			],
		)
		plan = build_woocommerce_plan(_spec("Simple", [payload]))
		self.assertTrue(plan["transformable"])
		options = _options(plan["simple_product"]["document"])
		self.assertEqual(options["Voltage"], ["18 V"])
		self.assertEqual(options["Maximum torque"], ["66 Newton Meter"])
		self.assertEqual(options["Motor type"], ["brushless"])
		self.assertEqual(options["Speeds"], ["2"])

	def test_variable_plan_shows_units_on_the_varying_dimension(self):
		dimension = {"attribute_code": "power", "attribute_name": "Power"}
		payloads = [
			_payload(
				"PIM-LIST-1",
				"DRILL-850",
				"850 W",
				[_attribute("power", "Power", "Measurement", 850.0, "Watt")],
			),
			_payload(
				"PIM-LIST-2",
				"DRILL-1200",
				"1200 W",
				[_attribute("power", "Power", "Measurement", 1200.0, "Watt")],
			),
		]
		plan = build_woocommerce_plan(_spec("Variable", payloads, [dimension]))
		self.assertTrue(plan["transformable"])
		self.assertEqual(plan["blocking_dependencies"], [])
		self.assertEqual(plan["warnings"], [])
		parent = _options(plan["variable_parent"]["document"])
		self.assertEqual(parent["Power"], ["1200 Watt", "850 Watt"])
		chosen = [row["document"]["attributes"][0]["option"] for row in plan["variations"]]
		self.assertEqual(chosen, ["850 Watt", "1200 Watt"])

	def test_same_number_in_different_units_is_two_options(self):
		dimension = {"attribute_code": "length", "attribute_name": "Length"}
		payloads = [
			_payload(
				"PIM-LIST-1", "HOSE-M", "25 m", [_attribute("length", "Length", "Measurement", 25.0, "Meter")]
			),
			_payload(
				"PIM-LIST-2", "HOSE-Y", "25 yd", [_attribute("length", "Length", "Measurement", 25.0, "Yard")]
			),
		]
		plan = build_woocommerce_plan(_spec("Variable", payloads, [dimension]))
		self.assertEqual(plan["blocking_dependencies"], [])
		self.assertEqual(_options(plan["variable_parent"]["document"])["Length"], ["25 Meter", "25 Yard"])


def _variant_payload(listing, item_code, label, volume, colour, shared=None, extra=None):
	"""A contract 1.1 payload: the item's own values sit under `variant`."""
	values = []
	if volume is not None:
		entry = _attribute("volume", "Volume", "Measurement", volume, "Litre")
		entry["unit_symbol"] = "L"
		values.append(entry)
	if colour is not None:
		entry = _attribute("colour", "Colour", "Select", colour.lower())
		entry["option_code"] = colour.lower()
		entry["option_label"] = colour
		values.append(entry)
	if shared is not None:
		values.append(_attribute("base", "Base", "Text", shared))
	payload = _payload(listing, item_code, label, list(extra or []))
	payload["variant"] = {"label": label, "values": values}
	return payload


PAINT_DIMENSIONS = [
	{"attribute_code": "base", "attribute_name": "Base"},
	{"attribute_code": "colour", "attribute_name": "Colour"},
	{"attribute_code": "volume", "attribute_name": "Volume"},
]


class TestWooCommerceVariants(unittest.TestCase):
	def _paint(self, rows, extra=None):
		payloads = [
			_variant_payload(
				f"PIM-LIST-{index}", f"PAINT-{index}", "1 bucket", volume, colour, "Water", extra
			)
			for index, (volume, colour) in enumerate(rows, start=1)
		]
		return build_woocommerce_plan(_spec("Variable", payloads, PAINT_DIMENSIONS))

	def test_every_differing_dimension_is_a_selector(self):
		"""Four of six volume and colour combinations, every offer called "1 bucket"."""
		plan = self._paint([(4.0, "Cream"), (4.0, "Grey"), (10.0, "Cream"), (20.0, "Grey")])
		self.assertTrue(plan["transformable"])
		self.assertEqual(plan["blocking_dependencies"], [])
		parent = plan["variable_parent"]["document"]
		selectors = {row["name"]: row["options"] for row in parent["attributes"] if row["variation"]}
		self.assertEqual(selectors, {"Colour": ["Cream", "Grey"], "Volume": ["10 L", "20 L", "4 L"]})
		chosen = [
			{row["name"]: row["option"] for row in variation["document"]["attributes"]}
			for variation in plan["variations"]
		]
		self.assertEqual(
			chosen,
			[
				{"Colour": "Cream", "Volume": "4 L"},
				{"Colour": "Grey", "Volume": "4 L"},
				{"Colour": "Cream", "Volume": "10 L"},
				{"Colour": "Grey", "Volume": "20 L"},
			],
		)
		self.assertEqual(
			[variation["document"]["sku"] for variation in plan["variations"]],
			[
				"PAINT-1",
				"PAINT-2",
				"PAINT-3",
				"PAINT-4",
			],
		)

	def test_the_preselected_choice_is_a_combination_that_exists(self):
		plan = self._paint([(4.0, "Grey"), (10.0, "Cream"), (20.0, "Grey")])
		default = {
			row["name"]: row["option"] for row in plan["variable_parent"]["document"]["default_attributes"]
		}
		offered = [
			{row["name"]: row["option"] for row in variation["document"]["attributes"]}
			for variation in plan["variations"]
		]
		self.assertIn(default, offered)
		# "Cream" and "10 L" are each first in their own list, and that pair does exist here.
		self.assertEqual(default, {"Colour": "Cream", "Volume": "10 L"})
		gap = self._paint([(4.0, "Grey"), (10.0, "Cream")])
		default = {
			row["name"]: row["option"] for row in gap["variable_parent"]["document"]["default_attributes"]
		}
		self.assertIn(default, [{"Colour": "Grey", "Volume": "4 L"}, {"Colour": "Cream", "Volume": "10 L"}])

	def test_a_value_every_item_shares_is_a_specification_not_a_selector(self):
		plan = self._paint([(4.0, "Cream"), (10.0, "Cream")])
		parent = plan["variable_parent"]["document"]
		selectors = [row["name"] for row in parent["attributes"] if row["variation"]]
		specifications = {row["name"]: row["options"] for row in parent["attributes"] if not row["variation"]}
		self.assertEqual(selectors, ["Volume"])
		self.assertEqual(specifications["Colour"], ["Cream"])
		self.assertEqual(specifications["Base"], ["Water"])
		self.assertEqual(plan["blocking_dependencies"], [])
		self.assertIn("colour is marked as a variant dimension but does not vary.", plan["warnings"])

	def test_an_item_without_a_value_for_a_differing_dimension_blocks_and_is_named(self):
		plan = self._paint([(4.0, "Cream"), (10.0, "Grey"), (20.0, None)])
		messages = [row["message"] for row in plan["blocking_dependencies"]]
		self.assertEqual(messages, ["Listing PIM-LIST-3 has no value for Colour. Enter it on the SKU."])
		self.assertEqual(plan["blocking_dependencies"][0]["code"], "colour")
		self.assertFalse(plan["transportable"])

	def test_the_same_combination_twice_blocks(self):
		plan = self._paint([(4.0, "Cream"), (4.0, "Cream"), (10.0, "Grey")])
		blocking = plan["blocking_dependencies"]
		self.assertEqual(
			[row["message"] for row in blocking], ["Variation attribute combination is not unique."]
		)
		self.assertEqual(blocking[0]["code"], "Cream / 4 L")

	def test_the_item_value_wins_over_one_left_on_the_product(self):
		"""A product that still carries Volume from before step 4 does not hide the items' own."""
		legacy = [_attribute("volume", "Volume", "Text", "mixed")]
		plan = self._paint([(4.0, "Cream"), (10.0, "Grey")], extra=legacy)
		parent = plan["variable_parent"]["document"]
		selectors = {row["name"]: row["options"] for row in parent["attributes"] if row["variation"]}
		self.assertEqual(selectors["Volume"], ["10 L", "4 L"])
		self.assertTrue(all(row["name"] != "Volume" for row in parent["attributes"] if not row["variation"]))

	def test_the_store_sku_is_the_pim_code_the_snapshot_carries(self):
		payloads = [
			_variant_payload("PIM-LIST-1", "PAINT-1", "1 bucket", 4.0, "Cream"),
			_variant_payload("PIM-LIST-2", "PAINT-2", "1 bucket", 4.0, "Grey"),
		]
		payloads[0]["identity"] = {"sku_code": "CT-000041", "store_sku": "CT-000041"}
		payloads[1]["identity"] = {"sku_code": "CT-000042", "store_sku": "CT-000042"}
		plan = build_woocommerce_plan(_spec("Variable", payloads, PAINT_DIMENSIONS))
		self.assertEqual(plan["blocking_dependencies"], [])
		self.assertEqual(
			[variation["document"]["sku"] for variation in plan["variations"]], ["CT-000041", "CT-000042"]
		)
		simple = build_woocommerce_plan(_spec("Simple", payloads[:1]))
		self.assertEqual(simple["simple_product"]["document"]["sku"], "CT-000041")

	def test_a_snapshot_made_before_pim_codes_keeps_the_item_code(self):
		payloads = [
			_variant_payload("PIM-LIST-1", "PAINT-1", "1 bucket", 4.0, "Cream"),
			_variant_payload("PIM-LIST-2", "PAINT-2", "1 bucket", 4.0, "Grey"),
		]
		payloads[1]["identity"] = {"sku_code": None, "store_sku": None}
		plan = build_woocommerce_plan(_spec("Variable", payloads, PAINT_DIMENSIONS))
		self.assertEqual(
			[variation["document"]["sku"] for variation in plan["variations"]], ["PAINT-1", "PAINT-2"]
		)

	def test_two_listings_of_one_item_would_share_a_store_sku_and_block(self):
		"""A piece and a box of the same item, until pack offers get their own suffix."""
		payloads = [
			_variant_payload("PIM-LIST-1", "PAINT-1", "1 bucket", 4.0, "Cream"),
			_variant_payload("PIM-LIST-2", "PAINT-1", "Box of 4", 4.0, "Grey"),
		]
		for payload in payloads:
			payload["identity"] = {"sku_code": "CT-000041", "store_sku": "CT-000041"}
		plan = build_woocommerce_plan(_spec("Variable", payloads, PAINT_DIMENSIONS))
		self.assertEqual(
			[(row["dependency_type"], row["code"], row["message"]) for row in plan["blocking_dependencies"]],
			[("sku", "CT-000041", "Two variations would use the same store SKU.")],
		)

	def test_a_snapshot_made_before_variants_still_plans_as_it_did(self):
		"""Contract 1.0: no `variant` key, values on the product, offers told apart by label."""
		dimension = {"attribute_code": "volume", "attribute_name": "Volume"}
		payloads = [
			_payload("PIM-LIST-1", "CAN-45", "4.5 L", [_attribute("volume", "Volume", "Text", "mixed")]),
			_payload("PIM-LIST-2", "CAN-20", "20 L", [_attribute("volume", "Volume", "Text", "mixed")]),
		]
		plan = build_woocommerce_plan(_spec("Variable", payloads, [dimension]))
		parent = plan["variable_parent"]["document"]
		selectors = {row["name"]: row["options"] for row in parent["attributes"] if row["variation"]}
		self.assertEqual(selectors, {"Volume": ["20 L", "4.5 L"]})
		self.assertEqual(plan["blocking_dependencies"], [])
		self.assertEqual(
			plan["warnings"],
			["volume does not vary on the product model. Variation options use each offer display label."],
		)

	def test_a_simple_product_shows_its_one_items_values_and_labels(self):
		payload = _variant_payload("PIM-LIST-1", "DRILL-1200", "1 unit", 4.0, "Cream", None)
		payload["attributes"] = [_attribute("motor", "Motor type", "Select", "brushless")]
		payload["attributes"][0]["option_label"] = "Brushless"
		plan = build_woocommerce_plan(_spec("Simple", [payload]))
		options = _options(plan["simple_product"]["document"])
		self.assertEqual(options, {"Motor type": ["Brushless"], "Volume": ["4 L"], "Colour": ["Cream"]})
