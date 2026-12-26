# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The same product twice (D73): the look for twins before a product is made from a typed name.

A twin is shown and nothing is made until the person says that theirs is a different product. With
no twin, adding a product is what it always was.
"""

import frappe

from cetech_pim.services import check_in, simple, twins
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	ensure_language,
	make_family,
	make_item,
	make_model,
	make_sku,
	make_user,
)
from cetech_pim.tests.test_check_in import CheckInCase

PRODUCT = "PIM Product Model"
EAN = "5901234123457"
UPC = "036000291452"


class TestTwins(PIMTestCase):
	def setUp(self):
		super().setUp()
		ensure_language("en-GH")
		make_family("tw_tool", "Twin Tool", [])
		make_family("tw_paint", "Twin Paint", [])
		for brand in ("Twinco", "Otherco"):
			if not frappe.db.exists("Brand", brand):
				frappe.get_doc({"doctype": "Brand", "brand": brand}).insert()
		self.editor = make_user("tw.editor@example.test", "PIM Editor").name
		self.viewer = make_user("tw.viewer@example.test", "PIM Viewer").name
		# A login of ERPNext with no part in the PIM.
		self.outsider = make_user("tw.outsider@example.test", "Item Manager").name
		frappe.set_user(self.editor)

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def as_admin(self, work):
		frappe.set_user("Administrator")
		try:
			return work()
		finally:
			frappe.set_user(self.editor)

	# ---- the name

	def test_capitals_spacing_and_punctuation_are_forgiven(self):
		self.assertEqual(twins.plain("Claw-Hammer 16 OZ"), "clawhammer16oz")
		self.assertEqual(twins.plain(" claw hammer, 16oz. "), "clawhammer16oz")
		self.assertEqual(twins.plain("Peinture (blanche) 4L"), twins.plain("peinture blanche 4 l"))
		self.assertNotEqual(twins.plain("Claw Hammer 16oz"), twins.plain("Claw Hammer 20oz"))
		self.assertEqual(twins.plain(None), "")

	def test_the_same_name_in_another_kind_is_shown_and_nothing_is_made(self):
		first = simple.add_product("Claw Hammer 16oz", "tw_tool")
		self.assertEqual(list(first), ["name"])
		before = frappe.db.count(PRODUCT)
		answer = simple.add_product("claw-hammer  16 OZ.", "tw_paint")
		self.assertIsNone(answer["name"])
		self.assertEqual(
			answer["twins"],
			[
				{
					"product": first["name"],
					"item": "",
					"label": "Claw Hammer 16oz",
					"why": "Same name",
					"code": "",
					"kind": "Twin Tool",
				}
			],
		)
		self.assertEqual(frappe.db.count(PRODUCT), before)
		# Once it has a version, the page can name it by its PIM code.
		item = self.as_admin(lambda: make_item("TW-ITEM-HAMMER").name)
		version = self.as_admin(lambda: make_sku(first["name"], item))
		self.assertEqual(
			simple.add_product("CLAW HAMMER 16OZ", "tw_paint")["twins"][0]["code"], version.sku_code
		)

	def test_saying_it_is_different_makes_the_product(self):
		first = simple.add_product("Claw Hammer 16oz", "tw_tool")["name"]
		before = frappe.db.count(PRODUCT)
		for no in (None, 0, "0", ""):
			self.assertIsNone(simple.add_product("Claw hammer 16 oz", "tw_paint", different=no)["name"])
		self.assertEqual(frappe.db.count(PRODUCT), before)
		made = simple.add_product("Claw hammer 16 oz", "tw_paint", different=1)
		self.assertEqual(list(made), ["name"])
		self.assertNotEqual(made["name"], first)
		self.assertEqual(frappe.db.count(PRODUCT), before + 1)
		self.assertEqual(
			frappe.db.get_value(PRODUCT, made["name"], ["product_name", "product_family", "editorial_state"]),
			("Claw hammer 16 oz", "tw_paint", "Draft"),
		)

	def test_with_no_twin_adding_is_what_it_always_was(self):
		simple.add_product("Claw Hammer 16oz", "tw_tool")
		before = frappe.db.count(PRODUCT)
		for name in ("Claw Hammer 20oz", "Claw Hammer", "Hammer 16oz Claw", "Sledge Hammer 16oz"):
			answer = simple.add_product(name, "tw_tool")
			self.assertEqual(list(answer), ["name"], name)
			self.assertTrue(answer["name"])
		self.assertEqual(frappe.db.count(PRODUCT), before + 4)

	def test_the_very_same_name_in_the_same_kind_is_shown_and_stays_refused(self):
		first = simple.add_product("Claw Hammer 16oz", "tw_tool")["name"]
		answer = simple.add_product("Claw Hammer 16oz", "tw_tool")
		self.assertEqual([row["product"] for row in answer["twins"]], [first])
		# The catalogue's own rule still holds for someone who says it is different.
		with self.assertRaises(frappe.ValidationError):
			simple.add_product("Claw Hammer 16oz", "tw_tool", different=1)

	def test_a_name_too_short_to_say_anything_finds_nothing(self):
		self.as_admin(lambda: make_model("tw_short", "A1", "tw_tool"))
		self.assertEqual(twins.twins("a-1"), [])
		self.assertEqual(twins.twins(""), [])

	def test_every_product_is_looked_at_not_only_a_first_page(self):
		oldest = simple.add_product("Twin Oldest Bolt M8", "tw_tool")["name"]
		for number in range(30):
			self.as_admin(lambda: make_model(f"tw_many_{number}", f"Twin filler {number}", "tw_tool"))
		answer = simple.add_product("twin oldest bolt m8", "tw_paint")
		self.assertEqual([row["product"] for row in answer["twins"]], [oldest])

	def test_at_most_five_are_shown(self):
		for number, name in enumerate(
			("Twin Bolt", "Twin-Bolt", "Twin.Bolt", "Twin/Bolt", "Twin_Bolt", "Twin, Bolt", "Twin+Bolt")
		):
			self.as_admin(lambda: make_model(f"tw_bolt_{number}", name, "tw_tool"))
		rows = twins.twins("twin bolt")
		self.assertEqual(len(rows), 5)
		self.assertEqual(rows[0]["label"], "Twin Bolt")

	# ---- the barcode

	def test_the_same_barcode_on_a_stock_item_names_its_product(self):
		item = self.as_admin(lambda: make_item("TW-ITEM-EAN", barcodes=[{"barcode": EAN}]).name)
		first = simple.add_product("Twin tape measure", "tw_tool")["name"]
		version = self.as_admin(lambda: make_sku(first, item))
		answer = simple.add_product("Quite another name", "tw_paint", barcode=EAN)
		self.assertIsNone(answer["name"])
		self.assertEqual(
			[(row["product"], row["why"], row["code"]) for row in answer["twins"]],
			[(first, "Same barcode", version.sku_code)],
		)
		# Written with spaces or dashes, it is the same barcode.
		self.assertEqual(twins.twins(barcode="590 1234-123457")[0]["product"], first)
		self.assertEqual(twins.twins("Quite another name", barcode="4006381333931"), [])
		self.assertEqual(twins.twins(barcode="123"), [])

	def test_the_same_barcode_on_a_stock_item_the_pim_does_not_have(self):
		self.as_admin(
			lambda: make_item("TW-ITEM-UPC", item_name="Twin loose item", barcodes=[{"barcode": UPC}])
		)
		# UPC-A is an EAN-13 that starts with 0: both ways of writing it find the item.
		for written in (UPC, "0" + UPC):
			rows = twins.twins("Anything", barcode=written)
			self.assertEqual(
				[(row["product"], row["item"], row["label"], row["why"]) for row in rows],
				[("", "TW-ITEM-UPC", "Twin loose item", "Same barcode")],
			)

	def test_the_same_barcode_on_the_pack_of_a_product_started_from_photos(self):
		first = simple.add_product("Twin photographed lamp", "tw_tool")["name"]
		self.as_admin(
			lambda: frappe.get_doc(
				{"doctype": "PIM Check In", "pack_barcode": EAN, "product_model": first}
			).db_insert()
		)
		rows = twins.twins("Another lamp", barcode=EAN)
		self.assertEqual([(row["product"], row["why"]) for row in rows], [(first, "Same barcode")])

	# ---- brand and model number

	def test_the_same_brand_with_the_same_model_number(self):
		first = simple.add_product("Twinco drill", "tw_tool", brand="Twinco", manufacturer_model="HCH-0016")
		# What the caller knew of the goods went on the product.
		self.assertEqual(
			frappe.db.get_value(PRODUCT, first["name"], ["brand", "manufacturer_model"]),
			("Twinco", "HCH-0016"),
		)
		answer = simple.add_product(
			"Cordless drill, blue", "tw_paint", brand="Twinco", manufacturer_model="hch 0016"
		)
		self.assertIsNone(answer["name"])
		self.assertEqual(
			[(row["product"], row["why"]) for row in answer["twins"]],
			[(first["name"], "Same brand and model number")],
		)
		# Another brand's model number, another model of the brand, or no brand at all: not a twin.
		self.assertEqual(twins.twins("Cordless drill", "Otherco", "HCH-0016"), [])
		self.assertEqual(twins.twins("Cordless drill", "Twinco", "HCH-0017"), [])
		self.assertEqual(twins.twins("Cordless drill", None, "HCH-0016"), [])
		made = simple.add_product(
			"Cordless drill, blue", "tw_paint", different=1, brand="Twinco", manufacturer_model="hch 0016"
		)
		self.assertTrue(made["name"])

	def test_the_surest_reason_comes_first_and_a_product_is_shown_once(self):
		item = self.as_admin(lambda: make_item("TW-ITEM-SURE", barcodes=[{"barcode": EAN}]).name)
		by_barcode = simple.add_product("Twin sure saw", "tw_tool", brand="Twinco", manufacturer_model="S-1")[
			"name"
		]
		self.as_admin(lambda: make_sku(by_barcode, item))
		by_model = simple.add_product(
			"Twin model saw", "tw_tool", different=1, brand="Twinco", manufacturer_model="S-2"
		)["name"]
		by_name = simple.add_product("Twin name saw", "tw_tool")["name"]
		rows = twins.twins("twin NAME saw", "Twinco", "s2", EAN)
		self.assertEqual(
			[(row["product"], row["why"]) for row in rows],
			[
				(by_barcode, "Same barcode"),
				(by_model, "Same brand and model number"),
				(by_name, "Same name"),
			],
		)
		# The same product for two reasons is shown once, with the surer one.
		rows = twins.twins("Twin sure saw", "Twinco", "S-1", EAN)
		self.assertEqual([(row["product"], row["why"]) for row in rows], [(by_barcode, "Same barcode")])

	# ---- many at once, for the check of a sheet

	def test_a_sheet_s_new_products_are_compared_with_what_is_there_and_with_each_other(self):
		hammer = simple.add_product("Claw Hammer 16oz", "tw_tool")["name"]
		drill = simple.add_product(
			"Cordless drill", "tw_tool", brand="Twinco", manufacturer_model="HCH-0016"
		)["name"]
		found = twins.among(
			[
				{"line": 2, "product_name": "claw-hammer 16 OZ", "brand": "", "manufacturer_model": ""},
				{
					"line": 3,
					"product_name": "Blue drill",
					"brand": "twinco",
					"manufacturer_model": "hch 0016",
				},
				{"line": 5, "product_name": "Spirit level", "brand": "Twinco", "manufacturer_model": ""},
				{"line": 6, "product_name": "Claw hammer, 16oz", "brand": None, "manufacturer_model": None},
				{"line": 7, "product_name": "Blue-Drill", "brand": "Twinco", "manufacturer_model": "HCH0016"},
			]
		)
		# A row without a twin is left out.
		self.assertEqual(sorted(found), [2, 3, 6, 7])
		self.assertEqual(
			found[2],
			[
				{
					"product": hammer,
					"item": "",
					"line": None,
					"label": "Claw Hammer 16oz",
					"why": "Same name",
					"code": "",
					"kind": "Twin Tool",
				}
			],
		)

		def short(line):
			return [(twin["product"], twin["line"], twin["why"]) for twin in found[line]]

		self.assertEqual(short(3), [(drill, None, "Same brand and model number")])
		# What the PIM has comes first, then the row above in the same sheet.
		self.assertEqual(short(6), [(hammer, None, "Same name"), ("", 2, "Same name")])
		# The row above has the same name too: it is shown once, with the surer reason.
		self.assertEqual(
			short(7),
			[(drill, None, "Same brand and model number"), ("", 3, "Same brand and model number")],
		)
		self.assertEqual(found[7][1]["label"], "Blue drill")

	def test_in_a_sheet_too_a_short_name_says_nothing_and_five_are_enough(self):
		simple.add_product("A-B", "tw_tool")
		for name in (
			"Twin cap saw",
			"Twin-cap saw",
			"Twin cap-saw",
			"Twin capsaw",
			"Twin. Cap. Saw",
			"T win cap saw",
		):
			simple.add_product(name, "tw_tool", different=1)
		found = twins.among(
			[
				{"line": 2, "product_name": "AB", "brand": "", "manufacturer_model": ""},
				{"line": 3, "product_name": "twin cap saw!", "brand": "", "manufacturer_model": ""},
				# A model number of one sign says too little, as on the page.
				{"line": 4, "product_name": "Twin plane", "brand": "Twinco", "manufacturer_model": "7"},
				{"line": 5, "product_name": "Twin chisel", "brand": "Twinco", "manufacturer_model": "7"},
			]
		)
		self.assertEqual(list(found), [3])
		self.assertEqual(len(found[3]), twins.MOST)
		self.assertEqual({twin["why"] for twin in found[3]}, {"Same name"})

	def test_the_look_over_a_sheet_reads_only_what_the_person_may_open_and_writes_nothing(self):
		first = simple.add_product("Claw Hammer 16oz", "tw_tool")["name"]
		before = (frappe.db.count(PRODUCT), frappe.db.get_value(PRODUCT, first, "modified"))
		rows = [{"line": 2, "product_name": "claw hammer 16oz", "brand": "", "manufacturer_model": ""}]
		self.assertEqual([twin["product"] for twin in twins.among(rows)[2]], [first])
		self.assertEqual((frappe.db.count(PRODUCT), frappe.db.get_value(PRODUCT, first, "modified")), before)
		# Somebody who may open no product at all is told nothing about them.
		frappe.set_user(self.outsider)
		with self.assertRaises(frappe.PermissionError):
			twins.among(rows)

	# ---- who

	def test_someone_who_may_not_add_products_is_refused_before_the_look(self):
		simple.add_product("Claw Hammer 16oz", "tw_tool")
		frappe.set_user(self.viewer)
		with self.assertRaises(frappe.PermissionError):
			simple.add_product("claw hammer 16oz", "tw_paint")

	def test_the_look_writes_nothing(self):
		first = simple.add_product("Claw Hammer 16oz", "tw_tool")["name"]
		before = (frappe.db.count(PRODUCT), frappe.db.get_value(PRODUCT, first, "modified"))
		simple.add_product("claw hammer 16oz", "tw_paint")
		twins.twins("claw hammer 16oz", "Twinco", "X-1", EAN)
		self.assertEqual((frappe.db.count(PRODUCT), frappe.db.get_value(PRODUCT, first, "modified")), before)


class TestTwinsAndPhotos(CheckInCase):
	def test_the_page_of_the_photos_keeps_its_own_look_and_is_not_held_up(self):
		self.switch_on(enabled=0)
		other = make_family("tw_photo_other", "Twin photo other", []).name
		self.as_user(self.editor)
		first = simple.add_product("Twin photo hammer", self.family.name)["name"]
		name, _page = self.taken("pack_front")
		# Its list beside the form shows what looks the same, as before.
		self.assertIn(first, [row["product"] for row in check_in.same("Twin photo hammer")])
		made = check_in.make_product(name, "twin photo-hammer", other)
		self.assertTrue(made["name"])
		self.assertNotEqual(made["name"], first)
