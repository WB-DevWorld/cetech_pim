# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The barcode, size and weight taken with the photos of a check-in (D57)."""

import json

import frappe

from cetech_pim.services import check_in, check_in_measures, items, pack_sizes, simple
from cetech_pim.tests.factories import (
	default_uom,
	ensure_measured_uom,
	leaf_item_group,
	make_item,
)
from cetech_pim.tests.test_check_in import BARCODE, CheckInCase, reading

UPC = "042100005264"
SIZES = {"sizes": ["30", "12.5", "5"], "size_unit": "Centimeter", "weight": "0.6", "weight_unit": "Kg"}


def switch(field, on=1):
	frappe.db.set_single_value("PIM Settings", field, on)


class TestMeasuresAtCheckIn(CheckInCase):
	def setUp(self):
		super().setUp()
		ensure_measured_uom("Centimeter", "Length")
		ensure_measured_uom("Kg", "Mass")
		switch("measure_at_check_in")

	def make(self, name):
		return check_in.make_product(name, "Claw hammer cim", "aiw_family")["name"]

	def sold(self, product):
		person = frappe.session.user
		frappe.set_user("Administrator")
		item = make_item("CIM-ITEM").name
		frappe.set_user(person)
		simple.add_versions(product, json.dumps([{"values": {}, "erp_item": item}]))
		simple.add_pack(product, "Box of 6", 6)
		return pack_sizes.read(product)

	def test_nothing_changes_while_the_switches_are_off(self):
		switch("measure_at_check_in", 0)
		name, page = self.taken("pack_front")
		self.assertNotIn("measures", page)
		self.assertNotIn("measures", check_in.state())
		for call in (
			lambda: check_in_measures.save_barcode(name, BARCODE),
			lambda: check_in_measures.save_sizes(name, json.dumps(SIZES)),
			lambda: check_in_measures.look_up(BARCODE),
		):
			self.assertRaises(frappe.ValidationError, call)
		product = self.make(name)
		self.assertNotIn("item_barcode", simple.product(product))
		self.assertNotIn("waiting", json.dumps(self.sold(product), default=str))

	def test_a_barcode_is_checked_and_finds_goods_before_any_photo(self):
		self.as_user(self.editor)
		before = frappe.db.count("PIM Check In")
		for wrong in ("4006381333932", "12345", "ABC-1234"):
			self.assertRaises(frappe.ValidationError, check_in_measures.look_up, wrong)
		self.assertEqual(check_in_measures.look_up(" 4006381-333931 "), {"barcode": BARCODE, "same": []})
		frappe.set_user("Administrator")
		item = make_item("CIM-KNOWN")
		# ERPNext holds the 13 digits; the American pack shows the 12.
		item.append("barcodes", {"barcode": "0" + UPC})
		item.save()
		self.as_user(self.editor)
		found = check_in_measures.look_up(UPC)["same"]
		self.assertEqual([row["item"] for row in found], [item.name])
		self.assertEqual(frappe.db.count("PIM Check In"), before)

	def test_what_a_person_gave_comes_before_what_the_ai_read(self):
		name, _page = self.taken("pack_front", "pack_label")
		check_in_measures.save_barcode(name, UPC)
		page, _stand_in = self.read(name, reading())
		self.assertEqual(page["read"]["barcode"], BARCODE)
		self.assertEqual(page["measures"]["barcode"], UPC)
		product = self.make(name)
		notes = frappe.get_all("PIM Product Evidence", {"product_model": product}, pluck="text")
		self.assertTrue(any(f"Barcode: {UPC}" in (text or "") for text in notes), notes)

	def test_the_size_waits_for_the_pack_and_names_who_measured(self):
		name, _page = self.taken("pack_front")
		self.assertRaises(
			frappe.ValidationError, check_in_measures.save_sizes, name, json.dumps({"sizes": ["3", "", ""]})
		)
		page = check_in_measures.save_sizes(name, json.dumps(SIZES))
		self.assertEqual(page["measures"]["sizes"], [30, 12.5, 5])
		self.assertIn("Measured by", page["measures"]["measured"])
		product = self.make(name)
		packs = self.sold(product)
		single, box = packs["rows"]
		self.assertEqual(single["waiting"]["weight"], 0.6)
		self.assertNotIn("waiting", box)
		self.assertFalse(frappe.db.exists("PIM Offer Logistics", single["offer"]))

		self.as_user(self.manager)
		pack_sizes.save(product, single["offer"], json.dumps({**SIZES, "source": "Measured"}))
		held = frappe.get_doc("PIM Offer Logistics", single["offer"])
		self.assertEqual(held.measured_by, self.editor.name)
		self.assertNotIn("waiting", pack_sizes.read(product)["rows"][0])
		# Another figure is this person's own.
		pack_sizes.save(
			product, single["offer"], json.dumps({**SIZES, "weight": "0.7", "source": "Measured"})
		)
		held.reload()
		self.assertEqual(held.measured_by, self.manager.name)

	def test_empty_boxes_take_the_size_away(self):
		name, _page = self.taken("pack_front")
		check_in_measures.save_sizes(name, json.dumps(SIZES))
		page = check_in_measures.save_sizes(name, json.dumps({"sizes": ["", "", ""], "weight": ""}))
		self.assertEqual((page["measures"]["weight"], page["measures"]["measured"]), (None, ""))

	def test_a_finished_check_in_is_not_changed(self):
		name, _page = self.taken("pack_front")
		self.make(name)
		self.assertRaises(frappe.ValidationError, check_in_measures.save_barcode, name, BARCODE)
		self.as_user(self.viewer)
		self.assertRaises(frappe.PermissionError, check_in_measures.look_up, BARCODE)


class TestBarcodeOnNewItems(CheckInCase):
	def setUp(self):
		super().setUp()
		for field, value in (
			("make_erp_items", 1),
			("editors_make_erp_items", 1),
			("new_item_group", leaf_item_group()),
			("new_item_stock_uom", default_uom()),
			("barcode_on_new_items", 1),
			("measure_at_check_in", 1),
		):
			switch(field, value)
		name, _page = self.taken("pack_front")
		check_in_measures.save_barcode(name, BARCODE)
		self.product = check_in.make_product(name, "Claw hammer cib", "aiw_family")["name"]

	def add(self, barcode):
		return simple.add_versions(self.product, json.dumps([{"values": {}, "barcode": barcode}]))

	def test_the_new_item_gets_the_barcode(self):
		self.assertEqual(simple.product(self.product)["item_barcode"], {"from_check_in": BARCODE})
		answer = self.add(BARCODE)
		self.assertEqual(answer["failed"], [])
		item = frappe.get_doc("Item", answer["product"]["versions"][0]["item"])
		self.assertEqual(
			[(row.barcode, row.barcode_type, row.uom) for row in item.barcodes],
			[(BARCODE, "EAN-13", item.stock_uom)],
		)

	def test_no_barcode_is_no_barcode(self):
		answer = self.add("")
		self.assertEqual(answer["failed"], [])
		self.assertFalse(
			frappe.db.exists("Item Barcode", {"parent": answer["product"]["versions"][0]["item"]})
		)

	def test_a_barcode_of_another_item_is_refused_and_nothing_is_left(self):
		frappe.set_user("Administrator")
		other = make_item("CIB-OTHER")
		other.append("barcodes", {"barcode": BARCODE})
		other.save()
		self.as_user(self.editor)
		before = frappe.db.count("Item")
		answer = self.add(BARCODE)
		self.assertEqual(answer["added"], 0)
		self.assertIn("CIB-OTHER", answer["failed"][0]["message"])
		self.assertEqual(frappe.db.count("Item"), before)
		self.assertEqual(self.add("4006381333932")["added"], 0)

	def test_switched_off_the_page_does_not_ask_and_the_item_gets_none(self):
		switch("barcode_on_new_items", 0)
		self.assertNotIn("item_barcode", simple.product(self.product))
		self.assertEqual(self.add(BARCODE)["added"], 0)
		self.assertEqual(self.add("")["added"], 1)
		self.assertFalse(items.settings().barcodes)
