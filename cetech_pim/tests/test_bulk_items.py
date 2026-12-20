# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Many items of one product in one table, and listings for all its offers in one step.

The example is a paint in two volumes and two colours. Every record is made
under the signed-in person's own rights, and a line that breaks a rule is left
out with its reason while the others are saved.
"""

import frappe

from cetech_pim.services.bulk_items import (
	MAX_ROWS,
	create_items,
	create_listings,
	read_item_table,
)
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	ensure_measured_uom,
	ensure_uom,
	make_attribute,
	make_family,
	make_group,
	make_instance,
	make_item,
	make_listing,
	make_model,
	make_offer,
	make_option,
	make_sku,
	make_surface,
	make_system,
	make_user,
)


def _counter():
	return int(frappe.db.sql("select `current` from `tabSeries` where `name` = 'CETECH-PIM-SKU-CODE'")[0][0])


class TestBulkItems(PIMTestCase):
	def setUp(self):
		super().setUp()
		from cetech_pim.services.sku_codes import ensure_code_counter

		ensure_code_counter()
		self.litre = ensure_measured_uom("BI Litre", "Volume")
		self.gallon = ensure_measured_uom("BI Gallon", "Volume")
		group = make_group("bi_group", "Bulk items")
		self.volume = make_attribute(
			"bi_volume", "Volume", group.name, "Measurement", allowed_units=[{"uom": self.litre}]
		)
		self.colour = make_attribute("bi_colour", "Colour", group.name, "Select")
		self.finish = make_attribute("bi_finish", "Finish", group.name, "Text")
		self.batch = make_attribute("bi_batch_date", "Batch Date", group.name, "Date")
		self.cream = make_option(self.colour.name, "cream", "Cream")
		self.grey = make_option(self.colour.name, "grey", "Grey")
		family = make_family(
			"bi_paint",
			"Bulk paint",
			[
				{"attribute": self.volume.name, "required": 1, "variant_dimension": 1, "sort_order": 10},
				{"attribute": self.colour.name, "required": 1, "variant_dimension": 1, "sort_order": 20},
				{"attribute": self.finish.name, "sort_order": 30},
			],
		)
		self.model = make_model(
			"bi_paint_model",
			"Bulk Paint",
			family.name,
			[{"attribute": self.finish.name, "value_text": "Matt"}],
		)
		self.items = {
			code: make_item(code, stock_uom=ensure_uom("Piece"))
			for code in ("BI-4-CREAM", "BI-4-GREY", "BI-10-CREAM", "BI-10-GREY")
		}
		self.editor = make_user("bi.editor@example.com", "PIM Editor")
		self.reviewer = make_user("bi.reviewer@example.com", "PIM Reviewer")

	def _row(self, item, litres, colour, unit=None):
		return {
			"erp_item": item,
			"values": {
				self.volume.name: {"value": litres, "uom": unit or self.litre},
				self.colour.name: colour.name if colour else "",
			},
		}

	def _as(self, user, fn, *args, **kwargs):
		frappe.set_user(user.name)
		try:
			return fn(*args, **kwargs)
		finally:
			frappe.set_user("Administrator")

	# ---------------------------------------------------------------- what the table is told

	def test_the_table_is_told_what_items_differ_by_and_how_each_is_entered(self):
		info = self._as(self.editor, read_item_table, self.model.name)
		self.assertEqual(info["product_name"], "Bulk Paint")
		self.assertEqual(
			[(d["attribute_name"], d["data_type"], d["in_table"], d["units"]) for d in info["dimensions"]],
			[("Volume", "Measurement", True, [self.litre]), ("Colour", "Select", True, [])],
		)
		self.assertTrue(info["can_create_items"])
		self.assertTrue(info["can_create_offers"])
		self.assertEqual(info["max_rows"], MAX_ROWS)
		seen = self._as(self.reviewer, read_item_table, self.model.name)
		self.assertFalse(seen["can_create_items"])

	def test_a_kind_of_value_the_table_cannot_take_is_said_so(self):
		family = make_family(
			"bi_dated", "Dated goods", [{"attribute": self.batch.name, "variant_dimension": 1}]
		)
		model = make_model("bi_dated_model", "Dated", family.name, [])
		info = read_item_table(model.name)
		self.assertEqual(
			[(d["attribute_name"], d["in_table"]) for d in info["dimensions"]], [("Batch Date", False)]
		)
		outcome = create_items(
			model.name, [{"erp_item": "BI-4-CREAM", "values": {self.batch.name: "2026-11-12"}}]
		)
		self.assertEqual(outcome["failed"], 1)
		self.assertIn("Enter it on the item's SKU form", outcome["rows"][0]["message"])

	# ---------------------------------------------------------------- creating items

	def test_four_items_and_their_offers_from_one_table(self):
		before = _counter()
		rows = [
			self._row("BI-4-CREAM", 4, self.cream),
			self._row("BI-4-GREY", 4, self.grey),
			{"erp_item": "", "values": {}},
			self._row("BI-10-CREAM", 10, self.cream),
			self._row("BI-10-GREY", 10, self.grey),
		]
		outcome = self._as(self.editor, create_items, self.model.name, rows, offer_label="1 bucket")
		self.assertEqual((outcome["created"], outcome["failed"], outcome["skipped"]), (4, 0, 0))
		self.assertEqual(
			[row["variant_label"] for row in outcome["rows"]],
			["4 BI Litre / Cream", "4 BI Litre / Grey", "10 BI Litre / Cream", "10 BI Litre / Grey"],
		)
		codes = [row["sku_code"] for row in outcome["rows"]]
		self.assertEqual(codes, [f"PIM-{before + n:06d}" for n in range(1, 5)])
		self.assertEqual([row["store_sku"] for row in outcome["rows"]], codes)
		first = frappe.get_doc("PIM SKU", outcome["rows"][0]["sku"])
		self.assertEqual(first.owner, self.editor.name)
		self.assertEqual(first.erp_item, "BI-4-CREAM")
		offer = frappe.get_doc("PIM Sellable Offer", outcome["rows"][0]["offer"])
		# The offer's record code is given by the PIM; nobody types it.
		self.assertRegex(offer.name, r"^PIM-OFFER-\d{5}$")
		self.assertEqual((offer.display_label, offer.quantity, offer.sku), ("1 bucket", 1.0, first.name))
		# The Items were only read.
		self.assertEqual(frappe.db.get_value("Item", "BI-4-CREAM", "item_code"), "BI-4-CREAM")
		self.assertEqual(frappe.db.count("Stock Ledger Entry", {"item_code": ["like", "BI-%"]}), 0)

	def test_without_an_offer_label_only_items_are_made(self):
		outcome = self._as(
			self.editor, create_items, self.model.name, [self._row("BI-4-CREAM", 4, self.cream)]
		)
		self.assertEqual(outcome["created"], 1)
		self.assertNotIn("offer", outcome["rows"][0])
		self.assertEqual(frappe.db.count("PIM Sellable Offer", {"sku": outcome["rows"][0]["sku"]}), 0)

	def test_a_line_that_breaks_a_rule_is_left_out_with_its_reason_and_the_rest_are_saved(self):
		before = _counter()
		rows = [
			self._row("BI-4-CREAM", 4, self.cream),
			self._row("BI-NO-SUCH-ITEM", 4, self.grey),
			self._row("BI-4-GREY", 4, self.cream),  # the same volume and colour as the first line
			self._row("BI-10-CREAM", 10, self.cream, unit=self.gallon),  # a unit Volume does not accept
			self._row("BI-10-GREY", 10, self.grey),
			self._row("BI-10-GREY", 10, self.cream),  # the Item the line above has just taken
		]
		outcome = self._as(self.editor, create_items, self.model.name, rows, offer_label="1 bucket")
		self.assertEqual((outcome["created"], outcome["failed"]), (2, 4))
		by_row = {row["row"]: row for row in outcome["rows"]}
		self.assertTrue(by_row[1]["ok"] and by_row[5]["ok"])
		self.assertIn("BI-NO-SUCH-ITEM", by_row[2]["message"])
		self.assertIn("already has", by_row[3]["message"])
		self.assertIn("is not one of these units", by_row[4]["message"])
		# The item is named by its own code and its product, not by a record number.
		self.assertRegex(by_row[6]["message"], r"is already item PIM-\d{6} of the product .+\. Use that item")
		# What failed left nothing behind: no item, no offer, and no gap in the codes.
		self.assertEqual(frappe.db.count("PIM SKU", {"product_model": self.model.name}), 2)
		self.assertEqual(
			frappe.db.count("PIM Sellable Offer", {"sku": ["in", [by_row[1]["sku"], by_row[5]["sku"]]]}), 2
		)
		self.assertEqual(
			[by_row[1]["sku_code"], by_row[5]["sku_code"]], [f"PIM-{before + 1:06d}", f"PIM-{before + 2:06d}"]
		)
		self.assertEqual(_counter(), before + 2)
		# The corrected lines go in on a second try.
		again = self._as(
			self.editor,
			create_items,
			self.model.name,
			[self._row("BI-4-GREY", 4, self.grey), self._row("BI-10-CREAM", 10, self.cream)],
			offer_label="1 bucket",
		)
		self.assertEqual((again["created"], again["failed"]), (2, 0))

	def test_a_value_left_empty_is_saved_as_the_single_form_saves_it(self):
		"""The SKU form accepts an item with a value still missing, and the product then says
		what is missing. The table does the same; it is not stricter than the form."""
		outcome = self._as(self.editor, create_items, self.model.name, [self._row("BI-10-GREY", 10, None)])
		self.assertEqual(outcome["created"], 1)
		self.assertEqual(outcome["rows"][0]["variant_label"], "10 BI Litre")

	def test_an_item_already_linked_elsewhere_is_refused_on_its_line(self):
		other = make_model("bi_other_model", "Other", self.model.product_family, [])
		make_sku(
			other.name,
			"BI-4-CREAM",
			variant_values=[
				{"attribute": self.volume.name, "measurement_value": 4, "measurement_uom": self.litre},
				{"attribute": self.colour.name, "value_option": self.cream.name},
			],
		)
		outcome = self._as(
			self.editor, create_items, self.model.name, [self._row("BI-4-CREAM", 4, self.cream)]
		)
		self.assertEqual(outcome["failed"], 1)
		self.assertRegex(outcome["rows"][0]["message"], r"is already item PIM-\d{6} of the product ")

	def test_only_someone_who_may_add_items_can_use_it(self):
		rows = [self._row("BI-4-CREAM", 4, self.cream)]
		with self.assertRaises(frappe.PermissionError):
			self._as(self.reviewer, create_items, self.model.name, rows)
		self.assertEqual(frappe.db.count("PIM SKU", {"product_model": self.model.name}), 0)
		with self.assertRaises(frappe.ValidationError):
			self._as(self.editor, create_items, self.model.name, [])
		with self.assertRaises(frappe.ValidationError) as caught:
			too_many = [self._row(f"BI-X-{n}", 4, self.cream) for n in range(MAX_ROWS + 1)]
			self._as(self.editor, create_items, self.model.name, too_many)
		self.assertIn(f"at most {MAX_ROWS}", str(caught.exception))
		with self.assertRaises(frappe.ValidationError):
			self._as(self.editor, create_items, "bi_no_such_product", rows)

	def test_rows_may_arrive_as_text_the_way_a_browser_sends_them(self):
		outcome = self._as(
			self.editor,
			create_items,
			self.model.name,
			frappe.as_json([self._row("BI-4-CREAM", 4, self.cream)]),
		)
		self.assertEqual(outcome["created"], 1)

	# ---------------------------------------------------------------- listings for all offers

	def _surface(self, code="bi_surface"):
		system = make_system(f"{code}_system", code)
		instance = make_instance(f"{code}_instance", code, system.name, environment="Staging")
		return make_surface(code, code, instance.name, audiences=["retail"])

	def test_one_step_lists_every_offer_that_is_not_listed_yet(self):
		outcome = self._as(
			self.editor,
			create_items,
			self.model.name,
			[self._row("BI-4-CREAM", 4, self.cream), self._row("BI-4-GREY", 4, self.grey)],
			offer_label="1 bucket",
		)
		box = make_offer("bi-box", outcome["rows"][0]["sku"], "Box of 4", quantity=4, pack_unit="Box")
		off = make_offer("bi-off", outcome["rows"][1]["sku"], "Not sold", quantity=2, enabled=0)
		surface = self._surface()
		already = make_listing(outcome["rows"][0]["offer"], surface.name, audiences=["retail"])

		listed = self._as(self.editor, create_listings, self.model.name, surface.name)
		self.assertEqual((listed["created"], listed["skipped"], listed["failed"]), (2, 1, 0))
		names = frappe.get_all(
			"PIM Listing",
			filters={"product_model": self.model.name},
			fields=["name", "sellable_offer", "locale", "owner"],
		)
		self.assertEqual(
			sorted(row.sellable_offer for row in names),
			sorted([outcome["rows"][0]["offer"], outcome["rows"][1]["offer"], box.name]),
		)
		self.assertNotIn(off.name, [row.sellable_offer for row in names])
		made = [row for row in names if row.name != already.name]
		self.assertTrue(all(row.owner == self.editor.name and row.locale == "en-GH" for row in made))
		audiences = frappe.get_all("PIM Listing Audience", filters={"parent": made[0].name}, pluck="audience")
		self.assertEqual(audiences, ["retail"])
		# Each new listing starts in Draft and goes through review like any other.
		self.assertEqual(frappe.db.get_value("PIM Listing", made[0].name, "editorial_state"), "Draft")

		again = self._as(self.editor, create_listings, self.model.name, surface.name)
		self.assertEqual((again["created"], again["skipped"]), (0, 3))

	def test_one_step_lists_the_offers_in_several_places(self):
		outcome = self._as(
			self.editor,
			create_items,
			self.model.name,
			[self._row("BI-4-CREAM", 4, self.cream), self._row("BI-4-GREY", 4, self.grey)],
			offer_label="1 bucket",
		)
		web = self._surface("bi_web_store")
		counter = self._surface("bi_shop_counter")
		frappe.db.set_value("PIM Sales Surface", counter.name, "surface_name", "Shop counter")
		already = make_listing(outcome["rows"][0]["offer"], counter.name, audiences=["retail"])

		listed = self._as(
			self.editor, create_listings, self.model.name, sales_surfaces=[web.name, counter.name, web.name]
		)
		# Two offers in two places, one of the four was there already. A place named twice counts once.
		self.assertEqual((listed["created"], listed["skipped"], listed["failed"]), (3, 1, 0))
		self.assertEqual([row["row"] for row in listed["rows"]], [1, 2, 3, 4])
		self.assertEqual(
			[row["sales_surface"] for row in listed["rows"]], [web.name, web.name, counter.name, counter.name]
		)
		# With several places, each line says which place it is about.
		self.assertTrue(listed["rows"][2]["label"].endswith("(Shop counter)"))
		self.assertTrue(listed["rows"][2].get("skipped"))
		for surface in (web, counter):
			self.assertEqual(
				frappe.db.count(
					"PIM Listing", {"product_model": self.model.name, "sales_surface": surface.name}
				),
				2,
			)
		made = frappe.get_all(
			"PIM Listing",
			filters={"product_model": self.model.name, "name": ["!=", already.name]},
			fields=["name", "owner", "editorial_state"],
		)
		self.assertTrue(all(row.owner == self.editor.name and row.editorial_state == "Draft" for row in made))
		# The JSON a browser sends is read the same way, and a second run adds nothing.
		again = self._as(
			self.editor,
			create_listings,
			self.model.name,
			sales_surfaces=frappe.as_json([web.name, counter.name]),
		)
		self.assertEqual((again["created"], again["skipped"]), (0, 4))
		with self.assertRaises(frappe.ValidationError) as caught:
			self._as(
				self.editor, create_listings, self.model.name, sales_surfaces=[web.name, "no_such_place"]
			)
		self.assertIn("no_such_place does not exist", str(caught.exception))

	def test_listings_need_offers_a_surface_and_the_right_to_add_them(self):
		surface = self._surface("bi_surface_two")
		with self.assertRaises(frappe.ValidationError) as caught:
			self._as(self.editor, create_listings, self.model.name, surface.name)
		# 0.18.1: a product with no items yet is told so, and what to use.
		self.assertIn("no items yet", str(caught.exception))
		self.assertIn("Add several items", str(caught.exception))
		with self.assertRaises(frappe.ValidationError):
			self._as(self.editor, create_listings, self.model.name, "")
		with self.assertRaises(frappe.PermissionError):
			self._as(self.reviewer, create_listings, self.model.name, surface.name)
