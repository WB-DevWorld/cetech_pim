# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe

from cetech_pim.tests.base import PIMTestCase, validation_errors
from cetech_pim.tests.factories import (
	default_uom,
	make_attribute,
	make_family,
	make_group,
	make_model,
	make_option,
)


class TestPIMCatalogue(PIMTestCase):
	def test_attribute_group_creation(self):
		group = make_group("electrical", "Electrical", description="Electrical specifications", sort_order=20)
		self.assertEqual(group.name, "electrical")
		self.assertEqual(group.group_name, "Electrical")
		self.assertTrue(group.enabled)
		self.assertTrue(frappe.db.exists("PIM Attribute Group", "electrical"))

	def test_duplicate_group_code_rejected(self):
		make_group("hydraulic", "Hydraulic")
		with self.assertRaises(validation_errors()):
			make_group("hydraulic", "Hydraulic copy")
		with self.assertRaises(frappe.ValidationError):
			make_group("Hydraulic", "Bad Code")

	def test_attribute_creation(self):
		group = make_group("performance", "Performance")
		attribute = make_attribute(
			"horsepower", "Horsepower", group.name, "Decimal", filterable=1, comparable=1
		)
		self.assertEqual(attribute.name, "horsepower")
		self.assertEqual(attribute.data_type, "Decimal")
		self.assertEqual(attribute.attribute_group, group.name)

	def test_invalid_attribute_type_configuration_rejected(self):
		group = make_group("identity", "Identity")
		with self.assertRaises(frappe.ValidationError):
			make_attribute("brand_ref", "Brand Ref", group.name, "Link")
		with self.assertRaises(frappe.ValidationError):
			make_attribute("summary", "Summary", group.name, "Text", link_doctype="Brand")
		with self.assertRaises(validation_errors()):
			make_attribute("bad_type", "Bad Type", group.name, "JSON")
		disabled = make_group("packaging", "Packaging", enabled=0)
		with self.assertRaises(frappe.ValidationError):
			make_attribute("pack_size", "Pack Size", disabled.name, "Text")

	def test_attribute_option_validation(self):
		group = make_group("materials", "Materials")
		material = make_attribute("material", "Material", group.name, "Select")
		text_attribute = make_attribute("finish_note", "Finish Note", group.name, "Text")
		steel = make_option(material.name, "steel", "Steel")
		self.assertEqual(steel.attribute, material.name)
		with self.assertRaises(frappe.ValidationError):
			make_option(material.name, "steel", "Steel again")
		with self.assertRaises(frappe.ValidationError):
			make_option(text_attribute.name, "gloss", "Gloss")
		colour = make_attribute("colour", "Colour", group.name, "Multi Select")
		shared = make_option(colour.name, "steel", "Steel grey")
		self.assertNotEqual(shared.name, steel.name)

	def test_product_family_creation(self):
		group = make_group("technical", "Technical")
		voltage = make_attribute("voltage", "Voltage", group.name, "Decimal")
		family = make_family(
			"cordless_drills",
			"Cordless Drills",
			[{"attribute": voltage.name, "required": 1, "filterable": 1, "sort_order": 1}],
		)
		self.assertEqual(family.name, "cordless_drills")
		self.assertEqual(len(family.family_attributes), 1)
		self.assertEqual(family.family_attributes[0].attribute, "voltage")

	def test_duplicate_family_attribute_rejected(self):
		group = make_group("dimensions", "Dimensions")
		diameter = make_attribute("diameter", "Diameter", group.name, "Measurement")
		with self.assertRaises(frappe.ValidationError):
			make_family(
				"pipes",
				"Pipes",
				[
					{"attribute": diameter.name, "required": 1},
					{"attribute": diameter.name, "required": 0},
				],
			)
		diameter.enabled = 0
		diameter.save()
		with self.assertRaises(frappe.ValidationError):
			make_family("fasteners", "Fasteners", [{"attribute": diameter.name}])

	def test_product_model_creation(self):
		group = make_group("technical_model", "Technical")
		voltage = make_attribute("voltage_model", "Voltage", group.name, "Decimal")
		family = make_family(
			"water_pumps",
			"Water Pumps",
			[{"attribute": voltage.name, "required": 0, "sort_order": 1}],
		)
		if not frappe.db.exists("Brand", "Bosch"):
			frappe.get_doc({"doctype": "Brand", "brand": "Bosch"}).insert()
		model = make_model(
			"gsb_18v_50",
			"Bosch GSB 18V-50 Cordless Drill",
			family.name,
			[{"attribute": voltage.name, "value_decimal": 18}],
			brand="Bosch",
			manufacturer_model="GSB 18V-50",
		)
		self.assertEqual(model.brand, "Bosch")
		self.assertEqual(model.attribute_values[0].value_decimal, 18)
		self.assertIn("18", model.attribute_values[0].display_value)
		family.enabled = 0
		family.save()
		with self.assertRaises(frappe.ValidationError):
			make_model("other_pump", "Other Pump", family.name, [])

	def test_attribute_not_permitted_by_family_rejected(self):
		group = make_group("schema", "Schema")
		voltage = make_attribute("voltage_schema", "Voltage", group.name, "Decimal")
		colour = make_attribute("colour_schema", "Colour", group.name, "Text")
		family = make_family("safety_boots", "Safety Boots", [{"attribute": voltage.name}])
		with self.assertRaises(frappe.ValidationError):
			make_model(
				"boot_1",
				"Safety Boot",
				family.name,
				[{"attribute": colour.name, "value_text": "Black"}],
			)

	def test_required_attribute(self):
		"""A missing family-required attribute is incomplete and must still save."""
		group = make_group("required_group", "Required")
		capacity = make_attribute("capacity", "Capacity", group.name, "Integer")
		family = make_family("paint", "Paint", [{"attribute": capacity.name, "required": 1}])
		incomplete = make_model("paint_1", "White Paint", family.name, [])
		self.assertEqual(incomplete.product_name, "White Paint")
		self.assertEqual(incomplete.attribute_values, [])
		model = make_model(
			"paint_2",
			"White Paint 5L",
			family.name,
			[{"attribute": capacity.name, "value_integer": 5}],
		)
		self.assertEqual(model.attribute_values[0].value_integer, 5)

	def test_typed_value_validation(self):
		group = make_group("typed", "Typed")
		decimal_attr = make_attribute("wattage", "Wattage", group.name, "Decimal")
		boolean_attr = make_attribute("cordless", "Cordless", group.name, "Boolean")
		integer_attr = make_attribute("pack_count", "Pack Count", group.name, "Integer")
		text_attr = make_attribute("summary", "Summary", group.name, "Text")
		long_attr = make_attribute("notes", "Notes", group.name, "Long Text")
		date_attr = make_attribute("made_on", "Made On", group.name, "Date")
		url_attr = make_attribute("page", "Page", group.name, "URL")
		measure_attr = make_attribute("weight", "Weight", group.name, "Measurement")
		link_attr = make_attribute("brand_link", "Brand Link", group.name, "Link", link_doctype="Brand")
		family = make_family(
			"typed_family",
			"Typed Family",
			[
				{"attribute": row.name}
				for row in (
					decimal_attr,
					boolean_attr,
					integer_attr,
					text_attr,
					long_attr,
					date_attr,
					url_attr,
					measure_attr,
					link_attr,
				)
			],
		)
		with self.assertRaises(frappe.ValidationError):
			make_model(
				"bad_decimal",
				"Bad Decimal",
				family.name,
				[{"attribute": decimal_attr.name, "value_text": "18.5"}],
			)
		with self.assertRaises(frappe.ValidationError):
			make_model(
				"bad_bool", "Bad Bool", family.name, [{"attribute": boolean_attr.name, "value_decimal": 1}]
			)
		with self.assertRaises(frappe.ValidationError):
			make_model(
				"bad_int", "Bad Int", family.name, [{"attribute": integer_attr.name, "value_text": "4"}]
			)
		with self.assertRaises(frappe.ValidationError):
			make_model(
				"bad_url", "Bad URL", family.name, [{"attribute": url_attr.name, "value_url": "not a url"}]
			)
		with self.assertRaises(frappe.ValidationError):
			make_model(
				"bad_measure",
				"Bad Measure",
				family.name,
				[{"attribute": measure_attr.name, "measurement_value": 2.5}],
			)
		with self.assertRaises(frappe.ValidationError):
			make_model(
				"bad_link",
				"Bad Link",
				family.name,
				[{"attribute": link_attr.name, "value_link_name": "Missing Brand XYZ"}],
			)
		if not frappe.db.exists("Brand", "Bosch"):
			frappe.get_doc({"doctype": "Brand", "brand": "Bosch"}).insert()
		model = make_model(
			"good_typed",
			"Good Typed",
			family.name,
			[
				{"attribute": decimal_attr.name, "value_decimal": 18.5},
				{"attribute": boolean_attr.name, "value_boolean": 0},
				{"attribute": integer_attr.name, "value_integer": 0},
				{"attribute": text_attr.name, "value_text": "Compact"},
				{"attribute": long_attr.name, "value_long_text": "A longer specification."},
				{"attribute": date_attr.name, "value_date": "2026-10-16"},
				{"attribute": url_attr.name, "value_url": "https://example.com/drill"},
				{
					"attribute": measure_attr.name,
					"measurement_value": 1.25,
					"measurement_uom": default_uom("Kg") or default_uom(),
				},
				{"attribute": link_attr.name, "value_link_name": "Bosch"},
			],
		)
		stored = {row.attribute: row for row in model.attribute_values}
		self.assertEqual(stored[decimal_attr.name].value_decimal, 18.5)
		self.assertFalse(stored[decimal_attr.name].value_text)
		self.assertEqual(stored[boolean_attr.name].value_boolean, 0)
		self.assertEqual(stored[boolean_attr.name].display_value, "No")
		self.assertEqual(stored[integer_attr.name].value_integer, 0)
		self.assertEqual(stored[link_attr.name].value_link_doctype, "Brand")
		self.assertEqual(stored[link_attr.name].value_link_name, "Bosch")
		self.assertIn(default_uom("Kg") or default_uom(), stored[measure_attr.name].display_value)

	def test_select_option_validation(self):
		group = make_group("selects", "Selects")
		colour = make_attribute("colour_select", "Colour", group.name, "Select")
		other = make_attribute("size_select", "Size", group.name, "Select")
		red = make_option(colour.name, "red", "Red")
		green = make_option(colour.name, "green", "Green", enabled=0)
		small = make_option(other.name, "small", "Small")
		family = make_family("roofing_sheets", "Roofing Sheets", [{"attribute": colour.name, "required": 1}])
		with self.assertRaises(frappe.ValidationError):
			make_model(
				"sheet_bad_option",
				"Sheet",
				family.name,
				[{"attribute": colour.name, "value_option": small.name}],
			)
		with self.assertRaises(frappe.ValidationError):
			make_model(
				"sheet_disabled",
				"Sheet",
				family.name,
				[{"attribute": colour.name, "value_option": green.name}],
			)
		model = make_model(
			"sheet_ok", "Red Sheet", family.name, [{"attribute": colour.name, "value_option": red.name}]
		)
		red.enabled = 0
		red.save()
		model.reload()
		model.save()
		model.attribute_values[0].value_option = green.name
		with self.assertRaises(frappe.ValidationError):
			model.save()

		multi = make_attribute("finish", "Finish", group.name, "Multi Select")
		matte = make_option(multi.name, "matte", "Matte")
		gloss = make_option(multi.name, "gloss", "Gloss")
		multi_family = make_family("cable", "Electrical Cable", [{"attribute": multi.name, "required": 1}])
		multi_model = make_model(
			"cable_1",
			"Twin Cable",
			multi_family.name,
			[
				{"attribute": multi.name, "value_option": matte.name},
				{"attribute": multi.name, "value_option": gloss.name},
			],
		)
		self.assertEqual(len(multi_model.attribute_values), 2)
		self.assertEqual(
			{row.value_option for row in multi_model.attribute_values},
			{matte.name, gloss.name},
		)
		with self.assertRaises(frappe.ValidationError):
			make_model(
				"cable_dup",
				"Duplicate Cable",
				multi_family.name,
				[
					{"attribute": multi.name, "value_option": matte.name},
					{"attribute": multi.name, "value_option": matte.name},
				],
			)
