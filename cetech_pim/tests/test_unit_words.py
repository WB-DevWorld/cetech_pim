# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The customer's word for a unit in the catalogue's main language (D23): "Piece" for ERPNext's "Nos"."""

import frappe

from cetech_pim.publication.contract import build_publication_contract
from cetech_pim.services.locales import primary_locale
from cetech_pim.services.name_translations import translated_name, unit_word
from cetech_pim.tests.base import PIMTestCase, validation_errors
from cetech_pim.tests.factories import make_listing
from cetech_pim.tests.test_french import FrenchCatalogue
from cetech_pim.tests.test_name_translations import name_row


class TestUnitWords(FrenchCatalogue, PIMTestCase):
	def as_user(self, user, function, *args, **kwargs):
		frappe.set_user(user)
		try:
			return function(*args, **kwargs)
		finally:
			frappe.set_user("Administrator")

	def test_a_unit_has_no_word_of_its_own_until_one_is_written(self):
		built = self.french_catalogue("uwnone")
		self.assertIsNone(unit_word(built.volt))
		self.assertEqual(translated_name("UOM", built.volt, primary_locale()), ("Volt", False))

	def test_the_word_is_used_in_the_main_language_and_the_unit_is_not_renamed(self):
		built = self.french_catalogue("uwmain")
		row = name_row("UOM", built.volt, "  Volts  ", language=primary_locale())
		self.assertEqual(row.translated_name, "Volts")
		self.assertEqual(unit_word(built.volt), "Volts")
		self.assertEqual(translated_name("UOM", built.volt, primary_locale()), ("Volts", False))
		self.assertTrue(frappe.db.exists("UOM", built.volt))
		# A language with no name of its own falls back to the customer's word.
		self.assertEqual(translated_name("UOM", built.volt, "fr"), ("Volts", True))

	def test_only_a_unit_may_have_a_word_in_the_main_language(self):
		built = self.french_catalogue("uwonly")
		with self.assertRaises(validation_errors()):
			name_row("PIM Attribute", built.voltage.name, "Volts", language=primary_locale())
		with self.assertRaises(validation_errors()):
			name_row("PIM Sellable Offer", built.offer.name, "Piece", language=primary_locale())

	def test_an_editor_may_not_write_a_unit_word(self):
		built = self.french_catalogue("uwrole")
		editor, _reviewer, manager = self.people("uwrole")
		with self.assertRaises(frappe.PermissionError):
			self.as_user(editor.name, name_row, "UOM", built.volt, "Volts", primary_locale())
		self.as_user(manager.name, name_row, "UOM", built.volt, "Volts", primary_locale())

	def test_the_catalogue_carries_the_word_as_unit_name_and_keeps_the_unit(self):
		editor, reviewer, manager = self.people("uwsnap")
		built = self.french_catalogue("uwsnap")
		name_row("UOM", built.volt, "Volts", language=primary_locale())
		self.approve(built.model, editor, reviewer, manager)
		english = self.approve(
			make_listing(built.offer.name, built.surface.name, locale="en-GH", audiences=["retail"]),
			editor,
			reviewer,
			manager,
		)
		payload = build_publication_contract(english.name)
		voltage = {row["attribute_code"]: row for row in payload["attributes"]}[built.voltage.attribute_code]
		self.assertEqual((voltage["unit"], voltage["unit_name"]), ("Volt", "Volts"))
		self.assertEqual(payload["names"]["fell_back"], [])
