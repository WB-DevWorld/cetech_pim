# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe
from frappe.utils.nestedset import NestedSetRecursionError

from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	make_application,
	make_attribute,
	make_category,
	make_family,
	make_group,
	make_item,
	make_model,
	make_offer,
	make_option,
	make_sku,
)


class TestPIMTaxonomy(PIMTestCase):
	def test_category_tree_codes_and_integrity(self):
		power = make_category("power_tools", "Power Tools", is_group=1)
		cordless = make_category(
			"cordless_power_tools",
			"Cordless Power Tools",
			parent=power.name,
			is_group=1,
		)
		hammers = make_category(
			"cordless_rotary_hammers",
			"Cordless Rotary Hammers",
			parent=cordless.name,
		)
		pumps = make_category("water_pumps", "Water Pumps", is_group=1)
		power.reload()
		hammers.reload()
		self.assertEqual(hammers.parent_pim_category, cordless.name)
		self.assertGreater(hammers.lft, power.lft)
		self.assertLess(hammers.rgt, power.rgt)
		self.assertFalse(pumps.parent_pim_category)
		with self.assertRaises((frappe.ValidationError, frappe.DuplicateEntryError)):
			make_category("power_tools", "Duplicate Power Tools", is_group=1)
		with self.assertRaises(frappe.ValidationError):
			make_category("bad code", "Bad Code")
		leaf = make_category("fasteners", "Fasteners")
		with self.assertRaises(frappe.ValidationError):
			make_category("screws", "Screws", parent=leaf.name)
		child = make_category("surface_pumps", "Surface Pumps", parent=pumps.name, is_group=1)
		pumps.reload()
		pumps.parent_pim_category = child.name
		with self.assertRaises(NestedSetRecursionError):
			pumps.save()

	def test_product_classification_is_incomplete_until_a_primary_category_exists(self):
		model = self._model("bare_pump", "Bare Pump")
		self.assertEqual(model.completeness_state, "Incomplete")
		self.assertTrue(self._open(model.name, "missing_primary_category", "primary_category"))
		self.assertEqual(model.base_publication_readiness, "Not Ready")

		pumps = make_category("class_pumps", "Water Pumps", is_group=1)
		surface = make_category("class_surface", "Surface Pumps", parent=pumps.name)
		agriculture = make_category("class_agriculture", "Agriculture")
		model.primary_category = surface.name
		model.append("additional_categories", {"category": agriculture.name})
		model.append("additional_categories", {"category": agriculture.name})
		with self.assertRaises(frappe.ValidationError):
			model.save()

		model = frappe.get_doc("PIM Product Model", model.name)
		model.primary_category = surface.name
		model.append("additional_categories", {"category": surface.name})
		with self.assertRaises(frappe.ValidationError):
			model.save()

		model = frappe.get_doc("PIM Product Model", model.name)
		model.primary_category = surface.name
		model.append("additional_categories", {"category": agriculture.name})
		model.save()
		self.assertEqual(model.primary_category, surface.name)
		self.assertEqual([row.category for row in model.additional_categories], [agriculture.name])
		self.assertFalse(self._open(model.name, "missing_primary_category", "primary_category"))

	def test_disabled_category_keeps_existing_links_and_rejects_new_ones(self):
		category = make_category("live_drills", "Cordless Drills")
		other = make_category("other_drills", "Other Drills")
		model = self._model("drill_model", "Drill")
		untouched = self._model("untouched_model", "Untouched")
		before = frappe.db.get_value("PIM Product Model", untouched.name, "last_quality_evaluation")
		model.primary_category = category.name
		model.save()
		category.enabled = 0
		category.save()
		model.reload()
		self.assertEqual(model.primary_category, category.name)
		self.assertTrue(self._open(model.name, "disabled_category_assigned", category.name))
		self.assertEqual(
			self._issue(model.name, "disabled_category_assigned", category.name).blocks_readiness, 0
		)
		self.assertEqual(
			frappe.db.get_value("PIM Product Model", untouched.name, "last_quality_evaluation"),
			before,
		)
		model.product_name = "Drill revised"
		model.save()
		self.assertEqual(model.primary_category, category.name)

		fresh = self._model("fresh_drill", "Fresh Drill")
		fresh.primary_category = category.name
		with self.assertRaises(frappe.ValidationError):
			fresh.save()
		fresh = frappe.get_doc("PIM Product Model", fresh.name)
		fresh.primary_category = other.name
		fresh.append("additional_categories", {"category": category.name})
		with self.assertRaises(frappe.ValidationError):
			fresh.save()

	def test_applications_are_separate_from_categories(self):
		model = self._model("pump_uses", "Silverine Surface Water Pump")
		surface = make_category("use_surface", "Surface Pumps")
		transfer = make_application("water_transfer", "Water Transfer")
		agriculture = make_application("agriculture", "Agriculture")
		construction = make_application("construction", "Construction")
		model.primary_category = surface.name
		model.append("applications", {"application": transfer.name})
		model.append("applications", {"application": agriculture.name})
		model.append("applications", {"application": construction.name})
		model.append("applications", {"application": transfer.name})
		with self.assertRaises(frappe.ValidationError):
			model.save()

		model = frappe.get_doc("PIM Product Model", model.name)
		model.primary_category = surface.name
		for application in (transfer, agriculture, construction):
			model.append("applications", {"application": application.name})
		model.save()
		self.assertEqual(
			[row.application for row in model.applications],
			["water_transfer", "agriculture", "construction"],
		)
		self.assertNotEqual(model.applications[0].application, model.primary_category)

		transfer.enabled = 0
		transfer.save()
		model.reload()
		model.save()
		self.assertTrue(self._open(model.name, "disabled_application_assigned", transfer.name))
		blocked = self._model("blocked_use", "Blocked Use")
		blocked.append("applications", {"application": transfer.name})
		with self.assertRaises(frappe.ValidationError):
			blocked.save()

	def test_paint_category_is_not_colour_size_or_pack(self):
		item = make_item("PAINT-WHITE-4L", item_name="White Emulsion 4L")
		before_group = item.item_group
		group_count = frappe.db.count("Item Group")
		group = make_group("paint_group", "Paint Specs")
		colour = make_attribute("paint_colour", "Colour", group.name, "Select")
		size = make_attribute("paint_size", "Size", group.name, "Text")
		white = make_option(colour.name, "white", "White")
		family = make_family(
			"emulsion_paint",
			"Emulsion Paint",
			[
				{"attribute": colour.name, "required": 1},
				{"attribute": size.name, "required": 1},
			],
		)
		paint = make_category("paint", "Paint")
		model = make_model(
			"emulsion_white",
			"White Emulsion",
			family.name,
			[
				{"attribute": colour.name, "value_option": white.name},
				{"attribute": size.name, "value_text": "4 L"},
			],
		)
		model.primary_category = paint.name
		model.save()
		sku = make_sku(model.name, item.name)
		offer = make_offer("PAINT-WHITE-4L-PACK", sku.name, "Pack of 4 litres", quantity=1)
		self.assertEqual(model.primary_category, "paint")
		self.assertEqual(model.attribute_values[0].attribute, colour.name)
		self.assertEqual(offer.sku, sku.name)
		self.assertEqual(frappe.db.get_value("Item", item.name, "item_group"), before_group)
		self.assertEqual(frappe.db.count("Item Group"), group_count)
		self.assertFalse(frappe.db.exists("Item Group", "Paint"))

	def test_classification_does_not_mutate_erp_operational_records(self):
		item = make_item("TAXON-SAFE", item_name="Taxonomy Safe")
		before_item = frappe.db.get_value(
			"Item",
			item.name,
			["item_code", "item_group", "stock_uom", "modified"],
			as_dict=True,
		)
		before = {
			"item_group": frappe.db.count("Item Group"),
			"uom": frappe.db.count("UOM"),
			"stock_ledger": frappe.db.count("Stock Ledger Entry"),
			"gl_entry": frappe.db.count("GL Entry"),
			"bin": frappe.db.count("Bin"),
			"item_price": frappe.db.count("Item Price"),
			"pricing_rule": frappe.db.count("Pricing Rule"),
			"warehouse": frappe.db.count("Warehouse"),
		}
		model = self._model("taxon_safe", "Taxonomy Safe Pump")
		category = make_category("taxon_pumps", "Pumps", is_group=1)
		child = make_category("taxon_surface", "Surface", parent=category.name)
		application = make_application("taxon_drainage", "Drainage")
		model.primary_category = child.name
		model.append("additional_categories", {"category": category.name})
		model.append("applications", {"application": application.name})
		model.save()
		category.enabled = 0
		category.save()
		self.assertEqual(
			frappe.db.get_value(
				"Item", item.name, ["item_code", "item_group", "stock_uom", "modified"], as_dict=True
			),
			before_item,
		)
		for key, doctype in (
			("item_group", "Item Group"),
			("uom", "UOM"),
			("stock_ledger", "Stock Ledger Entry"),
			("gl_entry", "GL Entry"),
			("bin", "Bin"),
			("item_price", "Item Price"),
			("pricing_rule", "Pricing Rule"),
			("warehouse", "Warehouse"),
		):
			self.assertEqual(frappe.db.count(doctype), before[key], doctype)

	def _model(self, code, product_name):
		group = make_group(f"{code}_group", "Taxonomy")
		note = make_attribute(f"{code}_note", "Note", group.name, "Text")
		family = make_family(f"{code}_family", "Taxonomy Family", [{"attribute": note.name}])
		return make_model(
			code,
			product_name,
			family.name,
			[{"attribute": note.name, "value_text": "Standard"}],
		)

	def _open(self, product, rule, finding_key):
		return bool(self._issue(product, rule, finding_key))

	def _issue(self, product, rule, finding_key):
		name = frappe.db.get_value(
			"PIM Quality Issue",
			{
				"entity_name": product,
				"quality_rule": rule,
				"finding_key": finding_key,
				"status": "Open",
			},
			"name",
		)
		return frappe.get_doc("PIM Quality Issue", name) if name else None
