# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The store app's one kind of Sync Log line, and the refusals that stay as they were."""

import frappe

from cetech_pim.publication.sync_log import (
	LOCAL_EVENTS,
	STORE_APP_EVENT,
	append_store_app_line,
	append_sync_log,
)
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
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
)

LOG = "PIM Sync Log"
RESERVED = ("Create", "Update", "Media Export", "Reconcile", "Webhook")


class TestStoreAppLine(PIMTestCase):
	def setUp(self):
		super().setUp()
		system = make_system("synclog_shop", "Sync Log Shop")
		self.store = make_instance("synclog_staging", "Sync Log Staging", system.name).name
		self.surface = make_surface("synclog_retail", "Sync Log Retail", self.store).name

	def test_the_store_app_line_is_written_with_the_store_the_listing_and_what_was_done(self):
		listing = self._listing("synclog_drill")
		row = append_store_app_line(
			external_instance=self.store,
			external_entity_type="product",
			external_id="4567",
			listing=listing,
			sales_surface=self.surface,
			correlation_id="c" * 32,
		)
		saved = frappe.get_doc(LOG, row.name)
		self.assertEqual((saved.event_type, saved.status), (STORE_APP_EVENT, "Succeeded"))
		self.assertEqual(saved.direction, "Outbound")
		self.assertEqual((saved.external_instance, saved.sales_surface), (self.store, self.surface))
		self.assertEqual(saved.listing, listing)
		self.assertEqual((saved.external_entity_type, saved.external_id), ("product", "4567"))
		self.assertEqual(saved.correlation_id, "c" * 32)
		self.assertIn(STORE_APP_EVENT, frappe.get_meta(LOG).get_field("event_type").options.split("\n"))
		# A written line stays as it was, as every other Sync Log line does.
		saved.external_id = "9999"
		with self.assertRaises(frappe.ValidationError):
			saved.save()

	def test_a_line_about_a_product_with_choices_needs_no_listing(self):
		row = append_store_app_line(
			external_instance=self.store, external_entity_type="product", external_id="500"
		)
		self.assertIsNone(frappe.db.get_value(LOG, row.name, "listing"))

	def test_the_store_app_line_names_the_store_and_the_record_at_the_store(self):
		for missing in ("external_instance", "external_entity_type", "external_id"):
			values = {
				"external_instance": self.store,
				"external_entity_type": "variation",
				"external_id": "77",
			}
			values[missing] = " " if missing != "external_instance" else None
			with self.assertRaises(frappe.ValidationError, msg=missing):
				append_store_app_line(**values)

	def test_other_apps_create_and_update_are_still_refused(self):
		self.assertEqual(
			LOCAL_EVENTS,
			{
				"Preflight",
				"Snapshot Prepared",
				"Snapshot Reused",
				"Identity Recorded",
				"Dry Run",
				"Validation Failed",
				"Provider Plan Prepared",
				"Provider Plan Blocked",
			},
		)
		self.assertNotIn(STORE_APP_EVENT, LOCAL_EVENTS)
		before = frappe.db.count(LOG)
		for kind in RESERVED:
			with self.assertRaises(frappe.ValidationError, msg=kind):
				append_sync_log(event_type=kind, status="Succeeded", external_instance=self.store)
			with self.assertRaises(frappe.ValidationError, msg=kind):
				self._row(kind, "Succeeded").insert(ignore_permissions=True)
		self.assertEqual(frappe.db.count(LOG), before)

	def test_the_store_app_kind_goes_only_through_its_own_door_and_only_as_confirmed(self):
		with self.assertRaises(frappe.ValidationError):
			append_sync_log(event_type=STORE_APP_EVENT, status="Succeeded", external_instance=self.store)
		for status in ("Prepared", "Failed", "Skipped"):
			with self.assertRaises(frappe.ValidationError, msg=status):
				self._row(STORE_APP_EVENT, status).insert(ignore_permissions=True)

	def test_local_events_are_written_as_before(self):
		row = append_sync_log(event_type="Preflight", status="Succeeded", external_instance=self.store)
		self.assertEqual(frappe.db.get_value(LOG, row.name, "event_type"), "Preflight")

	def _row(self, event_type, status):
		return frappe.get_doc(
			{
				"doctype": LOG,
				"correlation_id": frappe.generate_hash(length=32),
				"direction": "Outbound",
				"event_type": event_type,
				"status": status,
				"external_instance": self.store,
				"external_entity_type": "product",
				"external_id": "1",
			}
		)

	def _listing(self, code):
		group = make_group(f"{code}_group", "Sync Log")
		note = make_attribute(f"{code}_note", "Note", group.name, "Text")
		family = make_family(f"{code}_family", "Sync Log", [{"attribute": note.name}])
		model = make_model(code, code, family.name, [{"attribute": note.name, "value_text": "Standard"}])
		item = make_item(code.upper(), item_name=code)
		sku = make_sku(model.name, item.name)
		offer = make_offer(f"{code}-each", sku.name, "Each", quantity=1)
		return make_listing(offer.name, self.surface, audiences=["retail"]).name
