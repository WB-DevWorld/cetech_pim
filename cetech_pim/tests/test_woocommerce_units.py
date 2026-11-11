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
