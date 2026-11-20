# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Products from one sheet, one family at a time.

The example is a paint family: a finish for the whole product, and items
that differ by volume and colour. A check saves nothing; an import saves
each product whose lines are all in order and leaves the others out whole.
"""

import frappe

from cetech_pim.services import product_import
from cetech_pim.services.product_import import (
	MAX_LINES,
	check_sheet,
	import_sheet,
	import_template,
)
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	ensure_measured_uom,
	ensure_uom,
	make_attribute,
	make_category,
	make_family,
	make_group,
	make_item,
	make_model,
	make_option,
	make_user,
)

HEADINGS = [
	"Product name",
	"Product code",
	"Brand",
	"Manufacturer model",
	"Category",
	"Title",
	"Short description",
	"Finish",
	"ERPNext Item",
	"Volume",
	"Volume unit",
	"Colour",
	"Offer name",
	"Quantity",
	"Pack unit",
]
# The sheet as it is handed out now. A sheet made before 0.13 also has a Product code column,
# and is still read; the tests below upload that older sheet unless they say otherwise.
SHEET = [heading for heading in HEADINGS if heading != "Product code"]
PRODUCT = {"product_name": "Import Matt Paint"}


def _counter():
	return int(frappe.db.sql("select `current` from `tabSeries` where `name` = 'CETECH-PIM-SKU-CODE'")[0][0])


class TestProductImport(PIMTestCase):
	def setUp(self):
		super().setUp()
		from cetech_pim.services.sku_codes import ensure_code_counter

		ensure_code_counter()
		self.litre = ensure_measured_uom("PI Litre", "Volume")
		self.gallon = ensure_measured_uom("PI Gallon", "Volume")
		group = make_group("pi_group", "Product import")
		volume = make_attribute(
			"pi_volume", "Volume", group.name, "Measurement", allowed_units=[{"uom": self.litre}]
		)
		colour = make_attribute("pi_colour", "Colour", group.name, "Select")
		finish = make_attribute("pi_finish", "Finish", group.name, "Text")
		# A link to another record. Until 0.18 the sheet left it to the form; it has a column now.
		batch = make_attribute("pi_brand_ref", "Brand Ref", group.name, "Link", link_doctype="Brand")
		make_option(colour.name, "cream", "Cream")
		make_option(colour.name, "grey", "Grey")
		self.family = make_family(
			"pi_paint",
			"Import paint",
			[
				{"attribute": finish.name, "sort_order": 10},
				{"attribute": batch.name, "sort_order": 15},
				{"attribute": volume.name, "required": 1, "variant_dimension": 1, "sort_order": 20},
				{"attribute": colour.name, "required": 1, "variant_dimension": 1, "sort_order": 30},
			],
		)
		self.other_family = make_family("pi_other", "Import other", [{"attribute": finish.name}])
		make_category("pi_paints", "Import Paints")
		for code in ("PI-4-CREAM", "PI-4-GREY", "PI-10-CREAM", "PI-SCREW"):
			make_item(code, stock_uom=ensure_uom("Piece"))
		self.editor = make_user("pi.editor@example.com", "PIM Editor")
		self.reviewer = make_user("pi.reviewer@example.com", "PIM Reviewer")

	def _line(self, **cells):
		by_heading = {
			"name": "Product name",
			"code": "Product code",
			"model": "Manufacturer model",
			"category": "Category",
			"title": "Title",
			"short": "Short description",
			"finish": "Finish",
			"item": "ERPNext Item",
			"volume": "Volume",
			"unit": "Volume unit",
			"colour": "Colour",
			"offer": "Offer name",
			"quantity": "Quantity",
			"pack": "Pack unit",
		}
		row = [""] * len(HEADINGS)
		for key, value in cells.items():
			row[HEADINGS.index(by_heading[key])] = value
		return row

	def _paint(self):
		return [
			HEADINGS,
			self._line(
				name="Import Matt Paint",
				model="none",
				category="Import Paints",
				title="Matt paint for walls",
				short="Covers well.",
				finish="Matt",
				item="PI-4-CREAM",
				volume="4",
				unit=self.litre,
				colour="Cream",
				offer="1 bucket",
			),
			self._line(item="PI-4-GREY", volume=4.0, unit=self.litre, colour="grey", offer="1 bucket"),
			self._line(
				name="Import Matt Paint",
				item="PI-10-CREAM",
				volume="10",
				unit=self.litre,
				colour="Cream",
				offer="Box of 4",
				quantity="4",
				pack="box",
			),
		]

	def _run(self, rows, save, user=None, family=None):
		frappe.set_user((user or self.editor).name)
		try:
			return product_import._run(family or self.family.name, rows, save=save)
		finally:
			frappe.set_user("Administrator")

	# ---------------------------------------------------------------- the sheet

	def test_the_sheet_for_a_family_has_its_columns_in_order_and_leaves_nothing_out(self):
		frappe.set_user(self.editor.name)
		self.addCleanup(frappe.set_user, "Administrator")
		template = import_template(self.family.name)
		headings = list(SHEET)
		headings.insert(headings.index("Finish") + 1, "Brand Ref")
		self.assertEqual(template["headings"], headings)
		self.assertNotIn("Product code", " ".join(template["notes"]))
		self.assertIn("found by its name", " ".join(template["notes"]))
		self.assertEqual(template["left_out"], [])
		self.assertEqual(template["filename"], "pim_products_pi_paint.csv")
		notes = " ".join(template["notes"])
		self.assertIn("Colour is one of: Cream, Grey.", notes)
		self.assertIn(f"Volume unit is one of: {self.litre}.", notes)
		self.assertIn("Box, Carton", notes)

	# ---------------------------------------------------------------- check, then import

	def test_a_check_reports_what_would_happen_and_saves_nothing(self):
		before = _counter()
		products = frappe.db.count("PIM Product Model")
		result = self._run(self._paint(), save=False)

		self.assertTrue(result["ok"])
		self.assertFalse(result["saved"])
		self.assertEqual(
			result["counts"],
			{
				"lines": 3,
				"products": 1,
				"products_in_order": 1,
				"products_with_problems": 0,
				"new_products": 1,
				"items": 3,
				"offers": 3,
			},
		)
		# The product's record code is given by the PIM, not made from the name.
		self.assertRegex(result["products"][0]["product_code"], r"^PIM-PM-\d{5}$")
		self.assertEqual(result["products"][0]["product_name"], "Import Matt Paint")
		self.assertEqual([line["line"] for line in result["products"][0]["lines"]], [2, 3, 4])
		self.assertEqual(frappe.db.count("PIM Product Model"), products)
		self.assertFalse(frappe.db.exists("PIM Product Model", PRODUCT))
		self.assertFalse(frappe.db.exists("PIM SKU", {"erp_item": "PI-4-CREAM"}))
		# No PIM code was used up by the check.
		self.assertEqual(_counter(), before)

	def test_an_import_saves_the_product_as_a_draft_with_items_offers_and_text(self):
		before = _counter()
		result = self._run(self._paint(), save=True)
		self.assertTrue(result["ok"])
		self.assertTrue(result["saved"])

		product = frappe.get_doc("PIM Product Model", PRODUCT)
		self.assertRegex(product.name, r"^PIM-PM-\d{5}$")
		self.assertEqual(result["products"][0]["product_code"], product.name)
		self.assertEqual(product.product_family, self.family.name)
		self.assertEqual(product.lifecycle_status, "Draft")
		self.assertEqual(product.editorial_state, "Draft")
		self.assertEqual(product.no_manufacturer_model, 1)
		self.assertEqual(product.primary_category, "pi_paints")
		self.assertEqual(product.owner, self.editor.name)
		self.assertEqual(
			[(row.attribute, row.value_text) for row in product.attribute_values], [("pi_finish", "Matt")]
		)
		content = frappe.get_doc("PIM Localized Content", {"product_model": product.name})
		self.assertEqual(content.title, "Matt paint for walls")
		self.assertEqual(content.short_description, "Covers well.")

		skus = frappe.get_all(
			"PIM SKU",
			filters={"product_model": product.name},
			fields=["name", "erp_item", "sku_code", "variant_label"],
			order_by="creation asc",
		)
		self.assertEqual([sku.erp_item for sku in skus], ["PI-4-CREAM", "PI-4-GREY", "PI-10-CREAM"])
		# Three items and one pack, the box of four, each took one code.
		self.assertEqual(_counter(), before + 4)
		self.assertIn("Cream", skus[0].variant_label)
		self.assertIn("Grey", skus[1].variant_label)
		offers = {
			offer.sku: offer
			for offer in frappe.get_all(
				"PIM Sellable Offer",
				filters={"sku": ["in", [sku.name for sku in skus]]},
				fields=["sku", "display_label", "quantity", "pack_unit", "store_sku", "offer_code"],
			)
		}
		self.assertEqual(offers[skus[0].name].store_sku, skus[0].sku_code)
		self.assertEqual(offers[skus[0].name].display_label, "1 bucket")
		box = offers[skus[2].name]
		self.assertRegex(box.store_sku, r"^CT-\d{6}$")
		self.assertNotIn(box.store_sku, [sku.sku_code for sku in skus])
		self.assertEqual(box.pack_unit, "Box")
		self.assertRegex(box.offer_code, r"^PIM-OFFER-\d{5}$")
		# Nothing was written to ERPNext's Item.
		self.assertEqual(frappe.db.count("Item", {"item_code": ["like", "PI-%"]}), 4)

	def test_importing_the_same_sheet_again_adds_nothing(self):
		self._run(self._paint(), save=True)
		before = _counter()
		again = self._run(self._paint(), save=True)
		self.assertTrue(again["ok"])
		self.assertEqual(again["counts"]["new_products"], 0)
		self.assertEqual(again["counts"]["items"], 0)
		self.assertEqual(again["counts"]["offers"], 0)
		self.assertTrue(again["products"][0]["existing"])
		self.assertIn("already", again["products"][0]["lines"][0]["message"])
		self.assertEqual(_counter(), before)

	def test_one_item_sold_three_ways_is_one_item_and_three_offers(self):
		# The other family has no volume or colour, so its sheet has no such columns.
		keep = [i for i, heading in enumerate(HEADINGS) if heading not in ("Volume", "Volume unit", "Colour")]
		rows = [
			HEADINGS,
			self._line(name="Import Screw", item="PI-SCREW", offer="1 piece"),
			self._line(item="PI-SCREW", offer="Half box (100 pieces)", quantity="100", pack="Box"),
			self._line(item="PI-SCREW", offer="Box (200 pieces)", quantity="200", pack="Box"),
		]
		rows = [[row[i] for i in keep] for row in rows]
		result = self._run(rows, save=True, family=self.other_family.name)
		self.assertTrue(result["ok"], result)
		self.assertEqual(result["counts"]["items"], 1)
		self.assertEqual(result["counts"]["offers"], 3)
		sku = frappe.db.get_value("PIM SKU", {"erp_item": "PI-SCREW"}, ["name", "sku_code"], as_dict=True)
		codes = frappe.get_all(
			"PIM Sellable Offer", filters={"sku": sku.name}, pluck="store_sku", order_by="quantity asc"
		)
		# One piece carries the item's code. Each box has a plain code of its own.
		self.assertEqual(codes[0], sku.sku_code)
		self.assertEqual(len(set(codes)), 3)
		for code in codes:
			self.assertRegex(code, r"^CT-\d{6}$")
		# The same sheet again finds each pack by its quantity and unit, and adds nothing.
		again = self._run(rows, save=True, family=self.other_family.name)
		self.assertTrue(again["ok"], again)
		self.assertEqual(again["counts"]["offers"], 0)
		self.assertEqual(frappe.db.count("PIM Sellable Offer", {"sku": sku.name}), 3)

	# ---------------------------------------------------------------- problems

	def test_a_product_with_a_bad_line_is_left_out_whole_and_the_others_are_saved(self):
		rows = self._paint()
		rows[2] = self._line(item="PI-4-GREY", volume="4", unit=self.litre, colour="Purple", offer="1 bucket")
		rows.append(self._line(name="Import Gloss Paint", finish="Gloss"))
		before = _counter()
		result = self._run(rows, save=True)

		self.assertFalse(result["ok"])
		self.assertEqual(result["counts"]["products_in_order"], 1)
		self.assertEqual(result["counts"]["products_with_problems"], 1)
		matt, gloss = result["products"]
		self.assertFalse(matt["ok"])
		self.assertIn("Left out", matt["message"])
		self.assertIn("Purple is not one of the choices (Cream, Grey)", matt["lines"][1]["message"])
		self.assertIn("waits for the other lines", matt["lines"][0]["message"])
		self.assertFalse(frappe.db.exists("PIM Product Model", PRODUCT))
		self.assertFalse(frappe.db.exists("PIM SKU", {"erp_item": "PI-4-CREAM"}))
		self.assertTrue(gloss["ok"])
		self.assertTrue(frappe.db.exists("PIM Product Model", {"product_name": "Import Gloss Paint"}))
		# The left-out product used up no PIM code.
		self.assertEqual(_counter(), before)

	def test_one_item_under_two_products_of_one_sheet_is_refused_in_the_sheet_s_own_words(self):
		rows = [
			HEADINGS,
			self._line(
				name="Import Matt Paint",
				model="none",
				item="PI-4-CREAM",
				volume="4",
				unit=self.litre,
				colour="Cream",
			),
			self._line(
				name="Import Gloss Paint",
				model="none",
				item="PI-4-CREAM",
				volume="4",
				unit=self.litre,
				colour="Cream",
			),
		]
		checked = self._run(rows, save=False)
		first, second = checked["products"]
		self.assertTrue(first["ok"])
		self.assertFalse(second["ok"])
		# The line and the product are named as the sheet has them, not by a code a check gives back.
		self.assertEqual(
			second["lines"][0]["message"],
			"ERPNext Item PI-4-CREAM is on line 2 of this sheet too, under the product Import Matt Paint. "
			"An Item belongs to one product: correct one of the two lines.",
		)

	def test_the_rules_of_the_forms_apply_to_every_line(self):
		rows = self._paint()
		rows[1][HEADINGS.index("Volume unit")] = self.gallon
		rows[3][HEADINGS.index("ERPNext Item")] = "PI-NO-SUCH-ITEM"
		result = self._run(rows, save=False)
		lines = result["products"][0]["lines"]
		self.assertFalse(result["ok"])
		self.assertIn(f"{self.gallon} is not one of these units", lines[0]["message"])
		self.assertTrue(lines[1]["ok"])
		self.assertFalse(lines[2]["ok"])
		self.assertTrue(lines[2]["message"])

	def test_values_are_read_strictly(self):
		rows = self._paint()
		rows[1][HEADINGS.index("Volume")] = "four"
		rows[2][HEADINGS.index("Pack unit")] = "Crate"
		rows[3][HEADINGS.index("Offer name")] = ""
		result = self._run(rows, save=False)
		lines = result["products"][0]["lines"]
		self.assertIn("four is not a number", lines[0]["message"])
		self.assertIn("Pack unit Crate is not one of", lines[1]["message"])
		self.assertIn("no Offer name", lines[2]["message"])

	def test_a_product_in_another_family_is_refused_and_one_in_this_family_gets_items_added(self):
		# A product is found by its name. The same name in another family stops the sheet.
		elsewhere = make_model("pi_elsewhere", "Import Matt Paint", self.other_family.name, [])
		refused = self._run(self._paint(), save=True)
		self.assertFalse(refused["ok"])
		self.assertIn("already exists in the family", refused["products"][0]["message"])
		self.assertIn("another name", refused["products"][0]["message"])
		self.assertEqual(frappe.db.count("PIM Product Model", PRODUCT), 1)
		frappe.delete_doc("PIM Product Model", elsewhere.name, force=True)

		# By name, in this family: its own details stay and the items are added.
		named = make_model("pi_named", "Import Matt Paint", self.family.name, [])
		by_name = self._run(self._paint(), save=True)
		self.assertTrue(by_name["ok"], by_name)
		self.assertTrue(by_name["products"][0]["existing"])
		self.assertEqual(by_name["products"][0]["product_code"], named.name)
		self.assertEqual(by_name["counts"]["new_products"], 0)
		self.assertEqual(frappe.db.count("PIM Product Model", PRODUCT), 1)
		self.assertEqual(frappe.db.count("PIM SKU", {"product_model": named.name}), 3)

		# A sheet made before 0.13 may still name the product by its code.

		make_model("pi_existing", "Existing Paint", self.family.name, [])
		rows = [
			HEADINGS,
			self._line(
				name="Renamed In The Sheet",
				code="pi_existing",
				finish="Silk",
				item="PI-SCREW",
				volume="10",
				unit=self.litre,
				colour="Grey",
			),
		]
		added = self._run(rows, save=True)
		self.assertTrue(added["ok"], added)
		self.assertTrue(added["products"][0]["existing"])
		product = frappe.get_doc("PIM Product Model", "pi_existing")
		self.assertEqual(product.product_name, "Existing Paint")
		self.assertEqual(len(product.attribute_values), 0)
		self.assertTrue(frappe.db.exists("PIM SKU", {"erp_item": "PI-SCREW", "product_model": "pi_existing"}))

	def test_the_sheet_as_it_is_handed_out_has_no_product_code_and_imports(self):
		keep = [index for index, heading in enumerate(HEADINGS) if heading != "Product code"]
		rows = [[row[index] for index in keep] for row in self._paint()]
		self.assertEqual(rows[0], SHEET)
		result = self._run(rows, save=True)
		self.assertTrue(result["ok"], result)
		self.assertEqual(result["counts"]["new_products"], 1)
		self.assertEqual(result["counts"]["items"], 3)
		self.assertEqual(frappe.db.count("PIM Product Model", PRODUCT), 1)

	def test_a_sheet_with_the_wrong_headings_or_nothing_in_it_is_not_started(self):
		wrong = self._run([[*HEADINGS, "Price"], self._line(name="X")], save=True)
		self.assertFalse(wrong["ok"])
		self.assertIn("Price", wrong["problems"][0])
		self.assertEqual(wrong["products"], [])
		self.assertIn("empty", self._run([], save=True)["problems"][0])
		self.assertIn("no lines", self._run([HEADINGS], save=True)["problems"][0])
		many = [HEADINGS] + [self._line(name=f"P {n}") for n in range(MAX_LINES + 1)]
		self.assertIn(str(MAX_LINES), self._run(many, save=True)["problems"][0])
		self.assertFalse(frappe.db.exists("PIM Product Model", {"product_name": "X"}))

	def test_a_reviewer_cannot_check_or_import(self):
		with self.assertRaises(frappe.PermissionError):
			self._run(self._paint(), save=False, user=self.reviewer)
		frappe.set_user(self.reviewer.name)
		self.addCleanup(frappe.set_user, "Administrator")
		with self.assertRaises(frappe.PermissionError):
			import_template(self.family.name)

	# ---------------------------------------------------------------- the uploaded file

	def _upload(self, name, text, owner):
		file_doc = frappe.get_doc(
			{"doctype": "File", "file_name": name, "content": text.encode(), "is_private": 1, "decode": False}
		).insert(ignore_permissions=True)
		frappe.db.set_value("File", file_doc.name, "owner", owner, update_modified=False)
		return file_doc.file_url

	def test_the_sheet_is_read_from_the_uploader_s_own_csv_file(self):
		text = "\n".join(",".join(str(cell) for cell in row) for row in self._paint())
		url = self._upload("paint.csv", text, self.editor.name)
		frappe.set_user(self.editor.name)
		self.addCleanup(frappe.set_user, "Administrator")
		checked = check_sheet(self.family.name, url)
		self.assertTrue(checked["ok"], checked)
		self.assertFalse(frappe.db.exists("PIM Product Model", PRODUCT))
		saved = import_sheet(self.family.name, url)
		self.assertTrue(saved["ok"])
		self.assertTrue(frappe.db.exists("PIM Product Model", PRODUCT))

	def test_someone_else_s_file_and_other_kinds_of_file_are_refused(self):
		text = "\n".join(",".join(str(cell) for cell in row) for row in self._paint())
		theirs = self._upload("theirs.csv", text, "Administrator")
		notes = self._upload("notes.txt", text, self.editor.name)
		frappe.set_user(self.editor.name)
		self.addCleanup(frappe.set_user, "Administrator")
		with self.assertRaises(frappe.ValidationError):
			check_sheet(self.family.name, theirs)
		with self.assertRaises(frappe.ValidationError):
			check_sheet(self.family.name, notes)

	def test_an_excel_sheet_is_read_the_same_way(self):
		from frappe.utils.xlsxutils import make_xlsx

		rows = self._paint()
		# Excel hands numbers over as numbers.
		rows[1][HEADINGS.index("Volume")] = 4
		rows[3][HEADINGS.index("Quantity")] = 4
		content = make_xlsx(rows, "Products").getvalue()
		file_doc = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": "paint.xlsx",
				"content": content,
				"is_private": 1,
				"decode": False,
			}
		).insert(ignore_permissions=True)
		frappe.db.set_value("File", file_doc.name, "owner", self.editor.name, update_modified=False)
		frappe.set_user(self.editor.name)
		self.addCleanup(frappe.set_user, "Administrator")
		checked = check_sheet(self.family.name, file_doc.file_url)
		self.assertTrue(checked["ok"], checked)
		self.assertEqual(checked["counts"]["items"], 3)
		self.assertEqual(checked["counts"]["offers"], 3)

	def test_the_sheet_comes_with_two_made_up_lines_that_fit_its_columns(self):
		frappe.set_user(self.editor.name)
		self.addCleanup(frappe.set_user, "Administrator")
		template = import_template(self.family.name)
		first, second = template["example_rows"]
		headings = template["headings"]
		self.assertEqual(len(first), len(headings))
		self.assertEqual(len(second), len(headings))
		by_heading = dict(zip(headings, first, strict=True))
		# A link is left empty in the made-up lines: a made-up name would be refused.
		self.assertEqual(by_heading["Brand Ref"], "")
		self.assertEqual(by_heading["ERPNext Item"], "ITEM-CODE-1")
		self.assertEqual(by_heading["Colour"], "Cream")
		self.assertEqual(by_heading["Volume unit"], self.litre)
		self.assertEqual(dict(zip(headings, second, strict=True))["Pack unit"], "Box")
		self.assertEqual(template["example_filename"], "pim_products_pi_paint_example.csv")
		# Showing the example saves nothing.
		self.assertFalse(frappe.db.exists("PIM Product Model", "example_product"))
