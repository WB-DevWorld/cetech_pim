# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Draft products from the Items ERPNext already has, as the people who start them."""

import json

import frappe

from cetech_pim.services import from_items, items, simple
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	ensure_language,
	ensure_uom,
	make_attribute,
	make_family,
	make_group,
	make_item,
	make_option,
	make_user,
)
from cetech_pim.tests.test_company_skus import company
from cetech_pim.tests.test_erp_items_016 import _owner_field


class TestFromItems(PIMTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		# A new field is a change of the table, which commits: before any record of a test is there.
		_owner_field()

	def setUp(self):
		super().setUp()
		ensure_language("en-GH")
		group = make_group("fi_group", "From items")
		make_attribute("fi_colour", "Colour", group.name, "Select")
		self.red = make_option("fi_colour", "red", "Red").name
		self.blue = make_option("fi_colour", "blue", "Blue").name
		self.plain = make_family("fi_tool", "From Item Tool", []).name
		self.paint = make_family(
			"fi_paint", "From Item Paint", [{"attribute": "fi_colour", "required": 1, "variant_dimension": 1}]
		).name
		if not frappe.db.exists("Brand", "FI Brand"):
			frappe.get_doc({"doctype": "Brand", "brand": "FI Brand"}).insert()
		self.item = make_item(
			"FI-HAMMER",
			item_name="FI claw hammer",
			brand="FI Brand",
			image="https://shop.example.com/hammer.jpg",
			description="<p>Steel head, wooden handle.</p>",
		)
		if not frappe.db.exists("Item Attribute", "Color"):
			frappe.get_doc(
				{
					"doctype": "Item Attribute",
					"attribute_name": "Color",
					"item_attribute_values": [
						{"attribute_value": value, "abbr": value[:3].upper()}
						for value in ("Red", "Blue", "Mauve")
					],
				}
			).insert()
		self.template = make_item(
			"FI-PAINT",
			item_name="FI gloss paint",
			has_variants=1,
			variant_based_on="Item Attribute",
			attributes=[{"attribute": "Color"}],
		)
		for value in ("Red", "Blue"):
			self.variant(value)
		self.editor = make_user("fi.editor@example.com", "PIM Editor").name
		self.viewer = make_user("fi.viewer@example.com", "PIM Viewer").name

	def variant(self, value):
		return make_item(
			f"FI-PAINT-{value}",
			item_name=f"FI gloss paint {value}",
			variant_of="FI-PAINT",
			attributes=[{"attribute": "Color", "attribute_value": value}],
		)

	def codes(self, **kwargs):
		return {row["code"]: row for row in from_items.waiting(search="FI-", **kwargs)["rows"]}

	def make(self, codes, family):
		return from_items.make(json.dumps(codes), family)

	def test_an_item_becomes_a_draft_with_what_erpnext_knows(self):
		before = frappe.db.get_value("Item", "FI-HAMMER", "modified")
		frappe.set_user(self.editor)
		self.assertIn("FI-HAMMER", self.codes())
		result = self.make(["FI-HAMMER"], self.plain)
		self.assertEqual(result["failed"], [])
		made = result["made"][0]
		self.assertTrue(made["picture"])
		page = simple.product(made["name"])
		self.assertEqual(page["product_name"], "FI claw hammer")
		self.assertEqual(page["brand"], "FI Brand")
		self.assertEqual(page["stage"]["key"], "draft")
		self.assertEqual([row["item"] for row in page["versions"]], ["FI-HAMMER"])
		self.assertEqual(len(page["versions"][0]["sold_as"]), 1)
		self.assertEqual(page["pictures"][0]["url"], "https://shop.example.com/hammer.jpg")
		self.assertTrue(page["pictures"][0]["is_main"])
		self.assertNotIn("FI-HAMMER", self.codes())
		frappe.set_user("Administrator")
		self.assertIn(
			"wooden handle",
			frappe.db.get_value("PIM Product Evidence", {"product_model": made["name"]}, "text"),
		)
		self.assertEqual(frappe.db.get_value("Item", "FI-HAMMER", "modified"), before)

	def test_a_template_becomes_one_product_with_its_versions(self):
		frappe.set_user(self.editor)
		self.assertEqual(self.codes()["FI-PAINT"]["versions"], 2)
		result = self.make(["FI-PAINT"], self.paint)
		self.assertEqual(result["failed"], [])
		page = simple.product(result["made"][0]["name"])
		self.assertEqual(sorted(row["label"] for row in page["versions"]), ["Blue", "Red"])
		# A version ERPNext gets later joins the product the others are on.
		frappe.set_user("Administrator")
		make_option("fi_colour", "mauve", "Mauve")
		self.variant("Mauve")
		frappe.set_user(self.editor)
		self.assertEqual(self.codes()["FI-PAINT"]["versions"], 1)
		again = self.make(["FI-PAINT"], self.paint)
		self.assertEqual(again["made"][0]["name"], result["made"][0]["name"])
		self.assertEqual(len(simple.product(again["made"][0]["name"])["versions"]), 3)

	def test_what_does_not_fit_is_said_and_leaves_nothing_behind(self):
		self.variant("Mauve")
		frappe.set_user(self.editor)
		before = frappe.db.count("PIM Product Model")
		wrong_kind = self.make(["FI-PAINT", "FI-HAMMER"], self.plain)
		self.assertEqual([row["product_name"] for row in wrong_kind["made"]], ["FI claw hammer"])
		self.assertIn("3 versions", wrong_kind["failed"][0]["message"])
		no_choice = self.make(["FI-PAINT"], self.paint)
		self.assertEqual(no_choice["made"], [])
		self.assertIn("Mauve", no_choice["failed"][0]["message"])
		self.assertEqual(frappe.db.count("PIM Product Model"), before + 1)
		twice = self.make(["FI-HAMMER"], self.plain)
		self.assertIn("already in the PIM", twice["failed"][0]["message"])

	def test_a_disabled_item_is_not_offered(self):
		frappe.db.set_value("Item", "FI-HAMMER", "disabled", 1)
		frappe.set_user(self.editor)
		self.assertNotIn("FI-HAMMER", self.codes())
		self.assertEqual(self.make(["FI-HAMMER"], self.plain)["made"], [])

	def test_a_login_kept_to_one_company_is_offered_what_it_may_bring_in(self):
		"""The product takes its owner from the Item, so the list asks what the last press would refuse."""
		ours, theirs = company("From Items One", "FIO"), company("From Items Two", "FIT")
		frappe.db.set_value("Item", "FI-HAMMER", items.OWNER_FIELD, theirs)
		frappe.db.set_value("Item", "FI-PAINT-Red", items.OWNER_FIELD, ours)
		group = frappe.db.get_value("Item", "FI-HAMMER", "item_group")
		frappe.set_user(self.editor)
		everything = {row["name"]: row["items"] for row in from_items.groups()}[group]
		self.assertEqual(from_items.waiting(search="FI-HAMMER")["others"], 0)

		frappe.set_user("Administrator")
		frappe.get_doc(
			{"doctype": "User Permission", "user": self.editor, "allow": "Company", "for_value": ours}
		).insert()
		self.addCleanup(frappe.cache.hdel, "user_permissions", self.editor)
		frappe.set_user(self.editor)
		self.assertEqual(set(self.codes()), {"FI-PAINT"}, "their own goods, and goods without an owner")
		hammer = from_items.waiting(search="FI-HAMMER")
		self.assertEqual((hammer["rows"], hammer["others"]), ([], 1), "the page says that it is there")
		self.assertEqual({row["name"]: row["items"] for row in from_items.groups()}[group], everything - 1)
		# A list that stood open since before: the press says why, in words.
		late = self.make(["FI-HAMMER"], self.plain)
		self.assertEqual(late["made"], [])
		self.assertIn(theirs, late["failed"][0]["message"])

	def test_a_refusal_without_words_gets_some(self):
		self.assertIn("Your login may not do this", simple._plain(frappe.PermissionError()))
		self.assertEqual(simple._plain(frappe.PermissionError("<b>Not</b> yours")), "Not yours")

	def test_a_viewer_may_not(self):
		frappe.set_user(self.viewer)
		for ask in (
			from_items.waiting,
			from_items.groups,
			lambda: self.make(["FI-HAMMER"], self.plain),
		):
			self.assertRaises(frappe.PermissionError, ask)

	def test_the_group_suggests_the_kind_when_only_one_kind_uses_it(self):
		group = frappe.db.get_value("Item", "FI-HAMMER", "item_group")
		frappe.db.set_value("PIM Product Family", {"erp_item_group": group}, "erp_item_group", None)
		frappe.db.set_value("PIM Product Family", self.plain, "erp_item_group", group)
		frappe.set_user(self.editor)
		found = {row["name"]: row for row in from_items.groups()}[group]
		self.assertEqual(found["family"], self.plain)
		self.assertGreaterEqual(found["items"], 3)
		self.assertIn("FI-HAMMER", self.codes(item_group=group))
		self.assertNotIn("FI-HAMMER", self.codes(item_group="No such group"))

	def test_a_measured_version_is_read_with_its_unit(self):
		litre = ensure_uom("Litre")
		dimension = frappe._dict(attribute="none", attribute_name="Volume", data_type="Measurement")
		self.assertEqual(
			from_items._as_pim_value(dimension, "Volume", "4 Litre"), {"value": "4", "uom": litre}
		)
		self.assertRaises(
			frappe.ValidationError, from_items._as_pim_value, dimension, "Volume", "a big bucket"
		)
