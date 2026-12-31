# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""An Item the PIM makes goes in the ERPNext item group of its product's family.

The site's item groups are by kind of product, one for each family. The family carries its group
(`PIM Product Family.erp_item_group`); PIM Settings' group is the fallback for a family with none.
A group that has groups under it is refused, since ERPNext puts no Item there.
"""

import frappe

from cetech_pim.patches.v0_18 import family_item_groups
from cetech_pim.services import items
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	default_uom,
	leaf_item_group,
	make_attribute,
	make_family,
	make_group,
	make_model,
	make_option,
)


def _group(name, parent, is_group=0):
	if frappe.db.exists("Item Group", name):
		return name
	return (
		frappe.get_doc(
			{
				"doctype": "Item Group",
				"item_group_name": name,
				"parent_item_group": parent,
				"is_group": is_group,
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


class TestFamilyItemGroup(PIMTestCase):
	def setUp(self):
		super().setUp()
		self.fallback = leaf_item_group()
		root = frappe.db.get_value("Item Group", {"is_group": 1}, "name")
		self.heading = _group("FIG Products", root, is_group=1)
		self.paints = _group("FIG Paints", self.heading)
		self.uom = default_uom()
		frappe.db.set_single_value("PIM Settings", "make_erp_items", 1)
		frappe.db.set_single_value("PIM Settings", "new_item_group", self.fallback)
		frappe.db.set_single_value("PIM Settings", "new_item_stock_uom", self.uom)
		attr_group = make_group("fig", "FIG")
		self.colour = make_attribute("fig_colour", "Colour", attr_group.name, "Select")
		self.cream = make_option(self.colour.name, "fig_cream", "Cream")
		self.grey = make_option(self.colour.name, "fig_grey", "Grey")
		self.family = make_family(
			"fig_paint",
			"FIG Paints",
			[{"attribute": self.colour.name, "variant_dimension": 1, "sort_order": 1}],
		)
		self.model = make_model("fig_azartex", "Azartex Paint", self.family.name)

	def tearDown(self):
		frappe.db.set_single_value("PIM Settings", "make_erp_items", 0)
		super().tearDown()

	def _set_family_group(self, group):
		family = frappe.get_doc("PIM Product Family", self.family.name)
		family.erp_item_group = group
		family.save()

	def _take_in(self, option, **kwargs):
		return items.create_sku_with_item(self.model.name, {self.colour.name: option.name}, **kwargs)

	def test_the_item_goes_in_its_familys_group(self):
		self._set_family_group(self.paints)
		result = self._take_in(self.cream)
		self.assertEqual(frappe.db.get_value("Item", result["erp_item"], "item_group"), self.paints)

	def test_a_family_with_no_group_uses_pim_settings(self):
		result = self._take_in(self.cream)
		self.assertEqual(frappe.db.get_value("Item", result["erp_item"], "item_group"), self.fallback)

	def test_a_group_asked_for_comes_first(self):
		self._set_family_group(self.paints)
		result = self._take_in(self.cream, item_group=self.fallback)
		self.assertEqual(frappe.db.get_value("Item", result["erp_item"], "item_group"), self.fallback)

	def test_no_group_anywhere_is_refused_and_nothing_is_made(self):
		frappe.db.set_single_value("PIM Settings", "new_item_group", None)
		before = frappe.db.count("Item")
		with self.assertRaises(frappe.ValidationError) as caught:
			self._take_in(self.cream)
		self.assertIn("which item group in ERPNext the new stock item belongs to", str(caught.exception))
		self.assertEqual(frappe.db.count("Item"), before)

	def test_a_family_with_a_group_needs_nothing_in_pim_settings(self):
		frappe.db.set_single_value("PIM Settings", "new_item_group", None)
		self._set_family_group(self.paints)
		result = self._take_in(self.grey)
		self.assertEqual(frappe.db.get_value("Item", result["erp_item"], "item_group"), self.paints)

	def test_a_heading_group_is_refused_on_the_family(self):
		with self.assertRaises(frappe.ValidationError) as caught:
			self._set_family_group(self.heading)
		self.assertIn("has groups under it", str(caught.exception))
		self.assertIn("Choose one of the groups under it", str(caught.exception))

	def test_a_heading_group_is_refused_in_pim_settings(self):
		settings = frappe.get_single("PIM Settings")
		settings.new_item_group = self.heading
		with self.assertRaises(frappe.ValidationError):
			settings.save()

	def test_a_heading_group_asked_for_is_refused_and_nothing_is_made(self):
		before = frappe.db.count("Item")
		with self.assertRaises(frappe.ValidationError):
			self._take_in(self.cream, item_group=self.heading)
		self.assertEqual(frappe.db.count("Item"), before)

	def test_the_boxes_offer_only_groups_with_nothing_under_them(self):
		for doctype, fieldname in (
			("PIM Product Family", "erp_item_group"),
			("PIM Settings", "new_item_group"),
		):
			field = frappe.get_meta(doctype).get_field(fieldname)
			self.assertIn('"is_group","=",0', (field.link_filters or "").replace(" ", ""), doctype)

	def test_the_form_is_told_the_familys_group(self):
		self._set_family_group(self.paints)
		self.assertEqual(items.read_item_making(self.model.name)["item_group"], self.paints)
		self.assertEqual(items.read_item_making()["item_group"], self.fallback)

	def test_the_upgrade_gives_each_family_the_group_of_its_name(self):
		# One family named as a group with nothing under it, one named as a heading, one already set.
		heading_family = make_family("fig_products", "FIG Products", [])
		set_family = make_family("fig_set", "FIG Set", [])
		frappe.db.set_value("PIM Product Family", set_family.name, "erp_item_group", self.fallback)
		family_item_groups.execute()
		self.assertEqual(
			frappe.db.get_value("PIM Product Family", self.family.name, "erp_item_group"), self.paints
		)
		self.assertFalse(frappe.db.get_value("PIM Product Family", heading_family.name, "erp_item_group"))
		self.assertEqual(
			frappe.db.get_value("PIM Product Family", set_family.name, "erp_item_group"), self.fallback
		)
		# A second run changes nothing.
		family_item_groups.execute()
		self.assertEqual(
			frappe.db.get_value("PIM Product Family", self.family.name, "erp_item_group"), self.paints
		)
