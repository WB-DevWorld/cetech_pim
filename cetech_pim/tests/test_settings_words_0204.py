# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""P36 (readiness note of 5 Dec 2026): PIM Settings said "Locale" where the text form says "Language".

The two boxes are Main Language and Required Languages now, and the messages a Manager meets when
saving the settings say language and what to do. The fields and the record types keep their names.
"""

import frappe

from cetech_pim.services.locales import validate_settings
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import ensure_language


class TestSettingsSayLanguage(PIMTestCase):
	def test_the_settings_boxes_say_language_not_locale(self):
		meta = frappe.get_meta("PIM Settings")
		self.assertEqual(meta.get_field("primary_locale").label, "Main Language")
		self.assertEqual(meta.get_field("required_locales").label, "Required Languages")
		row = frappe.get_meta("PIM Required Locale").get_field("locale")
		self.assertEqual(row.label, "Language")
		for doctype in ("PIM Settings", "PIM Required Locale"):
			meta = frappe.get_meta(doctype)
			self.assertNotIn("locale", (meta.description or "").lower(), doctype)
			self.assertNotIn("WooCommerce", meta.description or "", doctype)
			for field in meta.fields:
				for text in (field.label or "", field.description or ""):
					self.assertNotIn("locale", text.lower(), f"{doctype}.{field.fieldname}")
					self.assertNotIn("Content completeness", text, f"{doctype}.{field.fieldname}")
					# One word for one thing: places to sell are sales surfaces (rule 12).
					self.assertNotIn("channel", text.lower(), f"{doctype}.{field.fieldname}")

	def test_the_messages_say_language_and_what_to_do(self):
		ensure_language("fr", "French")
		cases = [
			({"primary_locale": None, "required_locales": [{"locale": "en-GH"}]}, "Choose the main language"),
			(
				{"primary_locale": "en-GH", "required_locales": [{"locale": "en-GH"}, {"locale": None}]},
				"Choose a language on each row of Required Languages, or remove the empty row.",
			),
			(
				{"primary_locale": "en-GH", "required_locales": [{"locale": "en-GH"}, {"locale": "en-GH"}]},
				"en-GH is in Required Languages twice. Remove one of the two rows.",
			),
			(
				{"primary_locale": "en-GH", "required_locales": []},
				"Add at least one language to Required Languages.",
			),
			(
				{"primary_locale": "fr", "required_locales": [{"locale": "en-GH"}]},
				"The main language, fr, must also be in Required Languages. Add it there, or choose another main language.",
			),
			(
				{"primary_locale": "xx-NONE", "required_locales": [{"locale": "en-GH"}]},
				"xx-NONE is not a language this site knows. Choose one from the list.",
			),
		]
		for values, words in cases:
			settings = frappe.get_doc("PIM Settings")
			settings.primary_locale = values["primary_locale"]
			settings.set("required_locales", [])
			for row in values["required_locales"]:
				settings.append("required_locales", row)
			with self.assertRaises(frappe.ValidationError) as refused:
				validate_settings(settings)
			message = str(refused.exception)
			self.assertIn(words, message)
			self.assertNotIn("Locale", message)
			self.assertNotIn("Frappe", message)

	def test_a_language_switched_off_says_who_switches_it_on(self):
		ensure_language("pl-off", "Polish test", enabled=0)
		settings = frappe.get_doc("PIM Settings")
		settings.append("required_locales", {"locale": "pl-off"})
		with self.assertRaises(frappe.ValidationError) as refused:
			validate_settings(settings)
		self.assertIn(
			"The language pl-off is switched off on this site, so it cannot be chosen. Choose another, "
			"or ask a System Manager to switch it on.",
			str(refused.exception),
		)
