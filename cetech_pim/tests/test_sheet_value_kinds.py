# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The sheet takes a date, a long text, a web address and several choices.

Until now these four kinds of specification were left out of the sheet and entered on the
product's form afterwards. A link to another record still is.
"""

import frappe

from cetech_pim.services import product_import
from cetech_pim.services.product_import import import_template
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	ensure_uom,
	make_attribute,
	make_family,
	make_group,
	make_item,
	make_option,
	make_user,
)

HEADINGS = [
	"Product name",
	"Brand",
	"Manufacturer model",
	"Category",
	"Title",
	"Short description",
	"Made On",
	"Care",
	"Maker Page",
	"Materials",
	"ERPNext Item",
	"Offer name",
	"Quantity",
	"Pack unit",
]


class TestSheetValueKinds(PIMTestCase):
	def setUp(self):
		super().setUp()
		group = make_group("svk_group", "Sheet value kinds")
		made_on = make_attribute("svk_made_on", "Made On", group.name, "Date")
		care = make_attribute("svk_care", "Care", group.name, "Long Text")
		page = make_attribute("svk_page", "Maker Page", group.name, "URL")
		self.materials = make_attribute("svk_materials", "Materials", group.name, "Multi Select")
		self.wood = make_option(self.materials.name, "svk_wood", "Wood")
		self.metal = make_option(self.materials.name, "svk_metal", "Metal")
		make_option(self.materials.name, "svk_glass", "Glass")
		self.family = make_family(
			"svk_family",
			"Sheet value kinds",
			[
				{"attribute": made_on.name, "sort_order": 10},
				{"attribute": care.name, "sort_order": 20},
				{"attribute": page.name, "sort_order": 30},
				{"attribute": self.materials.name, "sort_order": 40},
			],
		)
		make_item("SVK-ITEM", stock_uom=ensure_uom("Piece"))
		self.editor = make_user("svk.editor@example.com", "PIM Editor")

	def _rows(self, name="Sheetkind Table", **cells):
		values = {
			"Product name": name,
			"Manufacturer model": "none",
			"ERPNext Item": "SVK-ITEM",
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

	def test_the_sheet_has_a_column_for_each_and_says_how_to_fill_them(self):
		frappe.set_user(self.editor.name)
		self.addCleanup(frappe.set_user, "Administrator")
		template = import_template(self.family.name)
		self.assertEqual(template["headings"], HEADINGS)
		self.assertEqual(template["left_out"], [])
		notes = " ".join(template["notes"])
		self.assertIn("Made On is a date, written year-month-day, such as 2026-11-19.", notes)
		self.assertIn("Materials takes one or more of: Glass, Metal, Wood.", notes)
		self.assertIn("Put a semicolon between them.", notes)
		example = dict(zip(HEADINGS, template["example_rows"][0], strict=True))
		self.assertEqual(example["Made On"], "2026-01-31")
		self.assertEqual(example["Maker Page"], "https://example.com/page")
		self.assertEqual(example["Materials"], "Glass")

	def test_the_four_kinds_are_saved_as_the_form_saves_them(self):
		rows = self._rows(
			**{
				"Made On": "2026-03-09",
				"Care": "Wipe with a dry cloth. Keep out of the rain.",
				"Maker Page": "https://example.com/tables/oak",
				"Materials": "wood; Metal;wood",
			}
		)
		saved = self._run(rows, save=True)
		self.assertTrue(saved["ok"], saved)
		product = frappe.get_doc("PIM Product Model", {"product_name": "Sheetkind Table"})
		by_attribute = {}
		for row in product.attribute_values:
			by_attribute.setdefault(row.attribute, []).append(row)
		self.assertEqual(str(by_attribute["svk_made_on"][0].value_date), "2026-03-09")
		self.assertEqual(
			by_attribute["svk_care"][0].value_long_text, "Wipe with a dry cloth. Keep out of the rain."
		)
		self.assertEqual(by_attribute["svk_page"][0].value_url, "https://example.com/tables/oak")
		# One row for each choice, and a choice written twice counts once.
		self.assertEqual(
			[row.value_option for row in by_attribute[self.materials.name]], [self.wood.name, self.metal.name]
		)

	def test_a_date_from_an_excel_cell_is_read_and_a_wrong_one_is_refused_with_what_to_write(self):
		self.assertEqual(product_import._date("2026-03-09 00:00:00", "Made On"), "2026-03-09")
		self.assertEqual(product_import._date("2026-3-9", "Made On"), "2026-03-09")
		for wrong, words in (
			({"Made On": "09/03/2026"}, "Made On: 09/03/2026 is not a date. Write it year-month-day"),
			({"Made On": "2026-02-30"}, "Made On: 2026-02-30 is not a date"),
			({"Materials": "Wood; Stone"}, "Materials: Stone is not one of the choices (Glass, Metal, Wood)"),
			(
				{"Maker Page": "example.com/oak"},
				"Maker Page: example.com/oak is not a web address. Write it in full, starting with https://.",
			),
		):
			with self.subTest(wrong=wrong):
				checked = self._run(self._rows(**wrong), save=False)
				self.assertFalse(checked["ok"])
				self.assertIn(words, checked["products"][0]["message"])
		self.assertFalse(frappe.db.exists("PIM Product Model", {"product_name": "Sheetkind Table"}))
