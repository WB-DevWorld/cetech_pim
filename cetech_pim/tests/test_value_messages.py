# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""What a product says when a value under Attribute Values is wrong.

These messages named the attribute by its record code and used the words of the data model
("Attribute vm_volume requires a Measurement value."). They now name it as staff see it on the
form and say what to do (rule 12). What is refused has not changed, only the words.
"""

import frappe

from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	ensure_measured_uom,
	make_attribute,
	make_family,
	make_group,
	make_model,
	make_option,
)


class TestValueMessages(PIMTestCase):
	def setUp(self):
		super().setUp()
		self.litre = ensure_measured_uom("VM Litre", "Volume")
		group = make_group("vm_group", "Value messages")
		self.volume = make_attribute("vm_volume", "Tank Volume", group.name, "Measurement")
		self.page = make_attribute("vm_page", "Maker Page", group.name, "URL")
		self.note = make_attribute("vm_note", "Care Note", group.name, "Text")
		self.colour = make_attribute("vm_colour", "Body Colour", group.name, "Select")
		self.uses = make_attribute("vm_uses", "Used For", group.name, "Multi Select")
		self.stray = make_attribute("vm_stray", "Blade Length", group.name, "Text")
		self.red = make_option(self.colour.name, "vm_red", "Signal Red")
		self.old = make_option(self.colour.name, "vm_old", "Old Green", enabled=0)
		self.garden = make_option(self.uses.name, "vm_garden", "Garden")
		self.family = make_family(
			"vm_family",
			"Sprayers",
			[
				{"attribute": name}
				for name in (
					self.volume.name,
					self.page.name,
					self.note.name,
					self.colour.name,
					self.uses.name,
				)
			],
		)

	def _refused(self, values):
		with self.assertRaises(frappe.ValidationError) as caught:
			make_model("vm_sprayer", "Value Message Sprayer", self.family.name, values)
		message = str(caught.exception)
		# No record code of an attribute or a choice is shown where it has a name.
		for code in ("vm_volume", "vm_page", "vm_note", "vm_colour", "vm_uses", "vm_red", "vm_garden"):
			self.assertNotIn(code, message)
		return message

	def test_each_message_names_the_attribute_as_staff_see_it_and_says_what_to_do(self):
		cases = (
			(
				[{"attribute": self.volume.name, "measurement_value": 5}],
				"Tank Volume needs both a number and a unit. Enter them, or remove its line.",
			),
			(
				[{"attribute": self.note.name, "value_text": "  "}],
				"Care Note has no value. Enter one, or remove its line.",
			),
			(
				[{"attribute": self.page.name, "value_url": "sprayers page"}],
				"Maker Page: sprayers page is not a web address. Write it in full, starting with https://.",
			),
			(
				[{"attribute": self.colour.name, "value_option": self.garden.name}],
				"Garden is not one of the choices for Body Colour. Pick one from its list.",
			),
			(
				[{"attribute": self.colour.name, "value_option": self.old.name}],
				"Old Green is switched off as a choice for Body Colour, so it cannot be newly chosen.",
			),
			(
				[
					{"attribute": self.note.name, "value_text": "Rinse after use."},
					{"attribute": self.note.name, "value_text": "Store dry."},
				],
				"Care Note is entered twice. A product has one value for it: remove one of the two lines.",
			),
			(
				[
					{"attribute": self.uses.name, "value_option": self.garden.name},
					{"attribute": self.uses.name, "value_option": self.garden.name},
				],
				"Garden is chosen twice for Used For. Remove one of the two lines.",
			),
			(
				[{"attribute": self.stray.name, "value_text": "30 cm"}],
				"Blade Length is not one of the attributes of the family Sprayers. Remove its line, or ask a PIM Manager to add it to the family.",
			),
		)
		for values, words in cases:
			with self.subTest(words=words):
				self.assertIn(words, self._refused(values))

	def test_a_right_value_is_saved_as_before(self):
		model = make_model(
			"vm_sprayer_ok",
			"Value Message Sprayer OK",
			self.family.name,
			[
				{"attribute": self.volume.name, "measurement_value": 5, "measurement_uom": self.litre},
				{"attribute": self.page.name, "value_url": "https://example.com/sprayers"},
				{"attribute": self.colour.name, "value_option": self.red.name},
				{"attribute": self.uses.name, "value_option": self.garden.name},
			],
		)
		shown = {row.attribute: row.display_value for row in model.attribute_values}
		self.assertEqual(shown[self.colour.name], "Signal Red")
		self.assertEqual(shown[self.page.name], "https://example.com/sprayers")
