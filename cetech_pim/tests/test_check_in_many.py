# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Photos of many products at once (D48)."""

import json

import frappe

from cetech_pim.services import check_in, check_in_many
from cetech_pim.tests.test_check_in import CheckInCase, reading


class TestManyAtOnce(CheckInCase):
	def setUp(self):
		super().setUp()
		self.switch(1)

	def switch(self, on):
		frappe.db.set_single_value("PIM Settings", "check_in_many", on)

	def row(self, name, **changes):
		return {
			"check_in": name,
			"product_name": "16oz Claw Hammer",
			"product_family": "aiw_family",
		} | changes

	def test_switched_off_the_photo_page_is_as_before_and_nothing_can_be_made(self):
		self.switch(0)
		name, _page = self.taken("item_front")
		self.assertEqual(
			set(check_in.state()), {"reads", "slots", "many", "name", "photos", "read_state", "prompts"}
		)
		self.assertEqual(set(check_in_many.overview()), {"on", "most_files", "most_photos"})
		for work in (check_in_many.rows, lambda: check_in_many.make([self.row(name)])):
			with self.assertRaises(frappe.ValidationError):
				work()
		self.assertEqual(frappe.db.get_value("PIM Check In", name, "check_in_state"), check_in.OPEN)

	def test_it_starts_switched_off(self):
		self.assertEqual(frappe.get_meta("PIM Settings").get_field("check_in_many").default, "0")

	def test_switched_on_the_photo_page_offers_it(self):
		self.as_user(self.editor)
		self.assertTrue(check_in.state()["many_at_once"])
		page = check_in_many.overview()
		self.assertTrue(page["on"])
		self.assertIn("aiw_family", [row["value"] for row in page["families"]])

	def test_only_who_may_add_products_sees_or_makes_anything(self):
		name, _page = self.taken("item_front")
		self.as_user(self.viewer)
		for work in (
			check_in_many.overview,
			check_in_many.rows,
			lambda: check_in_many.make([self.row(name)]),
		):
			with self.assertRaises(frappe.PermissionError):
				work()

	def test_what_was_read_is_shown_to_be_confirmed(self):
		name, _page = self.taken("pack_front", "item_front")
		check_in.keep_reading(name, None, reading(), {})
		(row,) = [row for row in check_in_many.rows()["rows"] if row["name"] == name]
		self.assertEqual((row["product_name"], row["family"]), ("16oz Ingco Claw Hammer", "aiw_family"))
		self.assertEqual((row["manufacturer_model"], row["count"], row["read_state"]), ("HCH0016", 2, "Read"))

	def test_several_are_made_and_one_that_cannot_be_does_not_stop_the_others(self):
		first, _page = self.taken("item_front", "item_more")
		bad, _page = self.taken("item_front")
		last, _page = self.taken("pack_front")
		before = frappe.db.count("PIM Product Model")
		answer = check_in_many.make(
			json.dumps(
				[
					self.row(first),
					self.row(bad, product_family=""),
					self.row(last, product_name="20oz Claw Hammer", manufacturer_model="H20"),
				]
			)
		)
		self.assertEqual([row["check_in"] for row in answer["made"]], [first, last])
		self.assertEqual([row["check_in"] for row in answer["failed"]], [bad])
		self.assertIn("what kind of product", answer["failed"][0]["message"])
		self.assertEqual(frappe.db.count("PIM Product Model"), before + 2)
		self.assertEqual(frappe.db.get_value("PIM Check In", bad, "check_in_state"), check_in.OPEN)
		self.assertEqual(
			frappe.db.get_value("PIM Product Model", answer["made"][1]["product"], "manufacturer_model"),
			"H20",
		)
		pictures = frappe.db.count("PIM Product Media", {"product_model": answer["made"][0]["product"]})
		self.assertEqual(pictures, 2)

	def test_pressing_twice_makes_one_product(self):
		name, _page = self.taken("item_front")
		self.assertEqual(len(check_in_many.make([self.row(name)])["made"]), 1)
		again = check_in_many.make([self.row(name)])
		self.assertEqual(again["made"], [])
		self.assertIn("already belong to a product", again["failed"][0]["message"])

	def test_no_more_than_a_page_at_a_time(self):
		self.as_user(self.editor)
		with self.assertRaises(frappe.ValidationError):
			check_in_many.make([self.row(f"x{index}") for index in range(check_in_many.MOST_ROWS + 1)])
