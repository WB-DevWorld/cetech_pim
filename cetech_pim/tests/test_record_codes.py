# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""A product's record code is given by the PIM. Staff do not type it.

A product is known by its name. Its record code, PIM-PM-00001 and up, is written by the
PIM when the product is first saved without one. A code that is sent, as older sheets
and scripts do, is kept. The offer's record code works the same way and is tested with
the Store SKU in `test_offer_store_sku`.
"""

import json
import os

import frappe

from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import make_attribute, make_family, make_group, make_model


class TestProductRecordCode(PIMTestCase):
	def setUp(self):
		super().setUp()
		group = make_group("rc_group", "Record codes")
		note = make_attribute("rc_note", "Note", group.name, "Text")
		self.family = make_family("rc_family", "Record code family", [{"attribute": note.name}])

	def _new(self, name, code=None):
		return frappe.get_doc(
			{
				"doctype": "PIM Product Model",
				"product_model_code": code,
				"product_name": name,
				"product_family": self.family.name,
				"lifecycle_status": "Draft",
				"enabled": 1,
			}
		).insert()

	def test_a_product_saved_without_a_code_is_given_one(self):
		first = self._new("Bronze Wood Screw 4 x 70")
		second = self._new("Bronze Wood Screw 5 x 80")
		for product in (first, second):
			self.assertRegex(product.name, r"^PIM-PM-\d{5}$")
			self.assertEqual(product.product_model_code, product.name)
		self.assertEqual(int(second.name[-5:]), int(first.name[-5:]) + 1)
		# Nothing of the name is in the code, so renaming the product leaves nothing stale.
		first.product_name = "Bronze Screw"
		first.save()
		self.assertEqual(first.name, first.product_model_code)

	def test_the_code_of_a_deleted_product_is_not_given_again(self):
		first = self._new("Short lived")
		frappe.delete_doc("PIM Product Model", first.name, force=True)
		second = self._new("The next one")
		self.assertGreater(int(second.name[-5:]), int(first.name[-5:]))

	def test_a_code_that_is_sent_is_kept_and_a_number_already_taken_is_stepped_over(self):
		named = make_model("rc_named_product", "Named product", self.family.name, [])
		self.assertEqual(named.name, "rc_named_product")
		current = frappe.db.sql("select `current` from `tabSeries` where `name` = 'PIM-PM-'")
		upcoming = (int(current[0][0]) if current else 0) + 1
		taken = self._new("Took the next number by hand", code=f"PIM-PM-{upcoming:05d}")
		given = self._new("Given by the PIM")
		self.assertNotEqual(given.name, taken.name)
		self.assertRegex(given.name, r"^PIM-PM-\d{5}$")

	def test_a_typed_code_in_another_form_is_refused_with_what_to_do(self):
		with self.assertRaises(frappe.ValidationError) as caught:
			self._new("Wrongly coded", code="Has Spaces")
		self.assertIn("Leave it empty and the PIM gives one", str(caught.exception))

	def test_the_code_is_not_asked_for_on_the_form(self):
		path = os.path.join(
			os.path.dirname(os.path.dirname(__file__)),
			"pim",
			"doctype",
			"pim_product_model",
			"pim_product_model.json",
		)
		with open(path, encoding="utf-8") as handle:
			meta = json.load(handle)
		field = next(row for row in meta["fields"] if row["fieldname"] == "product_model_code")
		self.assertEqual(int(field.get("reqd") or 0), 0)
		self.assertEqual(int(field.get("hidden") or 0), 1)
		self.assertEqual(meta["autoname"], "field:product_model_code")
		self.assertEqual(meta["title_field"], "product_name")
