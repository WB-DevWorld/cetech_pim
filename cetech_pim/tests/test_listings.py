# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe
import MySQLdb

from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	add_item_conversion,
	ensure_uom,
	make_attribute,
	make_catalogue_complete,
	make_family,
	make_group,
	make_instance,
	make_item,
	make_listing,
	make_localized_content,
	make_model,
	make_offer,
	make_sku,
	make_surface,
	make_system,
)


class TestPIMListings(PIMTestCase):
	def test_same_offer_can_be_listed_on_staging_and_production(self):
		model, _sku, offer, _item = self._ready("stage_prod")
		before = model.completeness_score
		training, production = self._woo_surfaces()
		english = make_listing(
			offer.name, training.name, audiences=["retail"], product_model="forged", item_code="FORGED"
		)
		self.assertEqual(english.product_model, model.name)
		self.assertEqual(english.sku, offer.sku)
		self.assertNotEqual(english.item_code, "FORGED")
		self.assertEqual(english.listing_readiness, "Ready")
		other = make_listing(offer.name, production.name, audiences=["retail"])
		self.assertNotEqual(english.name, other.name)
		french_surface = make_listing(offer.name, production.name, locale="fr-FR")
		self.assertEqual(french_surface.listing_readiness, "Not Ready")
		self.assertTrue(
			self._open(french_surface.name, "listing_locale_content_missing", "locale:fr-FR:title")
		)
		model.reload()
		self.assertEqual(model.completeness_score, before)
		self.assertEqual(model.base_publication_readiness, "Ready")

	def test_b2c_and_b2b_share_one_production_instance(self):
		"""Audiences do not create a second WooCommerce instance."""
		_model, _sku, offer, _item = self._ready("b2c_b2b")
		system = make_system("woocommerce", "WooCommerce")
		production = make_instance(
			"woo_production",
			"Woo Production",
			system.name,
			environment="Production",
			base_url="https://shop.example",
		)
		b2c = make_surface("production_b2c", "Production B2C", production.name, audiences=["retail"])
		b2b = make_surface("production_b2b", "Production B2B", production.name, audiences=["b2b"])
		self.assertEqual(b2c.external_instance, b2b.external_instance)
		make_listing(offer.name, b2c.name, audiences=["retail"])
		make_listing(offer.name, b2b.name, audiences=["b2b"])
		with self.assertRaises(frappe.ValidationError):
			make_listing(offer.name, b2c.name, audiences=["b2b"])
		with self.assertRaises(frappe.ValidationError):
			make_listing(offer.name, b2c.name, audiences=["retail"])

	def test_zero_audiences_and_incomplete_catalogue_save_as_not_ready(self):
		model, _sku, offer, _item = self._ready("no_audience")
		_training, production = self._woo_surfaces()
		score = model.completeness_score
		bare = make_listing(offer.name, production.name, listing_readiness="Ready")
		self.assertEqual(bare.listing_readiness, "Not Ready")
		self.assertTrue(self._open(bare.name, "listing_no_audience", "audience"))
		issue = self._issue(bare.name, "listing_no_audience", "audience")
		bare.append("listing_audiences", {"audience": "retail"})
		bare.save()
		bare.reload()
		self.assertEqual(bare.listing_readiness, "Ready")
		self.assertEqual(frappe.db.get_value("PIM Quality Issue", issue, "status"), "Resolved")
		bare.listing_audiences = []
		bare.save()
		self.assertEqual(frappe.db.get_value("PIM Quality Issue", issue, "status"), "Open")
		thin = self._thin("thin_list")
		thin_offer = thin[2]
		product_issues = frappe.get_all(
			"PIM Quality Issue",
			filters={"entity_doctype": "PIM Product Model", "entity_name": thin[0].name},
			pluck="name",
			order_by="name asc",
		)
		incomplete = make_listing(thin_offer.name, production.name, audiences=["retail"])
		self.assertEqual(incomplete.listing_readiness, "Not Ready")
		self.assertTrue(self._open(incomplete.name, "listing_base_catalogue_not_ready", "base_catalogue"))
		self.assertEqual(
			frappe.get_all(
				"PIM Quality Issue",
				filters={"entity_doctype": "PIM Product Model", "entity_name": thin[0].name},
				pluck="name",
				order_by="name asc",
			),
			product_issues,
		)
		model.reload()
		self.assertEqual(model.completeness_score, score)
		incomplete.delete()
		bare.delete()
		model.reload()
		self.assertEqual(model.completeness_score, score)

	def test_disabled_dependencies_make_an_existing_listing_not_ready(self):
		_model, sku, offer, _item = self._ready("deps")
		system, instance, surface = self._one_surface("deps")
		listing = make_listing(offer.name, surface.name, audiences=["retail"])
		self.assertEqual(listing.listing_readiness, "Ready")
		offer.enabled = 0
		offer.save()
		listing.reload()
		self.assertEqual(listing.listing_readiness, "Not Ready")
		self.assertTrue(self._open(listing.name, "listing_dependency_disabled", "dependency:offer"))
		offer.enabled = 1
		offer.save()
		sku.enabled = 0
		sku.save()
		listing.reload()
		self.assertTrue(self._open(listing.name, "listing_dependency_disabled", "dependency:sku"))
		sku.enabled = 1
		sku.save()
		surface.enabled = 0
		surface.save()
		listing.reload()
		self.assertTrue(self._open(listing.name, "listing_dependency_disabled", "dependency:surface"))
		with self.assertRaises(frappe.ValidationError):
			make_listing(offer.name, surface.name, locale="fr-FR", audiences=["retail"])
		surface.enabled = 1
		surface.save()
		instance.enabled = 0
		instance.save()
		listing.reload()
		self.assertTrue(self._open(listing.name, "listing_dependency_disabled", "dependency:instance"))
		instance.enabled = 1
		instance.save()
		system.enabled = 0
		system.save()
		listing.reload()
		self.assertTrue(self._open(listing.name, "listing_dependency_disabled", "dependency:system"))
		self.assertTrue(frappe.db.exists("PIM Listing", listing.name))
		system.enabled = 1
		system.save()
		offer.enabled = 0
		offer.save()
		other = make_surface(f"{surface.name}_b", "Other", instance.name, audiences=["retail"])
		with self.assertRaises(frappe.ValidationError):
			make_listing(offer.name, other.name, audiences=["retail"])

	def test_french_listing_requires_french_copy_without_changing_the_product(self):
		model, _sku, offer, _item = self._ready("french")
		_training, production = self._woo_surfaces()
		score = model.completeness_score
		listing = make_listing(offer.name, production.name, locale="fr-FR", audiences=["retail"])
		self.assertTrue(
			self._open(listing.name, "listing_locale_content_missing", "locale:fr-FR:short_description")
		)
		self.assertTrue(
			self._open(listing.name, "listing_locale_content_missing", "locale:fr-FR:long_description")
		)
		model.reload()
		self.assertEqual(model.completeness_score, score)
		self.assertEqual(model.completeness_state, "Complete")
		make_localized_content(
			model.name,
			locale="fr-FR",
			title="Pompe",
			short_description="Courte",
			long_description="Longue",
			slug="pompe-fr",
		)
		listing.reload()
		self.assertEqual(listing.listing_readiness, "Ready")
		model.reload()
		self.assertEqual(model.completeness_score, score)

	def test_pos_requires_an_erp_uom_and_does_not_create_one(self):
		_model, sku, each, item = self._ready("pos_pack")
		system = make_system("retail_pos", "Retail POS", kind="Commerce")
		instance = make_instance("pos_shop", "POS Shop", system.name, environment="Staging")
		surface = make_surface(
			"retail_pos",
			"Retail POS",
			instance.name,
			audiences=["internal_pos"],
			surface_kind="POS",
			transactional=1,
			requires_erp_uom_mapping=1,
		)
		box = ensure_uom("Box")
		conversions = frappe.db.count("UOM Conversion Detail", {"parent": item.name})
		package = make_offer("pos-roll-5", sku.name, "Roll of 5", quantity=5)
		add_item_conversion(item.name, box, 50)
		carton = make_offer("pos-box-50", sku.name, "Box of 50", quantity=50, erp_uom=box)
		not_ready = make_listing(package.name, surface.name, audiences=["internal_pos"])
		ready = make_listing(carton.name, surface.name, audiences=["internal_pos"])
		self.assertEqual(not_ready.listing_readiness, "Not Ready")
		self.assertTrue(self._open(not_ready.name, "listing_erp_uom_mapping_missing", "erp_uom_mapping"))
		self.assertEqual(ready.listing_readiness, "Ready")
		self.assertEqual(frappe.db.count("UOM Conversion Detail", {"parent": item.name}), conversions + 1)
		self.assertEqual(each.enabled, 1)

	def test_listing_identity_is_unique_in_the_database(self):
		_model, _sku, offer, _item = self._ready("identity")
		_training, production = self._woo_surfaces()
		first = make_listing(offer.name, production.name, audiences=["retail"])
		second = make_listing(offer.name, production.name, locale="fr-FR", audiences=["retail"])
		with self.assertRaises(MySQLdb.IntegrityError) as caught:
			frappe.db.sql(
				"update `tabPIM Listing` set listing_key=%s where name=%s",
				(first.listing_key, second.name),
			)
		self.assertIn("listing_key", str(caught.exception))

	def _ready(self, code):
		group = make_group(f"{code}_group", "Listings")
		voltage = make_attribute(f"{code}_voltage", "Voltage", group.name, "Decimal")
		family = make_family(f"{code}_family", "Listings", [{"attribute": voltage.name, "required": 1}])
		model = make_model(
			code,
			code,
			family.name,
			[{"attribute": voltage.name, "value_decimal": 240}],
			manufacturer_model=code.upper(),
		)
		item = make_item(code.upper(), item_name=code)
		sku = make_sku(model.name, item.name)
		offer = make_offer(f"{code}-each", sku.name, "Each", quantity=1)
		make_catalogue_complete(model)
		model.reload()
		self.assertEqual(model.base_publication_readiness, "Ready")
		return model, sku, offer, item

	def _thin(self, code):
		group = make_group(f"{code}_group", "Thin")
		note = make_attribute(f"{code}_note", "Note", group.name, "Text")
		family = make_family(f"{code}_family", "Thin", [{"attribute": note.name}])
		model = make_model(code, code, family.name, [{"attribute": note.name, "value_text": "Standard"}])
		item = make_item(code.upper(), item_name=code)
		sku = make_sku(model.name, item.name)
		offer = make_offer(f"{code}-each", sku.name, "Each", quantity=1)
		return model, sku, offer, item

	def _woo_surfaces(self):
		system = make_system("woocommerce", "WooCommerce")
		training_instance = make_instance(
			"woo_training",
			"Woo Training",
			system.name,
			environment="Staging",
			base_url="https://training.example",
		)
		production_instance = make_instance(
			"woo_production",
			"Woo Production",
			system.name,
			environment="Production",
			base_url="https://shop.example",
		)
		training = make_surface("training_b2c", "Training B2C", training_instance.name, audiences=["retail"])
		production = make_surface(
			"production_b2c",
			"Production B2C",
			production_instance.name,
			audiences=["retail"],
		)
		return training, production

	def _one_surface(self, code):
		system = make_system(f"{code}_system", code, kind="Commerce")
		instance = make_instance(f"{code}_instance", code, system.name, environment="Staging")
		surface = make_surface(f"{code}_surface", code, instance.name, audiences=["retail"])
		return system, instance, surface

	def _open(self, listing, rule, finding_key):
		return bool(
			frappe.db.exists(
				"PIM Quality Issue",
				{
					"entity_doctype": "PIM Listing",
					"entity_name": listing,
					"quality_rule": rule,
					"finding_key": finding_key,
					"status": "Open",
				},
			)
		)

	def _issue(self, listing, rule, finding_key):
		return frappe.db.get_value(
			"PIM Quality Issue",
			{
				"entity_doctype": "PIM Listing",
				"entity_name": listing,
				"quality_rule": rule,
				"finding_key": finding_key,
			},
			"name",
		)
