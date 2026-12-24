# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The lasting id of a product, a version and a pack (D54): given once, never copied, never changed."""

import uuid

import frappe

from cetech_pim.api import canonical_json, lasting_ids, payload_hash
from cetech_pim.patches.v0_34 import give_lasting_ids
from cetech_pim.publication.contract import build_publication_contract
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	make_attribute,
	make_catalogue_complete,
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
)


class TestLastingIds(PIMTestCase):
	def setUp(self):
		super().setUp()
		note = make_attribute("li_note", "Note", make_group("li_group", "Lasting ids").name, "Text")
		family = make_family("li_family", "Lasting Ids", [{"attribute": note.name}])
		self.product = make_model(
			"li_model", "Lasting Ids", family.name, [{"attribute": note.name, "value_text": "x"}]
		)
		self.version = make_sku(self.product.name, make_item("LI-ITEM-1", item_name="Lasting ids").name)
		self.pack = make_offer("LI-OFFER-1", self.version.name, "Single", quantity=1)
		self.records = (self.product, self.version, self.pack)

	def make_listing(self):
		instance = make_instance("li_store_live", "Store", make_system("li_store", "Store").name)
		surface = make_surface("li_surface", "Shop", instance.name)
		return make_listing(self.pack.name, surface.name, audiences=["retail"]).name

	def stored(self, doc):
		return frappe.db.get_value(doc.doctype, doc.name, "lasting_id")

	def test_each_record_gets_its_own_version_7_id(self):
		ids = [self.stored(doc) for doc in self.records]
		self.assertEqual([uuid.UUID(value).version for value in ids], [7, 7, 7])
		self.assertEqual(len(set(ids)), 3)

	def test_an_id_is_not_changed_or_emptied(self):
		for doc in self.records:
			given = self.stored(doc)
			for value in (str(uuid.uuid7()), "", None):
				with self.subTest(doctype=doc.doctype, value=value):
					fresh = frappe.get_doc(doc.doctype, doc.name)
					fresh.lasting_id = value
					fresh.save()
					self.assertEqual(self.stored(doc), given)

	def test_a_copy_gets_its_own_id_also_when_one_is_sent(self):
		copy = frappe.copy_doc(self.product)
		self.assertEqual(copy.lasting_id, self.product.lasting_id)
		copy.update({"product_model_code": "li_copy", "product_name": "Lasting Ids Again"})
		copy.insert()
		self.assertNotEqual(self.stored(copy), self.stored(self.product))
		for doc in self.records:
			field = frappe.get_meta(doc.doctype).get_field("lasting_id")
			self.assertTrue(field.no_copy and field.read_only and field.unique, doc.doctype)

	def test_a_renamed_version_keeps_its_id(self):
		given = self.stored(self.version)
		name = frappe.rename_doc("PIM SKU", self.version.name, "LI-RENAMED")
		self.assertEqual(frappe.db.get_value("PIM SKU", name, "lasting_id"), given)

	def test_existing_records_get_an_id_once_and_are_not_marked_as_changed(self):
		kept = self.stored(self.pack)
		for doc in (self.product, self.version):
			frappe.db.set_value(doc.doctype, doc.name, "lasting_id", None, update_modified=False)
		before = [frappe.db.get_value(doc.doctype, doc.name, "modified") for doc in self.records]
		give_lasting_ids.execute()
		given = [self.stored(doc) for doc in self.records]
		self.assertTrue(all(given))
		self.assertEqual(given[2], kept)
		give_lasting_ids.execute()
		self.assertEqual([self.stored(doc) for doc in self.records], given)
		self.assertEqual(
			[frappe.db.get_value(doc.doctype, doc.name, "modified") for doc in self.records], before
		)

	def test_the_store_app_reads_the_three_ids_of_a_listing(self):
		listing = self.make_listing()
		product, version, pack = (self.stored(doc) for doc in self.records)
		self.assertEqual(
			lasting_ids([listing, "not here"]),
			{listing: {"product": product, "version": version, "pack": pack}, "not here": None},
		)
		self.assertEqual(lasting_ids([]), {})

	def test_the_sealed_copy_does_not_hold_it(self):
		make_catalogue_complete(self.product)
		listing = self.make_listing()
		payload = build_publication_contract(listing)
		text, sealed = canonical_json(payload), payload_hash(payload)
		for doc in self.records:
			self.assertNotIn(self.stored(doc), text)
			frappe.db.set_value(doc.doctype, doc.name, "lasting_id", None, update_modified=False)
		self.assertEqual(payload_hash(build_publication_contract(listing)), sealed)
