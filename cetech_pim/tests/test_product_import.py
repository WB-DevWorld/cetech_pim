# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Products from one sheet, one family at a time.

The example is a paint family: a finish for the whole product, and items
that differ by volume and colour. A check saves nothing; an import saves
each product whose lines are all in order and leaves the others out whole.
"""

import base64
import time
from io import BytesIO
from unittest.mock import patch

import frappe
from openpyxl import load_workbook

from cetech_pim.services import long_sheets, product_import, sheet_files
from cetech_pim.services.long_sheets import long_sheet_state
from cetech_pim.services.product_import import (
	MAX_LINES,
	check_sheet,
	import_sheet,
	import_template,
	template_file,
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
			"brand": "Brand",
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
		self.assertIn("at most 2000 lines", " ".join(template["notes"]))
		self.assertIn(
			"more than 150 lines is checked and imported in the background", " ".join(template["notes"])
		)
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
				"changed_products": 0,
				"items": 3,
				"offers": 3,
			},
		)
		# A check gives the product's record code back, so its report does not show one.
		self.assertEqual(result["products"][0]["product_code"], "")
		self.assertEqual([line.get("store_sku") for line in result["products"][0]["lines"]], ["", "", ""])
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
		self.assertRegex(box.store_sku, r"^PIM-\d{6}$")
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
			self.assertRegex(code, r"^PIM-\d{6}$")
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

	# ---------------------------------------------------------------- the same product twice (D73)

	def test_a_check_lists_a_new_product_that_looks_like_one_the_pim_has(self):
		there = make_model("pi_twin", "Import Claw Hammer 16oz", self.other_family.name, [])
		rows = [
			HEADINGS,
			self._line(name="Import Claw-Hammer 16 oz", finish="Matt"),
			self._line(name="Import Gloss Paint", finish="Gloss"),
		]
		products = frappe.db.count("PIM Product Model")
		checked = self._run(rows, save=False)
		self.assertEqual(
			checked["twins"],
			[
				{
					"line": 2,
					"product_name": "Import Claw-Hammer 16 oz",
					"looks_like": [
						{
							"product": there.name,
							"item": "",
							"line": None,
							"label": "Import Claw Hammer 16oz",
							"why": "Same name",
							"code": "",
							"kind": "Import other",
						}
					],
				}
			],
		)
		# It is for a person to look at. The check is in order and counts what it counted before.
		self.assertTrue(checked["ok"])
		self.assertEqual((checked["counts"]["products_in_order"], checked["counts"]["new_products"]), (2, 2))
		self.assertEqual([product["message"] for product in checked["products"]], ["", ""])
		self.assertEqual(frappe.db.count("PIM Product Model"), products)
		# A PIM Manager is shown the same.
		manager = make_user("pi.manager@example.test", "PIM Manager")
		self.assertEqual(self._run(rows, save=False, user=manager)["twins"], checked["twins"])

		# Loading is not refused, and its report is what it was.
		saved = self._run(rows, save=True)
		self.assertTrue(saved["ok"])
		self.assertNotIn("twins", saved)
		self.assertEqual(saved["counts"]["new_products"], 2)
		self.assertTrue(frappe.db.exists("PIM Product Model", {"product_name": "Import Claw-Hammer 16 oz"}))
		# From then on the line is that product, found by its name, and no new one.
		again = self._run(rows, save=False)
		self.assertEqual((again["counts"]["new_products"], again["twins"]), (0, []))

	def test_a_check_lists_two_products_of_one_sheet_that_look_alike(self):
		rows = [
			HEADINGS,
			self._line(name="Import Claw Hammer 16oz", finish="Matt"),
			self._line(name="Import Gloss Paint", finish="Gloss"),
			self._line(name="import claw-hammer, 16 OZ", finish="Matt"),
		]
		checked = self._run(rows, save=False)
		self.assertTrue(checked["ok"])
		self.assertEqual(checked["counts"]["new_products"], 3)
		self.assertEqual(
			checked["twins"],
			[
				{
					"line": 4,
					"product_name": "import claw-hammer, 16 OZ",
					"looks_like": [
						{
							"product": "",
							"item": "",
							"line": 2,
							"label": "Import Claw Hammer 16oz",
							"why": "Same name",
							"code": "",
							"kind": "",
						}
					],
				}
			],
		)
		# The check took its own products back before it looked: nothing of the sheet was "there".
		self.assertFalse(frappe.db.exists("PIM Product Model", {"product_name": "Import Claw Hammer 16oz"}))

	def test_the_same_brand_and_model_number_is_a_sign_and_none_is_no_model_number(self):
		if not frappe.db.exists("Brand", "Pitwin"):
			frappe.get_doc({"doctype": "Brand", "brand": "Pitwin"}).insert()
		there = make_model(
			"pi_twin_drill",
			"Import drill",
			self.other_family.name,
			[],
			brand="Pitwin",
			manufacturer_model="GSB-13",
		)
		rows = [
			HEADINGS,
			self._line(name="Import cordless drill", brand="Pitwin", model="gsb 13", finish="Matt"),
			self._line(name="Import bit set", brand="Pitwin", model="none", finish="Matt"),
			self._line(name="Import blade set", brand="Pitwin", model="None", finish="Matt"),
		]
		checked = self._run(rows, save=False)
		self.assertTrue(checked["ok"], checked)
		self.assertEqual(
			[
				(row["line"], [(twin["product"], twin["why"]) for twin in row["looks_like"]])
				for row in checked["twins"]
			],
			[(2, [(there.name, "Same brand and model number")])],
		)

	def test_a_product_found_by_its_name_and_one_that_is_left_out_are_not_listed(self):
		# The sheet's first product is this one: its items are added, so it is no second product.
		make_model("pi_twin_there", "Import Matt Paint", self.family.name, [])
		make_model("pi_twin_spelt", "Import-Matt Paint", self.other_family.name, [])
		make_model("pi_twin_gloss", "Import Gloss Paint", self.other_family.name, [])
		rows = self._paint()
		rows.append(
			self._line(
				name="Import Gloss-Paint", item="PI-SCREW", volume="10", unit=self.litre, colour="Purple"
			)
		)
		checked = self._run(rows, save=False)
		self.assertTrue(checked["products"][0]["existing"])
		self.assertFalse(checked["products"][1]["ok"])
		self.assertEqual(checked["twins"], [])
		# Once its line is corrected it would be made, and so it is looked at.
		rows[-1] = self._line(
			name="Import Gloss-Paint", item="PI-SCREW", volume="10", unit=self.litre, colour="Grey"
		)
		corrected = self._run(rows, save=False)
		self.assertTrue(corrected["ok"], corrected)
		self.assertEqual(
			[(row["line"], row["looks_like"][0]["label"]) for row in corrected["twins"]],
			[(5, "Import Gloss Paint")],
		)

	def test_a_sheet_that_is_not_started_has_no_list(self):
		refused = self._run([["Product name", "Nonsense"], ["Import Matt Paint", "x"]], save=False)
		self.assertFalse(refused["ok"])
		self.assertNotIn("twins", refused)

	def test_the_check_is_not_held_up_where_the_person_may_open_no_product(self):
		make_model("pi_twin_closed", "Import-Gloss Paint", self.other_family.name, [])
		rows = [HEADINGS, self._line(name="Import Gloss Paint", finish="Gloss")]
		with patch.object(product_import.twins, "among", side_effect=frappe.PermissionError):
			checked = self._run(rows, save=False)
		self.assertTrue(checked["ok"])
		self.assertEqual((checked["counts"]["new_products"], checked["twins"]), (1, []))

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
		# Showing the example saves nothing.
		self.assertFalse(frappe.db.exists("PIM Product Model", "example_product"))

	# ---------------------------------------------------------------- the sheet as an Excel file

	def _upload_file(self, name, content, owner):
		file_doc = frappe.get_doc(
			{"doctype": "File", "file_name": name, "content": content, "is_private": 1, "decode": False}
		).insert(ignore_permissions=True)
		frappe.db.set_value("File", file_doc.name, "owner", owner, update_modified=False)
		return file_doc.file_url

	def test_the_sheet_for_a_family_is_an_excel_file_whose_cells_are_text(self):
		frappe.set_user(self.editor.name)
		self.addCleanup(frappe.set_user, "Administrator")
		template = import_template(self.family.name)
		empty = template_file(self.family.name)
		self.assertEqual(empty["filename"], "pim_products_pi_paint.xlsx")
		book = load_workbook(BytesIO(base64.b64decode(empty["content"])))
		self.assertEqual(book.sheetnames, ["Products", "How to fill it"])
		products = book["Products"]
		self.assertEqual([cell.value for cell in products[1]], template["headings"])
		self.assertEqual(products.max_row, 1)
		# The whole column is text, so what staff type under a heading stays as typed.
		self.assertEqual(
			{products.column_dimensions[cell.column_letter].number_format for cell in products[1]}, {"@"}
		)
		# The notes of the dialog travel with the file.
		self.assertEqual([row[0].value for row in book["How to fill it"].iter_rows()], template["notes"])

		example = template_file(self.family.name, example=1)
		self.assertEqual(example["filename"], "pim_products_pi_paint_example.xlsx")
		lines = sheet_files.rows_of(base64.b64decode(example["content"]))
		self.assertEqual(lines[0], template["headings"])
		self.assertEqual([[cell or "" for cell in line] for line in lines[1:]], template["example_rows"])

		frappe.set_user(self.reviewer.name)
		with self.assertRaises(frappe.PermissionError):
			template_file(self.family.name)

	def test_an_excel_sheet_from_the_pim_keeps_what_was_written_and_is_read_from_its_products_sheet(self):
		rows = self._paint()
		# Excel would run the first as a formula, and turn the second into a date, in a cell
		# that is not text.
		rows[1][HEADINGS.index("Title")] = "=4+4 litres of matt"
		rows[1][HEADINGS.index("Finish")] = "10-12"
		content = sheet_files.workbook(rows[0], rows[1:], notes=["How to fill it."])
		book = load_workbook(BytesIO(content))
		title = book["Products"].cell(row=2, column=HEADINGS.index("Title") + 1)
		self.assertEqual(
			(title.value, title.data_type, title.number_format), ("=4+4 litres of matt", "s", "@")
		)
		# Saved with the notes in front: the lines are still read from the Products sheet.
		book.active = 1
		saved = BytesIO()
		book.save(saved)
		url = self._upload_file("paint.xlsx", saved.getvalue(), self.editor.name)
		frappe.set_user(self.editor.name)
		self.addCleanup(frappe.set_user, "Administrator")
		self.assertTrue(check_sheet(self.family.name, url)["ok"])
		self.assertTrue(import_sheet(self.family.name, url)["ok"])
		product = frappe.db.get_value("PIM Product Model", PRODUCT, "name")
		self.assertEqual(
			frappe.db.get_value("PIM Localized Content", {"product_model": product}, "title"),
			"=4+4 litres of matt",
		)
		self.assertEqual(
			frappe.db.get_value(
				"PIM Product Attribute Value", {"parent": product, "attribute": "pi_finish"}, "value_text"
			),
			"10-12",
		)

	# ---------------------------------------------------------------- a long sheet

	def _long(self):
		"""The paint sheet with a second product, uploaded by the Editor, and every sheet of
		more than two lines counted as long."""
		rows = [*self._paint(), self._line(name="Import Primer", model="PR-9", finish="Gloss")]
		text = "\n".join(",".join(str(cell) for cell in row) for row in rows)
		url = self._upload("long.csv", text, self.editor.name)
		limit = patch.object(product_import, "LINES_AT_ONCE", 2)
		limit.start()
		self.addCleanup(limit.stop)
		self.addCleanup(frappe.cache.delete_value, long_sheets._last_key(self.editor.name))
		frappe.cache.delete_value(long_sheets._last_key(self.editor.name))
		frappe.set_user(self.editor.name)
		self.addCleanup(frappe.set_user, "Administrator")
		return url

	def test_a_long_sheet_is_handed_to_the_background_and_reports_when_it_is_done(self):
		url = self._long()
		before = _counter()
		steps = []
		real = long_sheets.progress

		def told(job, done, total):
			steps.append((done, total))
			real(job, done, total)

		with patch.object(long_sheets, "progress", told):
			checked = check_sheet(self.family.name, url)
		# A test has no background worker, so the work is done by the time the call answers.
		self.assertEqual(checked["state"], "done")
		self.assertEqual((checked["lines"], checked["saved"], checked["file_url"]), (4, False, url))
		self.assertEqual(steps, [(0, 0), (1, 2), (2, 2)])
		self.assertTrue(checked["result"]["ok"], checked)
		self.assertEqual(checked["result"]["counts"]["products_in_order"], 2)
		self.assertNotIn("user", checked)
		# A check of a long sheet saves nothing either, and hands its PIM codes back.
		self.assertFalse(frappe.db.exists("PIM Product Model", PRODUCT))
		self.assertFalse(frappe.db.exists("PIM Product Model", {"product_name": "Import Primer"}))
		self.assertEqual(_counter(), before)

		# Its report is shown once to the person who comes back to the import, and never to another.
		self.assertEqual(long_sheet_state()["state"], "done")
		self.assertEqual(long_sheet_state(), {"state": "none"})
		self.assertEqual(long_sheet_state(job=checked["job"])["result"]["counts"]["products"], 2)
		frappe.set_user(self.reviewer.name)
		self.assertEqual(long_sheet_state(job=checked["job"]), {"state": "none"})
		self.assertEqual(long_sheet_state(), {"state": "none"})

		frappe.set_user(self.editor.name)
		saved = import_sheet(self.family.name, url)
		self.assertEqual((saved["state"], saved["saved"]), ("done", True))
		self.assertTrue(saved["result"]["ok"], saved)
		self.assertTrue(frappe.db.exists("PIM Product Model", PRODUCT))
		self.assertTrue(frappe.db.exists("PIM Product Model", {"product_name": "Import Primer"}))
		self.assertEqual(
			frappe.db.count("PIM SKU", {"product_model": ["like", "%"], "erp_item": "PI-4-CREAM"}), 1
		)

	def test_the_check_of_a_long_sheet_lists_likely_twins_too(self):
		there = make_model("pi_twin_long", "Import-Primer", self.other_family.name, [])
		url = self._long()
		checked = check_sheet(self.family.name, url)
		self.assertEqual(checked["state"], "done")
		self.assertTrue(checked["result"]["ok"], checked)
		self.assertEqual(
			[(row["line"], row["looks_like"][0]["product"]) for row in checked["result"]["twins"]],
			[(5, there.name)],
		)
		saved = import_sheet(self.family.name, url)
		self.assertTrue(saved["result"]["ok"], saved)
		self.assertNotIn("twins", saved["result"])
		self.assertTrue(frappe.db.exists("PIM Product Model", {"product_name": "Import Primer"}))

	def test_a_long_sheet_with_a_wrong_product_saves_the_others(self):
		rows = self._paint()
		rows[2][HEADINGS.index("Colour")] = "Purple"
		rows.append(self._line(name="Import Primer", model="PR-9", finish="Gloss"))
		text = "\n".join(",".join(str(cell) for cell in row) for row in rows)
		self._long()
		url = self._upload("long_wrong.csv", text, self.editor.name)
		saved = import_sheet(self.family.name, url)
		self.assertEqual(saved["state"], "done")
		self.assertFalse(saved["result"]["ok"])
		self.assertEqual(saved["result"]["counts"]["products_with_problems"], 1)
		self.assertFalse(frappe.db.exists("PIM Product Model", PRODUCT))
		self.assertTrue(frappe.db.exists("PIM Product Model", {"product_name": "Import Primer"}))

	def test_a_sheet_with_wrong_headings_is_answered_at_once_however_long_it_is(self):
		url = self._long()
		frappe.set_user("Administrator")
		text = "Product name,Price\n" + "\n".join(f"P {n},1" for n in range(5))
		wrong = self._upload("long_wrong_headings.csv", text, self.editor.name)
		frappe.set_user(self.editor.name)
		answer = check_sheet(self.family.name, wrong)
		self.assertNotIn("job", answer)
		self.assertIn("Price", answer["problems"][0])
		self.assertEqual(long_sheet_state(), {"state": "none"})
		# A short sheet is done at once, as before.
		with patch.object(product_import, "LINES_AT_ONCE", 150):
			self.assertNotIn("job", check_sheet(self.family.name, url))

	def test_one_long_sheet_at_a_time_and_one_that_went_silent_is_given_up(self):
		url = self._long()
		user = self.editor.name
		long_sheets._write({"job": "held", "user": user, "state": "waiting", "saved": True, "lines": 9})
		frappe.cache.set_value(long_sheets._last_key(user), "held")
		self.addCleanup(frappe.cache.delete_value, long_sheets._key("held"))
		with self.assertRaises(frappe.ValidationError) as caught:
			check_sheet(self.family.name, url)
		self.assertIn("still being worked on", str(caught.exception))
		self.assertEqual(long_sheet_state()["state"], "waiting")

		# No word from the worker for longer than a sheet may take: it is not coming any more.
		# A sheet that waits may wait for another person's long sheet: nine minutes is nothing.
		with patch.object(long_sheets.time, "time", return_value=time.time() + 9 * 60):
			self.assertEqual(long_sheet_state()["state"], "waiting")
		later = time.time() + long_sheets.SILENT_SECONDS["waiting"] + 1
		with patch.object(long_sheets.time, "time", return_value=later):
			stopped = long_sheet_state()
		self.assertEqual(stopped["state"], "failed")
		self.assertIn("did not start on this sheet", stopped["message"])
		self.assertEqual(check_sheet(self.family.name, url)["state"], "done")

	def test_a_long_sheet_that_breaks_says_that_it_stopped(self):
		url = self._long()
		with patch.object(product_import, "_one_product", side_effect=RuntimeError("broken")):
			checked = check_sheet(self.family.name, url)
		self.assertEqual(checked["state"], "failed")
		self.assertEqual(
			checked["message"], "The check stopped before the end. Nothing was saved. Check the sheet again."
		)
		with patch.object(product_import, "_one_product", side_effect=RuntimeError("broken")):
			saved = import_sheet(self.family.name, url)
		self.assertIn("The import stopped before the end.", saved["message"])
		self.assertIn("is not added twice", saved["message"])

	def test_a_second_person_finishes_a_long_import_that_broke_half_way(self):
		"""EA-003: the first person's import dies after one product; a colleague has only the sheet."""
		rows = [*self._paint(), self._line(name="Import Primer", model="PR-9", finish="Gloss")]
		other = make_user("pi.second@example.com", "PIM Editor")

		def dies(done, total):
			raise RuntimeError("the server was restarted")

		frappe.set_user(self.editor.name)
		self.addCleanup(frappe.set_user, "Administrator")
		with self.assertRaises(RuntimeError):
			product_import._run(self.family.name, rows, save=True, each=dies)
		self.assertTrue(frappe.db.exists("PIM Product Model", PRODUCT))
		self.assertFalse(frappe.db.exists("PIM Product Model", {"product_name": "Import Primer"}))

		# The check tells the colleague what is there already and what is still to come.
		checked = self._run(rows, save=False, user=other)
		self.assertTrue(checked["ok"], checked)
		self.assertEqual([bool(row["existing"]) for row in checked["products"]], [True, False])
		self.assertIn("already", checked["products"][0]["lines"][0]["message"])
		finished = self._run(rows, save=True, user=other)
		self.assertTrue(finished["ok"], finished)
		self.assertEqual((finished["counts"]["new_products"], finished["counts"]["items"]), (1, 0))
		self.assertEqual(frappe.db.count("PIM Product Model", {"product_name": "Import Matt Paint"}), 1)
		self.assertEqual(frappe.db.count("PIM Product Model", {"product_name": "Import Primer"}), 1)
		paint = frappe.db.get_value("PIM Product Model", PRODUCT)
		self.assertEqual(frappe.db.count("PIM SKU", {"product_model": paint}), 3)
