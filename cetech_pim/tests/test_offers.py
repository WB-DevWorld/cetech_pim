# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from decimal import Decimal

import frappe

from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	add_item_conversion,
	ensure_uom,
	make_attribute,
	make_family,
	make_group,
	make_item,
	make_model,
	make_offer,
	make_sku,
)


class TestPIMSellableOffer(PIMTestCase):
	def test_offer_requires_a_real_sku_and_unique_code(self):
		_model, sku, item = self._linked_sku("offer_basic", "OFFER-BASIC")
		offer = make_offer("OFFER-BASIC-EACH", sku.name, "Single Piece", quantity=1)
		self.assertEqual(offer.sku, sku.name)
		self.assertEqual(offer.item_code, item.item_code)
		self.assertEqual(offer.offer_mapping, "PIM Package")
		with self.assertRaises(frappe.ValidationError):
			make_offer("OFFER-BASIC-EACH", sku.name, "Duplicate code", quantity=1)
		with self.assertRaises(frappe.ValidationError):
			make_offer("OFFER-MISSING-SKU", "MISSING-SKU", "Nowhere", quantity=1)
		with self.assertRaises(frappe.ValidationError):
			make_offer("bad code", sku.name, "Spaces", quantity=1)

	def test_quantity_must_be_positive_and_fractional_quantities_persist(self):
		_model, sku, _item = self._linked_sku("offer_qty", "OFFER-QTY", stock_uom=ensure_uom("Yard"))
		with self.assertRaises(frappe.ValidationError):
			make_offer("OFFER-ZERO", sku.name, "Zero", quantity=0)
		with self.assertRaises(frappe.ValidationError):
			make_offer("OFFER-NEG", sku.name, "Negative", quantity=-1)
		half = make_offer("OFFER-HALF-YARD", sku.name, "Half Yard", quantity=Decimal("0.5"))
		self.assertEqual(Decimal(str(half.quantity)), Decimal("0.5"))
		self.assertEqual(half.base_uom, "Yard")
		self.assertEqual(half.offer_mapping, "PIM Package")
		self.assertEqual(Decimal(str(half.erp_conversion_factor)), Decimal("0"))
		with self.assertRaises(frappe.ValidationError):
			make_offer("OFFER-BAD-MIN", sku.name, "Bad minimum", quantity=1, minimum_quantity=-2)

	def test_base_uom_comes_from_the_item_and_cannot_be_forged(self):
		_model, sku, item = self._linked_sku("offer_base", "OFFER-BASE")
		ensure_uom("Box")
		offer = make_offer(
			"OFFER-BASE-EACH",
			sku.name,
			"Each",
			quantity=1,
			base_uom="Box",
			item_code="FORGED-CODE",
		)
		self.assertEqual(offer.base_uom, item.stock_uom)
		self.assertEqual(offer.item_code, item.item_code)
		self.assertNotEqual(offer.item_code, "FORGED-CODE")
		self.assertEqual(frappe.db.get_value("Item", item.name, "stock_uom"), item.stock_uom)
		self.assertEqual(frappe.db.get_value("Item", item.name, "item_code"), item.item_code)

	def test_erp_uom_mapping_must_match_item_conversion(self):
		_model, sku, item = self._linked_sku("offer_map", "OFFER-MAP")
		box = ensure_uom("Box")
		add_item_conversion(item.name, box, 50)
		before = self._conversions(item.name)
		mapped = make_offer("OFFER-MAP-BOX", sku.name, "Box of 50", quantity=50, erp_uom=box)
		self.assertEqual(mapped.offer_mapping, "ERP UOM")
		self.assertEqual(Decimal(str(mapped.erp_conversion_factor)), Decimal("50"))
		self.assertEqual(mapped.base_uom, item.stock_uom)
		with self.assertRaises(frappe.ValidationError):
			make_offer("OFFER-MAP-WRONG", sku.name, "Box of 40", quantity=40, erp_uom=box)
		roll = ensure_uom("Roll")
		with self.assertRaises(frappe.ValidationError):
			make_offer("OFFER-MAP-MISSING", sku.name, "Roll of 5", quantity=5, erp_uom=roll)
		self.assertEqual(self._conversions(item.name), before)

	def test_masking_tape_piece_and_roll_share_one_item(self):
		"""A roll of five pieces is a package of MASK-2, not a second stock item."""
		_model, sku, item = self._linked_sku("tape", "MASK-2", stock_uom=ensure_uom("Piece"))
		each = make_offer("MASK-2-EACH", sku.name, "Single Piece", quantity=1, erp_uom=item.stock_uom)
		roll = make_offer("MASK-2-ROLL-5", sku.name, "Roll of 5", quantity=5)
		self.assertEqual(each.offer_mapping, "ERP UOM")
		self.assertEqual(each.base_uom, "Piece")
		self.assertEqual(roll.offer_mapping, "PIM Package")
		self.assertEqual(Decimal(str(roll.quantity)), Decimal("5"))
		self.assertEqual(frappe.db.count("Item", {"item_code": "MASK-2"}), 1)
		self.assertEqual(frappe.db.get_value("Item", item.name, "has_variants"), 0)
		self.assertFalse(self._conversions_contain(item.name, "Roll"))

	def test_fastener_packages_coexist_and_ambiguous_erp_mapping_does_not(self):
		"""Piece, pack, and box are offers. An independently stocked box would be another Item."""
		_model, sku, item = self._linked_sku("screw", "SCREW-X", stock_uom=ensure_uom("Piece"))
		box = ensure_uom("Box")
		add_item_conversion(item.name, box, 50)
		make_offer("SCREW-X-EACH", sku.name, "1 Piece", quantity=1)
		make_offer("SCREW-X-PACK-10", sku.name, "Pack of 10", quantity=10)
		# The same pack under a second name is one pack in a shop. Allowed up to 0.10, refused since 0.11.
		with self.assertRaises(frappe.ValidationError):
			make_offer("SCREW-X-PACK-10-ALT", sku.name, "Ten-piece pack", quantity=10)
		boxed = make_offer("SCREW-X-BOX-50", sku.name, "Box of 50", quantity=50, erp_uom=box)
		self.assertEqual(boxed.offer_mapping, "ERP UOM")
		with self.assertRaises(frappe.ValidationError):
			make_offer("SCREW-X-BOX-AGAIN", sku.name, "Another box", quantity=50, erp_uom=box)
		boxed.enabled = 0
		boxed.save()
		replacement = make_offer("SCREW-X-BOX-LIVE", sku.name, "Box of 50 live", quantity=50, erp_uom=box)
		self.assertTrue(replacement.enabled)
		self.assertEqual(frappe.db.count("Item", {"item_code": "SCREW-X"}), 1)

	def test_fractional_erp_conversion_matches_exactly(self):
		_model, sku, item = self._linked_sku("cloth", "CLOTH-1", stock_uom=ensure_uom("Yard"))
		half = ensure_uom("Half Yard")
		add_item_conversion(item.name, half, Decimal("0.5"))
		offer = make_offer("CLOTH-HALF", sku.name, "Half yard", quantity=Decimal("0.5"), erp_uom=half)
		self.assertEqual(offer.offer_mapping, "ERP UOM")
		self.assertEqual(Decimal(str(offer.quantity)), Decimal("0.5"))
		with self.assertRaises(frappe.ValidationError):
			make_offer("CLOTH-WRONG", sku.name, "Wrong half", quantity=Decimal("0.25"), erp_uom=half)

	def test_whole_number_stock_uom_rejects_a_fraction_and_yard_allows_one(self):
		piece = ensure_uom("Piece")
		frappe.db.set_value("UOM", piece, "must_be_whole_number", 1)
		_model, piece_sku, _item = self._linked_sku("whole_piece", "WHOLE-PIECE", stock_uom=piece)
		with self.assertRaises(frappe.ValidationError):
			make_offer("WHOLE-HALF", piece_sku.name, "Half piece", quantity=Decimal("0.5"))
		whole = make_offer("WHOLE-ONE", piece_sku.name, "One piece", quantity=1)
		self.assertEqual(Decimal(str(whole.quantity)), Decimal("1"))

		yard = ensure_uom("Yard")
		frappe.db.set_value("UOM", yard, "must_be_whole_number", 0)
		_yard_model, yard_sku, _yard_item = self._linked_sku("whole_yard", "WHOLE-YARD", stock_uom=yard)
		half = make_offer("WHOLE-YARD-HALF", yard_sku.name, "Half yard", quantity=Decimal("0.5"))
		self.assertEqual(Decimal(str(half.quantity)), Decimal("0.5"))
		self.assertEqual(frappe.db.get_value("UOM", piece, "must_be_whole_number"), 1)
		self.assertEqual(frappe.db.get_value("UOM", yard, "must_be_whole_number"), 0)

	def test_disabled_sku_cannot_receive_an_enabled_offer(self):
		_model, sku, _item = self._linked_sku("disabled_sku", "OFFER-DISABLED-SKU")
		sku.enabled = 0
		sku.save()
		with self.assertRaises(frappe.ValidationError):
			make_offer("OFFER-ON-DISABLED", sku.name, "Blocked", quantity=1)
		disabled = make_offer("OFFER-DISABLED", sku.name, "Disabled offer", quantity=1, enabled=0)
		self.assertFalse(disabled.enabled)

	def test_offer_edits_do_not_mutate_erp_operational_state(self):
		_model, sku, item = self._linked_sku("offer_safe", "OFFER-SAFE", stock_uom=ensure_uom("Piece"))
		box = ensure_uom("Box")
		add_item_conversion(item.name, box, 50)
		item.reload()
		item.append(
			"barcodes", {"barcode": "OFFER-SAFE-BARCODE", "barcode_type": "CODE-39", "uom": item.stock_uom}
		)
		item.save()
		before_item = self._item_snapshot(item.name)
		before_uoms = self._conversions(item.name)
		before_barcodes = self._barcodes(item.name)
		before = {
			"stock_ledger": frappe.db.count("Stock Ledger Entry"),
			"gl_entry": frappe.db.count("GL Entry"),
			"bin": frappe.db.count("Bin"),
			"item_price": frappe.db.count("Item Price"),
		}

		each = make_offer("OFFER-SAFE-EACH", sku.name, "Single Piece", quantity=1, erp_uom=item.stock_uom)
		roll = make_offer("OFFER-SAFE-ROLL", sku.name, "Roll of 5", quantity=5)
		boxed = make_offer("OFFER-SAFE-BOX", sku.name, "Box of 50", quantity=50, erp_uom=box)
		roll.display_label = "Roll of five"
		roll.quantity = 5
		roll.save()
		each.enabled = 0
		each.save()
		boxed.enabled = 0
		boxed.save()

		self.assertEqual(self._item_snapshot(item.name), before_item)
		self.assertEqual(self._conversions(item.name), before_uoms)
		self.assertEqual(self._barcodes(item.name), before_barcodes)
		self.assertEqual(frappe.db.count("Stock Ledger Entry"), before["stock_ledger"])
		self.assertEqual(frappe.db.count("GL Entry"), before["gl_entry"])
		self.assertEqual(frappe.db.count("Bin"), before["bin"])
		self.assertEqual(frappe.db.count("Item Price"), before["item_price"])
		self.assertFalse(frappe.db.exists("Stock Ledger Entry", {"item_code": item.item_code}))
		self.assertFalse(frappe.db.exists("GL Entry", {"against": item.item_code}))

	def test_missing_offer_warns_without_blocking_readiness(self):
		model, sku, _item = self._linked_sku("offer_warn", "OFFER-WARN")
		from cetech_pim.tests.factories import make_catalogue_complete

		make_catalogue_complete(model)
		model.reload()
		self.assertEqual(model.base_publication_readiness, "Ready")
		self.assertTrue(
			frappe.db.exists(
				"PIM Quality Issue",
				{
					"entity_name": model.name,
					"quality_rule": "missing_active_sellable_offer",
					"status": "Open",
					"blocks_readiness": 0,
				},
			)
		)
		make_offer("OFFER-WARN-EACH", sku.name, "Each", quantity=1)
		model.reload()
		self.assertFalse(
			frappe.db.exists(
				"PIM Quality Issue",
				{
					"entity_name": model.name,
					"quality_rule": "missing_active_sellable_offer",
					"status": "Open",
				},
			)
		)
		self.assertEqual(model.blocking_quality_issue_count, 0)

	def _linked_sku(self, prefix, item_code, stock_uom=None):
		group = make_group(f"{prefix}_group", "Offers")
		note = make_attribute(f"{prefix}_note", "Note", group.name, "Text")
		family = make_family(f"{prefix}_family", "Offer Family", [{"attribute": note.name}])
		model = make_model(
			f"{prefix}_model",
			"Offer Model",
			family.name,
			[{"attribute": note.name, "value_text": "Standard"}],
			manufacturer_model=item_code,
		)
		item = make_item(item_code, item_name=item_code, stock_uom=stock_uom or ensure_uom("Nos"))
		sku = make_sku(model.name, item.name)
		return model, sku, item

	def _conversions(self, item_name):
		rows = frappe.get_all(
			"UOM Conversion Detail",
			filters={"parent": item_name, "parenttype": "Item"},
			fields=["uom", "conversion_factor"],
			order_by="uom asc",
		)
		return [(row.uom, str(Decimal(str(row.conversion_factor)))) for row in rows]

	def _conversions_contain(self, item_name, uom):
		return any(name == uom for name, _factor in self._conversions(item_name))

	def _barcodes(self, item_name):
		rows = frappe.get_all(
			"Item Barcode",
			filters={"parent": item_name, "parenttype": "Item"},
			fields=["barcode", "barcode_type", "uom"],
			order_by="barcode asc",
		)
		return [(row.barcode, row.barcode_type, row.uom) for row in rows]

	def _item_snapshot(self, item_name):
		return frappe.db.get_value(
			"Item",
			item_name,
			[
				"item_code",
				"item_name",
				"stock_uom",
				"has_variants",
				"variant_of",
				"is_stock_item",
				"disabled",
				"valuation_rate",
				"modified",
			],
			as_dict=True,
		)
