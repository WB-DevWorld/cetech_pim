# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""A family's products are handed out as a sheet with the import's own headings.

What is downloaded can be read as it is and brought back in: a check of the downloaded
sheet finds every product, item and pack already there and adds nothing.
"""

import base64

import frappe
from frappe.utils import today

from cetech_pim.services import product_import, sheet_files
from cetech_pim.services.product_export import export_sheet, family_sheet
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	ensure_measured_uom,
	ensure_uom,
	make_attribute,
	make_category,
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
	"Finish",
	"Coverage",
	"Indoor",
	"Made On",
	"Materials",
	"Sold Under",
	"ERPNext Item",
	"Volume",
	"Volume unit",
	"Colour",
	"Offer name",
	"Quantity",
	"Pack unit",
]


class TestProductExport(PIMTestCase):
	def setUp(self):
		super().setUp()
		from cetech_pim.services.sku_codes import ensure_code_counter

		ensure_code_counter()
		if not frappe.db.exists("Brand", "PX Brand"):
			frappe.get_doc({"doctype": "Brand", "brand": "PX Brand"}).insert(ignore_permissions=True)
		self.litre = ensure_measured_uom("PX Litre", "Volume")
		group = make_group("px_group", "Product export")
		finish = make_attribute("px_finish", "Finish", group.name, "Text")
		coverage = make_attribute("px_coverage", "Coverage", group.name, "Decimal")
		indoor = make_attribute("px_indoor", "Indoor", group.name, "Boolean")
		made_on = make_attribute("px_made_on", "Made On", group.name, "Date")
		materials = make_attribute("px_materials", "Materials", group.name, "Multi Select")
		make_option(materials.name, "px_wood", "Wood")
		make_option(materials.name, "px_metal", "Metal")
		sold_under = make_attribute("px_sold_under", "Sold Under", group.name, "Link", link_doctype="Brand")
		volume = make_attribute(
			"px_volume", "Volume", group.name, "Measurement", allowed_units=[{"uom": self.litre}]
		)
		colour = make_attribute("px_colour", "Colour", group.name, "Select")
		make_option(colour.name, "px_cream", "Cream")
		make_option(colour.name, "px_grey", "Grey")
		self.family = make_family(
			"px_paint",
			"Export paint",
			[
				{"attribute": finish.name, "sort_order": 10},
				{"attribute": coverage.name, "sort_order": 20},
				{"attribute": indoor.name, "sort_order": 30},
				{"attribute": made_on.name, "sort_order": 40},
				{"attribute": materials.name, "sort_order": 50},
				{"attribute": sold_under.name, "sort_order": 60},
				{"attribute": volume.name, "required": 1, "variant_dimension": 1, "sort_order": 70},
				{"attribute": colour.name, "required": 1, "variant_dimension": 1, "sort_order": 80},
			],
		)
		make_category("px_paints", "Export Paints")
		for code in ("PX-4-CREAM", "PX-10-GREY"):
			make_item(code, stock_uom=ensure_uom("Piece"))
		self.editor = make_user("px.editor@example.com", "PIM Editor")
		self.reviewer = make_user("px.reviewer@example.com", "PIM Reviewer")
		self.outsider = make_user("px.outsider@example.com", "Stock User")

	def _line(self, **cells):
		return [cells.get(heading, "") for heading in HEADINGS]

	def _as(self, user, call, *args, **kwargs):
		frappe.set_user(user.name)
		try:
			return call(*args, **kwargs)
		finally:
			frappe.set_user("Administrator")

	def _bring_in(self):
		bucket = {"ERPNext Item": "PX-4-CREAM", "Volume": "4", "Volume unit": self.litre, "Colour": "Cream"}
		rows = [
			HEADINGS,
			self._line(
				**{
					"Product name": "Export Matt Paint",
					"Manufacturer model": "none",
					"Category": "Export Paints",
					"Title": "Matt paint for walls",
					"Short description": "Covers well.",
					"Finish": "Matt",
					"Coverage": "12.5",
					"Indoor": "yes",
					"Made On": "2026-03-09",
					"Materials": "wood;Metal",
					"Sold Under": "PX Brand",
					"Offer name": "1 bucket",
				},
				**bucket,
			),
			self._line(**{"Offer name": "Box of 4", "Quantity": "4", "Pack unit": "box"}, **bucket),
			self._line(
				**{"ERPNext Item": "PX-10-GREY", "Volume": "10", "Volume unit": self.litre, "Colour": "Grey"}
			),
			self._line(**{"Product name": "Export Primer", "Manufacturer model": "PR-1", "Finish": "Gloss"}),
		]
		saved = self._as(self.editor, product_import._run, self.family.name, rows, save=True)
		self.assertTrue(saved["ok"], saved)

	def test_the_sheet_reads_as_the_import_would_be_written(self):
		self._bring_in()
		sheet = self._as(self.reviewer, family_sheet, self.family.name)
		self.assertEqual(sheet["headings"], HEADINGS)
		self.assertEqual(sheet["filename"], f"pim_products_px_paint_{today()}.xlsx")
		self.assertEqual(sheet["counts"], {"products": 2, "items": 2, "offers": 2, "lines": 4})
		bucket = {"ERPNext Item": "PX-4-CREAM", "Volume": "4", "Volume unit": self.litre, "Colour": "Cream"}
		self.assertEqual(
			sheet["rows"],
			[
				# The product's own details are on its first line only; its name is on every line.
				self._line(
					**{
						"Product name": "Export Matt Paint",
						"Manufacturer model": "none",
						"Category": "Export Paints",
						"Title": "Matt paint for walls",
						"Short description": "Covers well.",
						"Finish": "Matt",
						"Coverage": "12.5",
						"Indoor": "yes",
						"Made On": "2026-03-09",
						"Materials": "Wood; Metal",
						"Sold Under": "PX Brand",
						"Offer name": "1 bucket",
						"Quantity": "1",
					},
					**bucket,
				),
				self._line(
					**{
						"Product name": "Export Matt Paint",
						"Offer name": "Box of 4",
						"Quantity": "4",
						"Pack unit": "Box",
					},
					**bucket,
				),
				# An item that is not offered yet still has its line.
				self._line(
					**{
						"Product name": "Export Matt Paint",
						"ERPNext Item": "PX-10-GREY",
						"Volume": "10",
						"Volume unit": self.litre,
						"Colour": "Grey",
					}
				),
				# So has a product without items.
				self._line(
					**{"Product name": "Export Primer", "Manufacturer model": "PR-1", "Finish": "Gloss"}
				),
			],
		)

	def test_the_download_is_an_excel_file_that_goes_back_in_and_adds_nothing(self):
		self._bring_in()
		lines = self._as(self.editor, family_sheet, self.family.name)
		sheet = self._as(self.editor, export_sheet, self.family.name)
		self.assertEqual(sheet["filename"], f"pim_products_px_paint_{today()}.xlsx")
		self.assertEqual(sheet["counts"], lines["counts"])
		# The page gets the file and the numbers, not the lines a second time.
		self.assertNotIn("rows", sheet)
		content = base64.b64decode(sheet["content"])
		read = [[cell or "" for cell in row] for row in sheet_files.rows_of(content)]
		self.assertEqual(read, [lines["headings"], *lines["rows"]])
		# 12.5 and 2026-03-09 are text in the file, so Excel shows them as the PIM holds them.
		self.assertIn("12.5", read[1])
		self.assertIn("2026-03-09", read[1])

		file_doc = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": sheet["filename"],
				"content": content,
				"is_private": 1,
				"decode": False,
			}
		).insert(ignore_permissions=True)
		frappe.db.set_value("File", file_doc.name, "owner", self.editor.name, update_modified=False)
		checked = self._as(self.editor, product_import.check_sheet, self.family.name, file_doc.file_url)
		self.assertTrue(checked["ok"], checked)
		counts = checked["counts"]
		self.assertEqual(
			(counts["products"], counts["new_products"], counts["items"], counts["offers"]), (2, 0, 0, 0)
		)

	def test_the_downloaded_lines_go_back_in_and_add_nothing(self):
		self._bring_in()
		sheet = self._as(self.editor, family_sheet, self.family.name)
		checked = self._as(
			self.editor,
			product_import._run,
			self.family.name,
			[sheet["headings"], *sheet["rows"]],
			save=False,
		)
		self.assertTrue(checked["ok"], checked)
		counts = checked["counts"]
		self.assertEqual(
			(counts["products"], counts["new_products"], counts["items"], counts["offers"]), (2, 0, 0, 0)
		)
		# Sorted another way in a spreadsheet, it is still the same products.
		mixed = [sheet["headings"], *reversed(sheet["rows"])]
		again = self._as(self.editor, product_import._run, self.family.name, mixed, save=False)
		self.assertTrue(again["ok"], again)
		self.assertEqual((again["counts"]["new_products"], again["counts"]["items"]), (0, 0))

	def test_what_is_switched_off_is_left_out_and_an_empty_family_gives_an_empty_sheet(self):
		self._bring_in()
		box = frappe.db.get_value("PIM Sellable Offer", {"display_label": "Box of 4"}, "name")
		frappe.db.set_value("PIM Sellable Offer", box, "enabled", 0)
		grey = frappe.db.get_value("PIM SKU", {"erp_item": "PX-10-GREY"}, "name")
		frappe.db.set_value("PIM SKU", grey, "enabled", 0)
		primer = frappe.db.get_value("PIM Product Model", {"product_name": "Export Primer"}, "name")
		frappe.db.set_value("PIM Product Model", primer, "enabled", 0)
		sheet = self._as(self.reviewer, family_sheet, self.family.name)
		self.assertEqual(sheet["counts"], {"products": 1, "items": 1, "offers": 1, "lines": 1})
		self.assertEqual(sheet["rows"][0][HEADINGS.index("Offer name")], "1 bucket")

		empty = make_family("px_empty", "Export empty", [{"attribute": "px_finish"}])
		nothing = self._as(self.reviewer, family_sheet, empty.name)
		self.assertEqual(nothing["rows"], [])
		self.assertEqual(nothing["counts"]["products"], 0)
		self.assertIn("Finish", nothing["headings"])
		# Nothing to download: no file is made.
		no_file = self._as(self.reviewer, export_sheet, empty.name)
		self.assertNotIn("content", no_file)
		self.assertEqual(no_file["counts"]["products"], 0)

	def test_only_someone_who_may_read_products_gets_the_sheet(self):
		self._bring_in()
		with self.assertRaises(frappe.PermissionError):
			self._as(self.outsider, export_sheet, self.family.name)
		with self.assertRaises(frappe.ValidationError):
			self._as(self.reviewer, export_sheet, "no-such-family")
