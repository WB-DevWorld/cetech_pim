# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Older wording noted for the next change of those forms (readiness note of 5 Dec 2026, item 10).

- The product text's box was labelled Slug, web jargon; its line and its messages already said
  web path. It is Web Path now, and the message for a web path that is taken says so too."""

import frappe

from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import make_family, make_localized_content, make_model


class TestTheTextSaysWebPath(PIMTestCase):
	def test_the_box_is_web_path_and_names_no_store(self):
		meta = frappe.get_meta("PIM Localized Content")
		slug = meta.get_field("slug")
		self.assertEqual(slug.label, "Web Path")
		self.assertIn("The web path for this product in this language", slug.description)
		self.assertNotIn("WooCommerce", slug.description)
		product = meta.get_field("product_model").description
		self.assertEqual(
			product,
			"The product this text belongs to. The product keeps its own name; this title is what customers read.",
		)

	def test_a_web_path_that_is_taken_is_called_a_web_path(self):
		family = make_family("ow_family", "Older Wording", [])
		first = make_model("ow_first", "Older Wording Pump", family.name)
		second = make_model("ow_second", "Older Wording Hose", family.name)
		make_localized_content(first.name, title="Pump", slug="garden-pump")
		with self.assertRaises(frappe.ValidationError) as refused:
			make_localized_content(second.name, title="Hose", slug="garden-pump")
		message = str(refused.exception)
		self.assertIn(
			"The web path garden-pump is already used in the language en-GH. Give this text another web path.",
			message,
		)
		self.assertNotRegex(message, r"(?i)slug")
