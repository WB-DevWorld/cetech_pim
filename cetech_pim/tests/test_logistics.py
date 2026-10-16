# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe

from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	ensure_measured_uom,
	make_attribute,
	make_family,
	make_group,
	make_item,
	make_model,
	make_offer,
	make_offer_logistics,
	make_sku,
	make_sku_logistics,
)


class TestPIMLogistics(PIMTestCase):
	def test_sku_and_offer_logistics_do_not_write_item_weight(self):
		centimeter = ensure_measured_uom("Centimeter", "Length")
		kilogram = ensure_measured_uom("Kg", "Weight")
		item = make_item("SCREW-X", item_name="Screw X", weight_per_unit=0.02, weight_uom=kilogram)
		conversions = frappe.db.count("UOM Conversion Detail", {"parent": item.name})
		before = frappe.db.get_value(
			"Item", item.name, ["weight_per_unit", "weight_uom", "stock_uom", "modified"], as_dict=True
		)
		model = self._model("screw_x", "Screw X")
		sku = make_sku(model.name, item.name, variant_label="500 g container")
		logistics = make_sku_logistics(sku.name, length=5, dimension_uom=centimeter)
		self.assertEqual(float(logistics.erp_weight_per_unit), 0.02)
		self.assertEqual(logistics.erp_weight_uom, kilogram)
		logistics.erp_weight_per_unit = 9
		logistics.width = 0
		logistics.save()
		logistics.reload()
		self.assertEqual(float(logistics.erp_weight_per_unit), 0.02)
		self.assertEqual(logistics.length, 5)
		self.assertEqual(logistics.width, 0)
		offer = make_offer("SCREW-BOX-50", sku.name, "Box of 50", quantity=50)
		pack = make_offer_logistics(
			offer.name,
			package_length=30,
			package_width=20,
			package_height=15,
			dimension_uom=centimeter,
			gross_weight=4.8,
			weight_uom=kilogram,
			fulfillment_class="Freight",
		)
		self.assertEqual(pack.gross_weight, 4.8)
		self.assertEqual(pack.fulfillment_class, "Freight")
		after = frappe.db.get_value(
			"Item", item.name, ["weight_per_unit", "weight_uom", "stock_uom", "modified"], as_dict=True
		)
		self.assertEqual(before, after)
		self.assertEqual(frappe.db.count("UOM Conversion Detail", {"parent": item.name}), conversions)
		with self.assertRaises(frappe.ValidationError):
			make_sku_logistics(sku.name, length=1, dimension_uom=centimeter)
		with self.assertRaises(frappe.ValidationError):
			make_offer_logistics(offer.name, gross_weight=1, weight_uom=kilogram)

	def test_dimension_and_weight_invariants(self):
		centimeter = ensure_measured_uom("Centimeter", "Length")
		item = make_item("PACK-1", item_name="Pack One")
		model = self._model("pack_one", "Pack One")
		sku = make_sku(model.name, item.name)
		offer = make_offer("PACK-ONE", sku.name, "Single", quantity=1)
		with self.assertRaises(frappe.ValidationError):
			make_sku_logistics(sku.name, length=-1, dimension_uom=centimeter)
		with self.assertRaises(frappe.ValidationError):
			make_sku_logistics(sku.name, height=0, dimension_uom=centimeter)
		with self.assertRaises(frappe.ValidationError):
			make_offer_logistics(offer.name, package_length=30, dimension_uom=centimeter)
		with self.assertRaises(frappe.ValidationError):
			make_offer_logistics(offer.name, gross_weight=4.8)
		with self.assertRaises(frappe.ValidationError):
			make_offer_logistics(offer.name, gross_weight=4.8, weight_uom=centimeter)
		with self.assertRaises(frappe.ValidationError):
			make_offer_logistics(
				offer.name,
				special_handling_notes="Keep upright",
			)
		empty = make_sku_logistics(sku.name, height=0)
		self.assertIsNone(empty.height)
		self.assertIsNone(empty.dimension_uom)

	def _model(self, code, product_name):
		group = make_group(f"{code}_group", "Logistics")
		note = make_attribute(f"{code}_note", "Note", group.name, "Text")
		family = make_family(f"{code}_family", product_name, [{"attribute": note.name}])
		return make_model(
			code, product_name, family.name, [{"attribute": note.name, "value_text": "Standard"}]
		)
