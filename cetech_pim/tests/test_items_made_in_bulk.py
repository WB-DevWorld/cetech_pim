# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Several items at once, and a sheet of products, without an ERPNext Item on each line.

Since 0.16 the PIM can make the ERPNext Item for a new item saved without one (D14), on the
SKU form. Here the two ways of entering many items do the same: "Add several items" and the
import from a sheet. Both only leave the Item empty on the item they save; the Item is still
made in `services/items.py`, for a PIM Manager, when PIM Settings says so. With the switch
off, and for a PIM Editor, both are exactly as before.
"""

import frappe

from cetech_pim.services import product_import
from cetech_pim.services.bulk_items import create_items, read_item_table
from cetech_pim.services.product_import import import_template
from cetech_pim.services.sku_codes import code_number
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	default_uom,
	ensure_uom,
	leaf_item_group,
	make_attribute,
	make_family,
	make_group,
	make_item,
	make_model,
	make_option,
	make_user,
)

COUNTED = ("Item Price", "Bin", "Stock Ledger Entry", "GL Entry")
HEADINGS = [
	"Product name",
	"Brand",
	"Manufacturer model",
	"Category",
	"Title",
	"Short description",
	"ERPNext Item",
	"Colour",
	"Offer name",
	"Quantity",
	"Pack unit",
]


def _switch(on=1, item_group=None, stock_uom=None):
	frappe.db.set_single_value("PIM Settings", "make_erp_items", on)
	frappe.db.set_single_value("PIM Settings", "new_item_group", item_group)
	frappe.db.set_single_value("PIM Settings", "new_item_stock_uom", stock_uom)


def _person(email, role):
	if frappe.db.exists("User", email):
		return frappe.get_doc("User", email)
	return make_user(email, role)


class TestItemsMadeInBulk(PIMTestCase):
	def setUp(self):
		super().setUp()
		from cetech_pim.services.sku_codes import ensure_code_counter

		ensure_code_counter()
		self.group = leaf_item_group()
		self.uom = default_uom()
		_switch(0)
		self.manager = _person("bulkmade.manager@example.com", "PIM Manager")
		self.editor = _person("bulkmade.editor@example.com", "PIM Editor")
		attr_group = make_group("bulkmade", "Bulk made")
		self.colour = make_attribute("bulkmade_colour", "Colour", attr_group.name, "Select")
		self.cream = make_option(self.colour.name, "bulkmade_cream", "Cream")
		self.grey = make_option(self.colour.name, "bulkmade_grey", "Grey")
		self.family = make_family(
			"bulkmade_paint",
			"Bulk made paint",
			[{"attribute": self.colour.name, "variant_dimension": 1, "sort_order": 1}],
		)
		self.plain_family = make_family("bulkmade_plain", "Bulk made plain", [])
		self.model = make_model("bulkmade_azartex", "Bulkmade Paint", self.family.name)
		make_item("BULKMADE-GREY", stock_uom=ensure_uom("Piece"))

	def tearDown(self):
		frappe.set_user("Administrator")
		_switch(0)
		super().tearDown()

	def _as(self, user, fn, *args, **kwargs):
		frappe.set_user(user.name)
		try:
			return fn(*args, **kwargs)
		finally:
			frappe.set_user("Administrator")

	def _erpnext_default_unit(self, unit):
		"""ERPNext's own default unit differs from the one in PIM Settings, as on staging (22 Dec 2026)."""
		self.addCleanup(frappe.db.set_default, "stock_uom", frappe.db.get_default("stock_uom"))
		frappe.db.set_default("stock_uom", unit)

	def _row(self, item, colour):
		return {"erp_item": item, "values": {self.colour.name: colour.name if colour else ""}}

	def _counts(self):
		return {doctype: frappe.db.count(doctype) for doctype in COUNTED}

	# ---------------------------------------------------------------- Add several items

	def test_the_table_is_told_when_a_line_may_leave_the_item_empty(self):
		self.assertFalse(self._as(self.manager, read_item_table, self.model.name)["may_make_items"])
		_switch(1, self.group, self.uom)
		info = self._as(self.manager, read_item_table, self.model.name)
		self.assertTrue(info["may_make_items"])
		self.assertEqual(info["new_item_stock_uom"], self.uom)
		told = self._as(self.editor, read_item_table, self.model.name)
		self.assertFalse(told["may_make_items"])
		self.assertEqual(told["new_item_stock_uom"], "")

	def test_a_manager_adds_items_without_picking_an_item_and_the_pim_makes_each(self):
		_switch(1, self.group, self.uom)
		self._erpnext_default_unit(ensure_uom("Box"))
		before, items_before = self._counts(), frappe.db.count("Item")
		rows = [self._row("", self.cream), self._row("BULKMADE-GREY", self.grey), self._row("", None)]
		outcome = self._as(self.manager, create_items, self.model.name, rows, offer_label="1 bucket")
		# The third line has neither an Item nor a value: it is an empty line and is left out.
		self.assertEqual((outcome["created"], outcome["failed"]), (2, 0))
		made, picked = outcome["rows"]
		self.assertTrue(made["item_made"])
		self.assertEqual(made["erp_item"], made["sku_code"])
		self.assertEqual(made["label"], made["sku_code"])
		self.assertEqual(made["store_sku"], made["sku_code"])
		self.assertFalse(picked["item_made"])
		self.assertEqual(picked["erp_item"], "BULKMADE-GREY")
		item = frappe.get_doc("Item", made["erp_item"])
		self.assertEqual(item.item_name, "Bulkmade Paint Cream")
		self.assertEqual((item.item_group, item.stock_uom), (self.group, self.uom))
		self.assertFalse(item.valuation_rate or item.standard_rate or item.opening_stock)
		# One Item was made, and no price, stock or ledger record.
		self.assertEqual(frappe.db.count("Item"), items_before + 1)
		self.assertEqual(self._counts(), before)

	def test_a_refused_line_takes_its_item_and_its_code_back(self):
		_switch(1, self.group, self.uom)
		items_before = frappe.db.count("Item")
		rows = [self._row("", self.cream), self._row("", self.cream)]
		outcome = self._as(self.manager, create_items, self.model.name, rows)
		self.assertEqual((outcome["created"], outcome["failed"]), (1, 1))
		refused = outcome["rows"][1]
		self.assertEqual(refused["label"], "Line 2")
		self.assertIn("already has Cream", refused["message"])
		self.assertEqual(frappe.db.count("Item"), items_before + 1)
		# The refused line's code went back with it: the next item gets the very next code.
		again = self._as(self.manager, create_items, self.model.name, [self._row("", self.grey)])
		first, third = outcome["rows"][0]["sku_code"], again["rows"][0]["sku_code"]
		self.assertEqual(code_number(third), code_number(first) + 1)

	def test_an_editor_and_a_site_with_the_switch_off_are_as_before(self):
		rows = [self._row("", self.cream)]
		for user, on in ((self.manager, 0), (self.editor, 1)):
			_switch(on, self.group, self.uom)
			with self.subTest(user=user.name, switch=on):
				items_before = frappe.db.count("Item")
				with self.assertRaises(frappe.ValidationError) as caught:
					self._as(user, create_items, self.model.name, rows)
				self.assertIn("Add at least one line with an ERPNext Item", str(caught.exception))
				self.assertEqual(frappe.db.count("Item"), items_before)
		_switch(1, self.group, self.uom)
		with self.assertRaises(frappe.ValidationError) as caught:
			self._as(self.manager, create_items, self.model.name, [self._row("", None)])
		self.assertIn("leave that box empty and fill the other columns", str(caught.exception))

	# ---------------------------------------------------------------- the sheet

	def _line(self, **cells):
		by_heading = {
			"name": "Product name",
			"model": "Manufacturer model",
			"item": "ERPNext Item",
			"colour": "Colour",
			"offer": "Offer name",
			"quantity": "Quantity",
			"pack": "Pack unit",
		}
		row = [""] * len(HEADINGS)
		for key, value in cells.items():
			row[HEADINGS.index(by_heading[key])] = value
		return row

	def _sheet(self, user, rows, save, family=None):
		return self._as(user, product_import._run, (family or self.family).name, rows, save=save)

	def _paint_sheet(self):
		return [
			HEADINGS,
			self._line(name="Sheetmade Paint", model="none", colour="Cream", offer="1 bucket"),
			self._line(colour="Cream", offer="Box of 4", quantity="4", pack="Box"),
			self._line(colour="Grey", offer="1 bucket"),
		]

	def test_a_sheet_without_item_codes_is_checked_and_imported_for_a_manager(self):
		_switch(1, self.group, self.uom)
		self._erpnext_default_unit(ensure_uom("Box"))
		before, items_before = self._counts(), frappe.db.count("Item")
		checked = self._sheet(self.manager, self._paint_sheet(), save=False)
		self.assertTrue(checked["ok"], checked)
		self.assertEqual((checked["counts"]["items"], checked["counts"]["offers"]), (2, 3))
		# A check makes the Items and then takes them back with everything else. Their codes
		# are given back too, so the report of a check shows none.
		self.assertEqual(frappe.db.count("Item"), items_before)
		made = [line for line in checked["products"][0]["lines"] if line.get("item_made")]
		self.assertEqual([line["item"] for line in made], ["", ""])
		self.assertFalse(frappe.db.exists("PIM Product Model", {"product_name": "Sheetmade Paint"}))

		saved = self._sheet(self.manager, self._paint_sheet(), save=True)
		self.assertTrue(saved["ok"], saved)
		self.assertEqual((saved["counts"]["items"], saved["counts"]["offers"]), (2, 3))
		self.assertEqual(frappe.db.count("Item"), items_before + 2)
		self.assertEqual(self._counts(), before)
		lines = saved["products"][0]["lines"]
		# The second line names no Item and has the first line's values: it is the same item.
		self.assertTrue(lines[0]["item_made"])
		self.assertNotIn("new_item", lines[1])
		self.assertEqual(lines[1]["variant_label"], "Cream")
		self.assertTrue(lines[2]["item_made"])
		product = frappe.db.get_value("PIM Product Model", {"product_name": "Sheetmade Paint"}, "name")
		skus = frappe.get_all(
			"PIM SKU",
			filters={"product_model": product},
			fields=["sku_code", "erp_item", "item_made_by_pim", "variant_label"],
			order_by="creation asc",
		)
		self.assertEqual([sku.variant_label for sku in skus], ["Cream", "Grey"])
		for sku in skus:
			self.assertEqual(sku.erp_item, sku.sku_code)
			self.assertEqual(sku.item_made_by_pim, 1)
			self.assertEqual(frappe.db.get_value("Item", sku.erp_item, "stock_uom"), self.uom)
		self.assertEqual(lines[0]["item"], skus[0].erp_item)

		# The same sheet again adds nothing: each line finds the item the product already has.
		again = self._sheet(self.manager, self._paint_sheet(), save=True)
		self.assertTrue(again["ok"], again)
		self.assertEqual((again["counts"]["items"], again["counts"]["offers"]), (0, 0))
		self.assertEqual(frappe.db.count("Item"), items_before + 2)

	def test_a_product_with_one_item_needs_no_item_code_either(self):
		_switch(1, self.group, self.uom)
		headings = [heading for heading in HEADINGS if heading != "Colour"]
		rows = [
			headings,
			["Sheetmade Hammer", "", "none", "", "", "", "", "1 piece", "", ""],
			["", "", "", "", "", "", "", "Box of 6", "6", "Box"],
		]
		saved = self._sheet(self.manager, rows, save=True, family=self.plain_family)
		self.assertTrue(saved["ok"], saved)
		self.assertEqual((saved["counts"]["items"], saved["counts"]["offers"]), (1, 2))

	def test_a_line_that_cannot_say_which_item_it_means_is_refused(self):
		_switch(1, self.group, self.uom)
		self._sheet(self.manager, self._paint_sheet(), save=True)
		rows = [HEADINGS, self._line(name="Sheetmade Paint", offer="Carton of 10", quantity="10")]
		checked = self._sheet(self.manager, rows, save=False)
		self.assertFalse(checked["ok"])
		self.assertIn("does not say which one", checked["products"][0]["lines"][0]["message"])

	def test_an_editor_s_sheet_and_a_site_with_the_switch_off_still_need_the_item(self):
		for user, on in ((self.manager, 0), (self.editor, 1)):
			_switch(on, self.group, self.uom)
			with self.subTest(user=user.name, switch=on):
				items_before = frappe.db.count("Item")
				checked = self._sheet(user, self._paint_sheet(), save=False)
				self.assertFalse(checked["ok"])
				message = checked["products"][0]["lines"][0]["message"]
				self.assertIn("has no ERPNext Item. Add the Item's code", message)
				self.assertEqual(frappe.db.count("Item"), items_before)

	def test_the_sheet_s_notes_and_example_say_what_applies_to_the_person(self):
		_switch(1, self.group, self.uom)
		for user, words, example in (
			(self.manager, "Leave it empty and the PIM makes the Item", ""),
			(self.editor, "The Item must exist in ERPNext already", "ITEM-CODE-1"),
		):
			with self.subTest(user=user.name):
				template = self._as(user, import_template, self.family.name)
				self.assertIn(words, " ".join(template["notes"]))
				first = dict(zip(template["headings"], template["example_rows"][0], strict=True))
				self.assertEqual(first["ERPNext Item"], example)

	def test_nothing_here_writes_an_item_itself(self):
		"""The Item is made by the item's own save. These two modules never name one to write."""
		import inspect

		from cetech_pim.services import bulk_items

		for module in (bulk_items, product_import):
			source = inspect.getsource(module)
			self.assertNotIn('"doctype": "Item"', source)
			self.assertNotIn('new_doc("Item"', source)
