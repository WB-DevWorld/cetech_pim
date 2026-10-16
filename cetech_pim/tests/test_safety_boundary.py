# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe

from cetech_pim.services.health import refresh_all
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	ensure_measured_uom,
	make_attribute,
	make_family,
	make_group,
	make_instance,
	make_item,
	make_listing,
	make_mapping,
	make_media_asset,
	make_model,
	make_offer,
	make_offer_logistics,
	make_option,
	make_private_file,
	make_product_media,
	make_sku_logistics,
	make_surface,
	make_system,
)

OPERATIONAL_FIELDS = (
	"item_code",
	"item_name",
	"item_group",
	"stock_uom",
	"is_stock_item",
	"disabled",
	"valuation_rate",
	"standard_rate",
	"valuation_method",
	"has_batch_no",
	"has_serial_no",
	"is_purchase_item",
	"is_sales_item",
	"opening_stock",
	"weight_per_unit",
	"weight_uom",
	"modified",
)


def _item_snapshot(item_name):
	meta = frappe.get_meta("Item")
	fields = [field for field in OPERATIONAL_FIELDS if field == "modified" or meta.has_field(field)]
	return frappe.db.get_value("Item", item_name, fields, as_dict=True)


class TestPIMSafetyBoundary(PIMTestCase):
	def test_pim_operations_do_not_mutate_stock_gl_or_item(self):
		"""Stock ledger, GL, and ERP Item state stay unchanged across PIM edits.

		This is the regression test for catalogue saves, including PIM SKU linking.
		"""
		item = make_item("PIM-SAFE-001", item_name="Safety Drill", is_stock_item=1)
		centimeter = ensure_measured_uom("Centimeter", "Length")
		kilogram = ensure_measured_uom("Kg", "Weight")
		item.weight_per_unit = 0.5
		item.weight_uom = kilogram
		item.save()
		before_item = _item_snapshot(item.name)
		before = {
			"stock_ledger": frappe.db.count("Stock Ledger Entry"),
			"gl_entry": frappe.db.count("GL Entry"),
			"bin": frappe.db.count("Bin"),
			"item_price": frappe.db.count("Item Price"),
			"pricing_rule": frappe.db.count("Pricing Rule"),
			"item_group": frappe.db.count("Item Group"),
			"warehouse": frappe.db.count("Warehouse"),
			"uom": frappe.db.count("UOM"),
			"uom_conversion": frappe.db.count("UOM Conversion Detail"),
			"barcode": frappe.db.count("Item Barcode"),
		}

		group = make_group("safety", "Safety")
		voltage = make_attribute("safety_voltage", "Voltage", group.name, "Decimal", filterable=1)
		colour = make_attribute("safety_colour", "Colour", group.name, "Select")
		red = make_option(colour.name, "red", "Red")
		family = make_family(
			"safety_family",
			"Safety Family",
			[
				{"attribute": voltage.name, "required": 1, "sort_order": 1},
				{"attribute": colour.name, "required": 1, "sort_order": 2},
			],
		)
		model = make_model(
			"safety_model",
			"Safety Drill Model",
			family.name,
			[
				{"attribute": voltage.name, "value_decimal": 18},
				{"attribute": colour.name, "value_option": red.name},
			],
			manufacturer_model="SAFE-18",
		)
		sku = frappe.get_doc(
			{
				"doctype": "PIM SKU",
				"product_model": model.name,
				"erp_item": item.name,
				"item_code": "MUTATED",
				"stock_uom": "Box",
				"variant_label": "Retail pack",
				"enabled": 1,
			}
		).insert()
		sku.variant_label = "Retail pack revised"
		sku.stock_uom = "Box"
		sku.item_code = "MUTATED-AGAIN"
		sku.save()
		media_file = make_private_file("safety.png", is_private=1)
		private_before = frappe.db.get_value("File", media_file.name, "is_private")
		asset = make_media_asset("safety_primary", "Safety Primary", file=media_file.name)
		make_product_media(model.name, asset.name, "primary_image")
		self.assertEqual(frappe.db.get_value("File", media_file.name, "is_private"), private_before)
		make_sku_logistics(sku.name, length=5, dimension_uom=centimeter)
		safety_offer = make_offer("SAFE-BOX-50", sku.name, "Box of 50", quantity=50)
		make_offer_logistics(
			safety_offer.name,
			package_length=30,
			package_width=20,
			package_height=15,
			dimension_uom=centimeter,
			gross_weight=4.8,
			weight_uom=kilogram,
		)
		system = make_system("safety_commerce", "Safety Commerce")
		instance = make_instance("safety_staging", "Safety Staging", system.name, environment="Staging")
		surface = make_surface("safety_store", "Safety Store", instance.name, audiences=["retail"])
		listing = make_listing(safety_offer.name, surface.name, audiences=["retail"])
		make_mapping(instance.name, "PIM Listing", listing.name, "410")
		model.reload()
		model.attribute_values[0].value_decimal = 20
		model.save()

		after_item = _item_snapshot(item.name)
		self.assertEqual(before_item, after_item)
		self.assertEqual(frappe.db.count("Stock Ledger Entry"), before["stock_ledger"])
		self.assertEqual(frappe.db.count("GL Entry"), before["gl_entry"])
		self.assertEqual(frappe.db.count("Bin"), before["bin"])
		self.assertEqual(frappe.db.count("Item Price"), before["item_price"])
		self.assertEqual(frappe.db.count("Pricing Rule"), before["pricing_rule"])
		self.assertEqual(frappe.db.count("Item Group"), before["item_group"])
		self.assertEqual(frappe.db.count("Warehouse"), before["warehouse"])
		self.assertEqual(frappe.db.count("UOM"), before["uom"])
		self.assertEqual(frappe.db.count("UOM Conversion Detail"), before["uom_conversion"])
		self.assertEqual(frappe.db.count("Item Barcode"), before["barcode"])
		self.assertEqual(sku.item_code, item.item_code)
		self.assertEqual(sku.stock_uom, item.stock_uom)
		self.assertFalse(frappe.db.exists("Stock Ledger Entry", {"item_code": item.item_code}))
		self.assertFalse(frappe.db.exists("GL Entry", {"against": item.item_code}))

		model.reload()
		for row in list(model.attribute_values):
			if row.attribute == voltage.name:
				model.remove(row)
		model.save()
		refresh_all()
		self.assertEqual(model.base_publication_readiness, "Not Ready")
		self.assertGreater(model.blocking_quality_issue_count, 0)
		self.assertTrue(
			frappe.db.exists(
				"PIM Quality Issue",
				{"entity_name": model.name, "status": "Open", "blocks_readiness": 1},
			)
		)
		self.assertEqual(_item_snapshot(item.name), before_item)
		self.assertEqual(frappe.db.count("Stock Ledger Entry"), before["stock_ledger"])
		self.assertEqual(frappe.db.count("GL Entry"), before["gl_entry"])
		self.assertEqual(frappe.db.count("Bin"), before["bin"])
		self.assertEqual(frappe.db.count("Item Price"), before["item_price"])
		self.assertEqual(frappe.db.count("Pricing Rule"), before["pricing_rule"])
		self.assertEqual(frappe.db.count("Item Group"), before["item_group"])
		self.assertEqual(frappe.db.count("Warehouse"), before["warehouse"])
		self.assertEqual(frappe.db.count("UOM"), before["uom"])
		self.assertEqual(frappe.db.count("UOM Conversion Detail"), before["uom_conversion"])
		self.assertEqual(frappe.db.count("Item Barcode"), before["barcode"])
