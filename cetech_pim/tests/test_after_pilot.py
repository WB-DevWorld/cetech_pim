# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Rough spots found in the pilot walks and smoothed in 0.10.

A listing shows its Store SKU. A product can say it has no manufacturer model.
A measurement accepts only the units its attribute lists.
"""

import frappe

from cetech_pim.services.attributes import allowed_units, unit_query
from cetech_pim.services.health import refresh_product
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
	make_sku,
	make_surface,
	make_system,
	make_user,
)


class TestAfterPilot(PIMTestCase):
	def setUp(self):
		super().setUp()
		self.group = make_group("ap_group", "After pilot")
		self.note = make_attribute("ap_note", "Note", self.group.name, "Text")
		self.family = make_family("ap_family", "After pilot", [{"attribute": self.note.name}])

	def _model(self, code="ap_model", **kwargs):
		return make_model(
			code,
			"After Pilot Product",
			self.family.name,
			[{"attribute": self.note.name, "value_text": "x"}],
			**kwargs,
		)

	# ---------------------------------------------------------------- Store SKU on the listing

	def test_a_listing_shows_the_store_sku_of_its_offer_and_follows_it(self):
		model = self._model()
		sku = make_sku(model.name, make_item("AP-ITEM-1", stock_uom=ensure_uom("Piece")).name)
		piece = make_offer("AP-EACH", sku.name, "1 piece", quantity=1)
		box = make_offer("AP-BOX", sku.name, "Box of 50", quantity=50, pack_unit="Box")
		system = make_system("ap_system", "After pilot system")
		instance = make_instance("ap_instance", "After pilot instance", system.name, environment="Staging")
		surface = make_surface("ap_surface", "After pilot surface", instance.name, audiences=["retail"])
		piece_listing = make_listing(piece.name, surface.name, audiences=["retail"])
		box_listing = make_listing(box.name, surface.name, audiences=["retail"], store_sku="MY-OWN")
		self.assertEqual(piece_listing.store_sku, sku.sku_code)
		self.assertEqual(box_listing.store_sku, box.store_sku)
		self.assertRegex(box.store_sku, r"^PIM-\d{6}$")
		self.assertNotEqual(box.store_sku, sku.sku_code)

		# Not approved yet, so the pack may still change. Its code says nothing about the pack,
		# so it stays, on the offer and on the listing.
		given = box.store_sku
		box.quantity = 100
		box.save()
		self.assertEqual(box.store_sku, given)
		self.assertEqual(frappe.db.get_value("PIM Listing", box_listing.name, "store_sku"), given)
		meta = frappe.get_meta("PIM Listing")
		self.assertTrue(meta.get_field("store_sku").read_only)
		self.assertIn("store_sku", meta.search_fields.split(","))

		from cetech_pim.patches.v0_10.backfill_listing_store_sku import execute

		modified = frappe.db.get_value("PIM Listing", box_listing.name, "modified")
		frappe.db.sql("update `tabPIM Listing` set store_sku = null")
		execute()
		self.assertEqual(frappe.db.get_value("PIM Listing", piece_listing.name, "store_sku"), sku.sku_code)
		self.assertEqual(frappe.db.get_value("PIM Listing", box_listing.name, "store_sku"), given)
		self.assertEqual(frappe.db.get_value("PIM Listing", box_listing.name, "modified"), modified)

	# ---------------------------------------------------------------- no manufacturer model

	def _model_warning(self, name):
		return frappe.db.exists(
			"PIM Quality Issue",
			{
				"entity_doctype": "PIM Product Model",
				"entity_name": name,
				"finding_key": "manufacturer_model",
				"status": "Open",
			},
		)

	def test_a_product_can_say_it_has_no_manufacturer_model(self):
		model = self._model("ap_screws")
		refresh_product(model.name)
		self.assertTrue(self._model_warning(model.name))
		model.reload()
		revision = int(model.editorial_revision)
		model.no_manufacturer_model = 1
		model.save()
		self.assertFalse(self._model_warning(model.name))
		# It answers a housekeeping question, not what the customer sees: no new revision.
		self.assertEqual(int(model.editorial_revision), revision)
		model.no_manufacturer_model = 0
		model.save()
		self.assertTrue(self._model_warning(model.name))

	def test_a_model_number_and_the_tick_together_are_refused(self):
		model = self._model("ap_drill", manufacturer_model="TIDLI20668")
		self.assertFalse(self._model_warning(model.name))
		model.no_manufacturer_model = 1
		with self.assertRaises(frappe.ValidationError) as caught:
			model.save()
		self.assertIn("TIDLI20668", str(caught.exception))
		self.assertIn("untick Has No Manufacturer Model", str(caught.exception))

	# ---------------------------------------------------------------- units a measurement accepts

	def _torque(self):
		self.newton = ensure_measured_uom("AP Newton Meter", "Torque")
		self.pound_foot = ensure_measured_uom("AP Pound Foot", "Torque")
		self.litre = ensure_measured_uom("AP Litre", "Volume")
		torque = make_attribute(
			"ap_torque",
			"Torque",
			self.group.name,
			"Measurement",
			allowed_units=[{"uom": self.newton}, {"uom": self.pound_foot}],
		)
		family = make_family("ap_drills", "After pilot drills", [{"attribute": torque.name}])
		return torque, family

	def test_a_measurement_accepts_only_the_units_its_attribute_lists(self):
		torque, family = self._torque()
		self.assertEqual(allowed_units(torque.name), [self.newton, self.pound_foot])
		good = make_model(
			"ap_drill_ok",
			"Drill",
			family.name,
			[{"attribute": torque.name, "measurement_value": 66, "measurement_uom": self.newton}],
		)
		self.assertEqual(good.attribute_values[0].measurement_uom, self.newton)
		with self.assertRaises(frappe.ValidationError) as caught:
			make_model(
				"ap_drill_wrong",
				"Drill in litres",
				family.name,
				[{"attribute": torque.name, "measurement_value": 66, "measurement_uom": self.litre}],
			)
		message = str(caught.exception)
		self.assertIn(f"Torque is given in {self.newton}, {self.pound_foot}", message)
		self.assertIn(f"{self.litre} is not one of these units", message)
		self.assertIn("ask a PIM Manager", message)

	def test_a_unit_accepted_earlier_stays_when_the_list_is_tightened(self):
		torque, family = self._torque()
		model = make_model(
			"ap_drill_kept",
			"Drill",
			family.name,
			[{"attribute": torque.name, "measurement_value": 48, "measurement_uom": self.pound_foot}],
		)
		attribute = frappe.get_doc("PIM Attribute", torque.name)
		attribute.allowed_units = [row for row in attribute.allowed_units if row.uom == self.newton]
		attribute.save()
		model.reload()
		model.product_name = "Drill, renamed"
		model.save()
		self.assertEqual(model.attribute_values[0].measurement_uom, self.pound_foot)
		# A change of unit is asked against the list as it is now.
		model.attribute_values[0].measurement_uom = self.litre
		with self.assertRaises(frappe.ValidationError):
			model.save()

	def test_allowed_units_belong_to_measurements_and_are_not_repeated(self):
		self._torque()
		with self.assertRaises(frappe.ValidationError) as caught:
			make_attribute(
				"ap_colour", "Colour", self.group.name, "Text", allowed_units=[{"uom": self.newton}]
			)
		self.assertIn("Measurement attribute only", str(caught.exception))
		with self.assertRaises(frappe.ValidationError) as caught:
			make_attribute(
				"ap_power",
				"Power",
				self.group.name,
				"Measurement",
				allowed_units=[{"uom": self.newton}, {"uom": self.newton}],
			)
		self.assertIn("listed twice", str(caught.exception))

	def test_the_unit_box_offers_the_listed_units_or_every_unit(self):
		torque, _family = self._torque()
		free = make_attribute("ap_length", "Length", self.group.name, "Measurement")
		editor = make_user("ap.editor@example.com", "PIM Editor")
		frappe.set_user(editor.name)
		try:
			offered = unit_query("UOM", "", "name", 0, 20, {"attribute": torque.name})
			self.assertEqual([row[0] for row in offered], [self.newton, self.pound_foot])
			narrowed = unit_query("UOM", "pound", "name", 0, 20, {"attribute": torque.name})
			self.assertEqual([row[0] for row in narrowed], [self.pound_foot])
			everything = unit_query("UOM", "AP ", "name", 0, 20, {"attribute": free.name})
			self.assertEqual(
				sorted(row[0] for row in everything), sorted([self.newton, self.pound_foot, self.litre])
			)
		finally:
			frappe.set_user("Administrator")

	def test_the_same_rule_holds_for_a_variant_value_on_a_sku(self):
		torque, _family = self._torque()
		family = make_family(
			"ap_drills_variant", "Drills by torque", [{"attribute": torque.name, "variant_dimension": 1}]
		)
		model = make_model("ap_drill_variants", "Drill", family.name, [])
		item = make_item("AP-DRILL-1", stock_uom=ensure_uom("Piece"))
		with self.assertRaises(frappe.ValidationError) as caught:
			make_sku(
				model.name,
				item.name,
				variant_values=[
					{"attribute": torque.name, "measurement_value": 22, "measurement_uom": self.litre}
				],
			)
		self.assertIn("is not one of these units", str(caught.exception))
		sku = make_sku(
			model.name,
			item.name,
			variant_values=[
				{"attribute": torque.name, "measurement_value": 22, "measurement_uom": self.newton}
			],
		)
		self.assertTrue(sku.variant_label)
