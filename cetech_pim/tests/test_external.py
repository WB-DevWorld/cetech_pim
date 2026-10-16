# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import json
from pathlib import Path

import frappe

from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	ensure_language,
	make_attribute,
	make_category,
	make_family,
	make_group,
	make_instance,
	make_item,
	make_listing,
	make_mapping,
	make_model,
	make_offer,
	make_sku,
	make_surface,
	make_system,
)


class TestPIMExternal(PIMTestCase):
	def test_system_and_instance_are_separate_records(self):
		system = make_system("woocommerce", "WooCommerce")
		self.assertEqual(system.system_code, "woocommerce")
		with self.assertRaises(frappe.ValidationError):
			make_instance("orphan", "Orphan", "missing_system")
		with self.assertRaises(frappe.ValidationError):
			make_instance("bad_env", "Bad Env", system.name, environment="Live")
		training = make_instance(
			"woo_training",
			"Woo Training",
			system.name,
			environment="Staging",
			base_url="https://training.example/shop/",
		)
		self.assertEqual(training.base_url, "https://training.example/shop")
		self.assertEqual(training.environment, "Staging")
		production = make_instance(
			"woo_production",
			"Woo Production",
			system.name,
			environment="Production",
			base_url="https://shop.example",
		)
		self.assertEqual(production.environment, "Production")
		with self.assertRaises(frappe.ValidationError):
			make_instance("woo_secret", "Secret", system.name, base_url="https://user:password@shop.example")
		with self.assertRaises(frappe.ValidationError):
			make_instance("woo_ftp", "FTP", system.name, base_url="ftp://files.example")
		system.enabled = 0
		system.save()
		with self.assertRaises(frappe.ValidationError):
			make_instance("woo_new", "New", system.name)

	def test_instance_save_does_not_open_a_url(self):
		import urllib.request

		system = make_system("google_merchant", "Google Merchant", kind="Product Feed")

		def fail_open(*args, **kwargs):
			raise AssertionError("instance save must not open a URL")

		original = urllib.request.urlopen
		urllib.request.urlopen = fail_open
		try:
			make_instance(
				"merchant_ghana",
				"Merchant Ghana",
				system.name,
				environment="Production",
				base_url="https://merchants.example/ghana",
			)
		finally:
			urllib.request.urlopen = original

	def test_audience_seed_and_disable(self):
		self.assertTrue(frappe.db.exists("PIM Audience", "retail"))
		self.assertTrue(frappe.db.exists("PIM Audience", "internal_pos"))
		extra = frappe.get_doc(
			{
				"doctype": "PIM Audience",
				"audience_code": "workshop",
				"audience_name": "Workshop",
				"enabled": 1,
			}
		).insert()
		extra.delete()
		self.assertFalse(frappe.db.exists("PIM Audience", "workshop"))
		retail = frappe.get_doc("PIM Audience", "retail")
		retail.enabled = 0
		retail.save()
		system = make_system("internal_catalogue", "Internal Catalogue", kind="Internal")
		instance = make_instance("internal_dev", "Internal Dev", system.name, environment="Development")
		with self.assertRaises(frappe.ValidationError):
			make_surface("blocked_retail", "Blocked", instance.name, audiences=["retail"])

	def test_surface_belongs_to_one_instance_and_audiences(self):
		system = make_system("woocommerce", "WooCommerce")
		training = make_instance("woo_training", "Woo Training", system.name, environment="Staging")
		production = make_instance(
			"woo_production",
			"Woo Production",
			system.name,
			environment="Production",
		)
		training_b2c = make_surface("training_b2c", "Training B2C", training.name, audiences=["retail"])
		production_b2c = make_surface(
			"production_b2c", "Production B2C", production.name, audiences=["retail"]
		)
		production_b2b = make_surface(
			"production_b2b",
			"Production B2B",
			production.name,
			audiences=["b2b"],
		)
		self.assertEqual(training_b2c.external_instance, training.name)
		self.assertEqual(production_b2c.external_instance, production.name)
		self.assertEqual(production_b2b.external_instance, production.name)
		self.assertNotEqual(production_b2c.external_instance, training_b2c.external_instance)
		production_b2c.append("allowed_audiences", {"audience": "retail"})
		with self.assertRaises(frappe.ValidationError):
			production_b2c.save()
		training.enabled = 0
		training.save()
		with self.assertRaises(frappe.ValidationError):
			make_surface("training_again", "Training Again", training.name, audiences=["retail"])
		draft = make_surface(
			"draft_feed",
			"Draft Feed",
			production.name,
			audiences=[],
			enabled=0,
			surface_kind="Product Feed",
			transactional=0,
		)
		self.assertEqual(draft.enabled, 0)
		with self.assertRaises(frappe.ValidationError):
			draft.enabled = 1
			draft.save()

	def test_mapping_identity_is_instance_scoped(self):
		system = make_system("woocommerce", "WooCommerce")
		training = make_instance("woo_training", "Woo Training", system.name, environment="Staging")
		production = make_instance(
			"woo_production",
			"Woo Production",
			system.name,
			environment="Production",
		)
		surface_a = make_surface("training_b2c", "Training B2C", training.name)
		surface_b = make_surface("production_b2c", "Production B2C", production.name)
		listing_a = self._bare_listing("map_a", surface_a.name)
		listing_b = self._bare_listing("map_b", surface_b.name)
		first = make_mapping(training.name, "PIM Listing", listing_a.name, "410")
		second = make_mapping(production.name, "PIM Listing", listing_a.name, "410")
		self.assertNotEqual(first.internal_mapping_key, second.internal_mapping_key)
		self.assertNotEqual(first.remote_mapping_key, second.remote_mapping_key)
		opaque = make_mapping(
			training.name,
			"PIM Listing",
			listing_b.name,
			"gid://shop/Product/410",
			entity_type="product",
		)
		self.assertEqual(opaque.external_id, "gid://shop/Product/410")
		with self.assertRaises(frappe.ValidationError):
			make_mapping(training.name, "PIM Listing", listing_b.name, "410")
		with self.assertRaises(frappe.ValidationError):
			make_mapping(training.name, "PIM Listing", listing_a.name, "999")
		blank = make_mapping(
			production.name, "PIM Category", self._category("map_cat"), "88", entity_type="category"
		)
		self.assertTrue(blank.internal_mapping_key.endswith("|-"))
		self.assertTrue(blank.remote_mapping_key.endswith("|-"))
		with self.assertRaises(frappe.ValidationError):
			make_mapping(
				production.name,
				"PIM Category",
				self._category("map_cat_b"),
				"88",
				entity_type="category",
			)
		ensure_language("fr-FR", "French (France)")
		french = make_mapping(
			production.name,
			"PIM Category",
			self._category("map_cat_fr"),
			"88",
			entity_type="category",
			locale="fr-FR",
		)
		self.assertIn("fr-FR", french.remote_mapping_key)
		with self.assertRaises(frappe.ValidationError):
			make_mapping(training.name, "Item", listing_a.name, "1", entity_type="product")

	def test_new_doctypes_have_no_secret_fields(self):
		root = Path(__file__).resolve().parents[1] / "pim" / "doctype"
		forbidden = ("password", "secret", "token", "api_key", "consumer_secret", "private_key")
		folders = (
			"pim_external_system",
			"pim_external_instance",
			"pim_audience",
			"pim_sales_surface",
			"pim_listing",
			"pim_external_entity_mapping",
		)
		for folder in folders:
			document = json.loads((root / folder / f"{folder}.json").read_text(encoding="utf-8"))
			names = " ".join(field.get("fieldname", "") for field in document["fields"])
			for word in forbidden:
				self.assertNotIn(word, names, folder)

	def _bare_listing(self, code, surface):
		group = make_group(f"{code}_group", "Map")
		note = make_attribute(f"{code}_note", "Note", group.name, "Text")
		family = make_family(f"{code}_family", "Map", [{"attribute": note.name}])
		model = make_model(code, code, family.name, [{"attribute": note.name, "value_text": "Standard"}])
		item = make_item(code.upper(), item_name=code)
		sku = make_sku(model.name, item.name)
		offer = make_offer(f"{code}-each", sku.name, "Each", quantity=1)
		return make_listing(offer.name, surface, audiences=["retail"])

	def _category(self, code):
		return make_category(code, code).name
