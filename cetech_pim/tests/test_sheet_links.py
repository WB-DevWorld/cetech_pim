# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The sheet takes a link to another record, the last kind of value it left to the form.

A cell names the record by its own name, or by its title when exactly one record has it.
"""

from unittest.mock import patch

import frappe

from cetech_pim.services import product_import
from cetech_pim.services.product_import import import_template
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	ensure_uom,
	make_attribute,
	make_category,
	make_family,
	make_group,
	make_item,
	make_user,
)

HEADINGS = [
	"Product name",
	"Brand",
	"Manufacturer model",
	"Category",
	"Title",
	"Short description",
	"Sold Under",
	"Shelf",
	"ERPNext Item",
	"Offer name",
	"Quantity",
	"Pack unit",
]


class TestSheetLinks(PIMTestCase):
	def setUp(self):
		super().setUp()
		if not frappe.db.exists("Brand", "LNK Brand"):
			frappe.get_doc({"doctype": "Brand", "brand": "LNK Brand"}).insert(ignore_permissions=True)
		make_category("lnk_paints", "Link Paints")
		group = make_group("lnk_group", "Sheet links")
		sold_under = make_attribute("lnk_sold_under", "Sold Under", group.name, "Link", link_doctype="Brand")
		shelf = make_attribute("lnk_shelf", "Shelf", group.name, "Link", link_doctype="PIM Category")
		self.family = make_family(
			"lnk_family",
			"Sheet links",
			[{"attribute": sold_under.name, "sort_order": 10}, {"attribute": shelf.name, "sort_order": 20}],
		)
		make_item("LNK-ITEM", stock_uom=ensure_uom("Piece"))
		self.editor = make_user("lnk.editor@example.com", "PIM Editor")

	def _rows(self, **cells):
		values = {
			"Product name": "Linked Table",
			"Manufacturer model": "none",
			"ERPNext Item": "LNK-ITEM",
			"Offer name": "1 piece",
		}
		values.update(cells)
		return [HEADINGS, [values.get(heading, "") for heading in HEADINGS]]

	def _run(self, rows, save):
		frappe.set_user(self.editor.name)
		try:
			return product_import._run(self.family.name, rows, save=save)
		finally:
			frappe.set_user("Administrator")

	def test_the_sheet_has_a_column_for_a_link_and_says_what_to_write(self):
		frappe.set_user(self.editor.name)
		self.addCleanup(frappe.set_user, "Administrator")
		template = import_template(self.family.name)
		self.assertEqual(template["headings"], HEADINGS)
		self.assertEqual(template["left_out"], [])
		self.assertIn(
			"Sold Under is a Brand. Write its name exactly as its own list shows it.", template["notes"]
		)
		# The made-up lines leave it empty: a made-up name would be refused.
		example = dict(zip(HEADINGS, template["example_rows"][0], strict=True))
		self.assertEqual((example["Sold Under"], example["Shelf"]), ("", ""))

	def test_a_record_is_found_by_its_name_or_by_its_title_and_saved_as_the_form_saves_it(self):
		saved = self._run(self._rows(**{"Sold Under": "LNK Brand", "Shelf": "Link Paints"}), save=True)
		self.assertTrue(saved["ok"], saved)
		product = frappe.get_doc("PIM Product Model", {"product_name": "Linked Table"})
		by_attribute = {row.attribute: row for row in product.attribute_values}
		self.assertEqual(
			(
				by_attribute["lnk_sold_under"].value_link_doctype,
				by_attribute["lnk_sold_under"].value_link_name,
			),
			("Brand", "LNK Brand"),
		)
		# "Link Paints" is the category's title; its record is lnk_paints.
		self.assertEqual(
			(by_attribute["lnk_shelf"].value_link_doctype, by_attribute["lnk_shelf"].value_link_name),
			("PIM Category", "lnk_paints"),
		)

	def test_a_name_that_is_not_there_or_is_there_twice_is_refused_with_what_to_write(self):
		checked = self._run(self._rows(**{"Sold Under": "No Such Brand"}), save=False)
		self.assertFalse(checked["ok"])
		self.assertIn(
			"Sold Under: there is no Brand called No Such Brand. Write its name exactly as its own list shows it.",
			checked["products"][0]["message"],
		)
		self.assertFalse(frappe.db.exists("PIM Product Model", {"product_name": "Linked Table"}))
		column = {"label": "Shelf", "link_doctype": "PIM Category"}
		with patch.object(product_import.frappe, "get_all", return_value=["lnk_a", "lnk_b"]):
			with self.assertRaises(frappe.ValidationError) as caught:
				product_import._linked_record(column, "Paints Twice")
		self.assertIn(
			"Shelf: more than one PIM Category is called Paints Twice. Write its code instead.",
			str(caught.exception),
		)
