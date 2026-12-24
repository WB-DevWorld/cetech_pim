# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import json
import socket
import urllib.request

import frappe
from frappe.model.workflow import apply_workflow

import cetech_pim
from cetech_pim.publication import CONTRACT_NAME, CONTRACT_VERSION
from cetech_pim.publication.canonical import canonical_json, payload_hash
from cetech_pim.publication.contract import build_publication_contract
from cetech_pim.publication.identity import record_external_identity
from cetech_pim.publication.preflight import dry_run_publication, preflight_publication
from cetech_pim.publication.snapshots import (
	current_payload_hash,
	prepare_publication_snapshot,
	publication_changed,
	snapshot_is_current,
)
from cetech_pim.publication.sync_log import LOCAL_STATUSES, safe_error_message
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	ensure_language,
	ensure_measured_uom,
	make_application,
	make_attribute,
	make_category,
	make_family,
	make_group,
	make_instance,
	make_item,
	make_listing,
	make_localized_content,
	make_media_asset,
	make_model,
	make_offer,
	make_offer_logistics,
	make_private_file,
	make_product_media,
	make_sku,
	make_sku_logistics,
	make_surface,
	make_system,
	make_user,
)

FORBIDDEN_KEYS = {
	"selling_price",
	"retail_price",
	"wholesale_price",
	"dealer_price",
	"cost",
	"valuation",
	"discount",
	"actual_qty",
	"projected_qty",
	"warehouse_qty",
	"available_stock",
	"debit",
	"credit",
	"base_url",
	"file_url",
	"erp_weight_per_unit",
	"erp_weight_uom",
	"generated_at",
	"last_quality_evaluation",
}


class TestPublicationContract(PIMTestCase):
	def test_eligible_listing_builds_a_provider_neutral_contract(self):
		built = self._approved("pump")
		payload = build_publication_contract(built["listing"].name)
		text = canonical_json(payload)
		self.assertEqual(payload["contract"]["contract_name"], CONTRACT_NAME)
		self.assertEqual(payload["contract"]["contract_version"], "1.5")
		self.assertNotEqual(CONTRACT_VERSION, cetech_pim.__version__)
		self.assertEqual(
			set(payload),
			{
				"contract",
				"target",
				"listing",
				"product",
				"offer",
				"content",
				"taxonomy",
				"attributes",
				"variant",
				"identity",
				"media",
				"logistics",
				"erp_reference",
				# Contract 1.4: the language of the names, and those that fell back to English.
				"names",
			},
		)
		self.assertEqual(payload["target"]["external_instance_code"], built["instance"].instance_code)
		self.assertEqual(payload["target"]["environment"], "Staging")
		self.assertEqual(payload["target"]["sales_surface_code"], built["surface"].surface_code)
		self.assertEqual(payload["target"]["locale"], "fr-FR")
		self.assertEqual(payload["target"]["audiences"], ["dealer", "retail"])
		self.assertEqual(payload["product"]["product_model_code"], built["model"].product_model_code)
		self.assertEqual(payload["product"]["family_code"], built["family"].family_code)
		self.assertEqual(payload["offer"]["offer_code"], built["offer"].offer_code)
		self.assertEqual(payload["offer"]["quantity"], 1.0)
		self.assertEqual(payload["content"]["title"], "Pompe Silverine")
		self.assertNotEqual(payload["content"]["title"], "Silverine water pump")
		self.assertEqual(payload["content"]["benefits"], ["Cuts clean", "Starts first"])
		self.assertEqual(payload["taxonomy"]["primary_category_code"], "pump_pumps")
		self.assertEqual(
			[node["category_code"] for node in payload["taxonomy"]["primary_category_path"]],
			["pump_tools", "pump_pumps"],
		)
		self.assertEqual(
			[row["category_code"] for row in payload["taxonomy"]["additional_categories"]],
			["pump_spare"],
		)
		self.assertEqual(
			[row["application_code"] for row in payload["taxonomy"]["applications"]],
			["pump_farm", "pump_home"],
		)
		typed = {row["attribute_code"]: row for row in payload["attributes"]}
		self.assertEqual(type(typed[f"{built['code']}_count"]["value"]), int)
		self.assertEqual(typed[f"{built['code']}_count"]["value"], 0)
		self.assertEqual(type(typed[f"{built['code']}_zero"]["value"]), float)
		self.assertEqual(typed[f"{built['code']}_zero"]["value"], 0.0)
		self.assertIs(typed[f"{built['code']}_flag"]["value"], False)
		self.assertEqual(
			[row["attribute_code"] for row in payload["attributes"]],
			[
				f"{built['code']}_count",
				f"{built['code']}_flag",
				f"{built['code']}_voltage",
				f"{built['code']}_zero",
			],
		)
		self.assertEqual(
			[row["media_role"] for row in payload["media"]], ["alternate_image", "primary_image"]
		)
		self.assertTrue(all(row["export_required"] and row["is_private"] for row in payload["media"]))
		self.assertNotIn("/home/", text)
		self.assertNotIn("/private/files", text)
		private = frappe.db.get_value("File", built["primary_file"], "is_private")
		self.assertEqual(int(private), 1)
		self.assertEqual(payload["logistics"]["sku"]["length"], 12.5)
		self.assertEqual(payload["logistics"]["offer"]["gross_weight"], 4.2)
		self.assertEqual(payload["logistics"]["offer"]["fragile"], False)
		self.assertEqual(payload["erp_reference"]["item_code"], built["item"].item_code)
		self.assertEqual(payload["erp_reference"]["stock_uom"], built["offer"].base_uom)
		sku_code = frappe.db.get_value("PIM SKU", built["sku"].name, "sku_code")
		self.assertRegex(sku_code, r"^PIM-\d{6}$")
		self.assertEqual(
			payload["identity"],
			{"sku_code": sku_code, "store_sku": sku_code, "pack_unit": None, "single_unit": True},
		)
		self.assertFalse(_keys(payload) & FORBIDDEN_KEYS)

	def test_same_state_is_byte_stable_and_ignores_operational_noise(self):
		built = self._approved("stable")
		listing = built["listing"].name
		first = canonical_json(build_publication_contract(listing))
		self._swap_child_idx("PIM Product Attribute Value", "parent", built["model"].name)
		self._swap_child_idx("PIM Listing Audience", "parent", listing)
		self._swap_child_idx("PIM Product Media", "product_model", built["model"].name)
		second = canonical_json(build_publication_contract(listing))
		self.assertEqual(first, second)
		self.assertEqual(payload_hash(first), payload_hash(second))
		frappe.db.set_value(
			"PIM Product Model",
			built["model"].name,
			"last_quality_evaluation",
			frappe.utils.now(),
			update_modified=False,
		)
		issue = frappe.db.get_value(
			"PIM Quality Issue",
			{"entity_doctype": "PIM Product Model", "entity_name": built["model"].name},
			"name",
		)
		if issue:
			frappe.db.set_value(
				"PIM Quality Issue", issue, "last_seen", frappe.utils.now(), update_modified=False
			)
		frappe.get_doc("PIM Listing", listing).add_comment("Comment", "Desk note")
		self.assertEqual(canonical_json(build_publication_contract(listing)), first)
		snapshot = prepare_publication_snapshot(listing)
		self.assertNotIn(str(snapshot.generated_on), snapshot.canonical_payload)
		self._item_price(built["item"])
		self._stock(built["item"])
		self.assertEqual(current_payload_hash(listing), snapshot.payload_hash)
		self.assertFalse(publication_changed(listing))

	def test_material_catalogue_changes_change_the_hash(self):
		built = self._approved("delta")
		listing = built["listing"].name
		before = current_payload_hash(listing)
		content = frappe.get_doc(
			"PIM Localized Content",
			{"product_model": built["model"].name, "locale": "fr-FR"},
		)
		content.title = "Pompe revue"
		content.save()
		self.assertNotEqual(payload_hash(canonical_json(build_publication_contract(listing))), before)
		content.title = "Pompe Silverine"
		content.save()
		self.assertEqual(payload_hash(canonical_json(build_publication_contract(listing))), before)
		value = frappe.get_doc(
			"PIM Product Attribute Value",
			{"parent": built["model"].name, "attribute": f"{built['code']}_voltage"},
		)
		value.value_decimal = 110
		value.save()
		changed = payload_hash(canonical_json(build_publication_contract(listing)))
		self.assertNotEqual(changed, before)
		value.value_decimal = 240
		value.save()
		offer = frappe.get_doc("PIM Sellable Offer", built["offer"].name)
		# The listing is approved, so the offer's quantity can no longer change (its Store SKU
		# is fixed). Its label still can, and is part of the payload.
		offer.display_label = "Carton"
		offer.save()
		self.assertNotEqual(payload_hash(canonical_json(build_publication_contract(listing))), before)

	def test_snapshot_requires_eligibility_and_cannot_be_forged(self):
		built = self._catalogue("open")
		listing = make_listing(
			built["offer"].name,
			built["surface"].name,
			locale="fr-FR",
			audiences=["dealer", "retail"],
		)
		with self.assertRaises(frappe.ValidationError):
			prepare_publication_snapshot(listing.name)
		self.assertFalse(frappe.db.exists("PIM Publication Snapshot", {"listing": listing.name}))
		editor, reviewer, manager = built["people"]
		built["model"] = self._approve(
			frappe.get_doc("PIM Product Model", built["model"].name),
			editor,
			reviewer,
			manager,
		)
		approved = self._approve_listing(listing, editor, reviewer, manager)
		forged = frappe.get_doc(
			{
				"doctype": "PIM Publication Snapshot",
				"listing": approved.name,
				"payload_hash": "deadbeef",
				"canonical_payload": "{}",
				"idempotency_key": "forged",
			}
		)
		forged.insert(ignore_permissions=True)
		self.assertEqual(forged.payload_hash, current_payload_hash(approved.name))
		self.assertNotEqual(forged.canonical_payload, "{}")
		self.assertEqual(int(forged.product_approved_revision), int(built["model"].approved_revision))
		forged.reload()
		forged.payload_hash = "deadbeef"
		with self.assertRaises(frappe.ValidationError):
			forged.save()
		editor, _reviewer, manager = self._people("snap")
		frappe.set_user(editor.name)
		try:
			self.assertFalse(frappe.has_permission("PIM Publication Snapshot", "create", user=editor.name))
			self.assertFalse(frappe.has_permission("PIM Publication Snapshot", "write", user=editor.name))
			with self.assertRaises(frappe.PermissionError):
				prepare_publication_snapshot(approved.name)
		finally:
			frappe.set_user("Administrator")
		self.assertTrue(frappe.has_permission("PIM Publication Snapshot", "create", user=manager.name))
		again = prepare_publication_snapshot(approved.name)
		self.assertEqual(again.name, forged.name)
		self.assertEqual(frappe.db.count("PIM Publication Snapshot", {"listing": approved.name}), 1)

	def test_same_bytes_under_a_new_approval_get_a_new_snapshot(self):
		built = self._approved("prov")
		first = prepare_publication_snapshot(built["listing"].name)
		editor, reviewer, manager = built["people"]
		model = self._act(frappe.get_doc("PIM Product Model", built["model"].name), "Reopen", manager.name)
		model.lifecycle_status = "Discontinued"
		model.save()
		model = self._approve(model, editor, reviewer, manager)
		self.assertEqual(current_payload_hash(built["listing"].name), first.payload_hash)
		self.assertFalse(publication_changed(built["listing"].name))
		second = prepare_publication_snapshot(built["listing"].name)
		self.assertNotEqual(second.name, first.name)
		self.assertEqual(second.payload_hash, first.payload_hash)
		self.assertEqual(second.idempotency_key, first.idempotency_key)
		self.assertGreater(int(second.product_approved_revision), int(first.product_approved_revision))
		self.assertFalse(snapshot_is_current(first.name))
		self.assertTrue(snapshot_is_current(second.name))
		first.reload()
		self.assertEqual(first.canonical_payload, second.canonical_payload)

	def test_new_approved_copy_keeps_the_old_snapshot(self):
		built = self._approved("copy")
		first = prepare_publication_snapshot(built["listing"].name)
		stored = first.canonical_payload
		editor, reviewer, manager = built["people"]
		self._act(frappe.get_doc("PIM Product Model", built["model"].name), "Reopen", manager.name)
		content = frappe.get_doc(
			"PIM Localized Content",
			{"product_model": built["model"].name, "locale": "fr-FR"},
		)
		content.title = "Pompe neuve"
		content.save()
		self._approve(frappe.get_doc("PIM Product Model", built["model"].name), editor, reviewer, manager)
		self.assertTrue(publication_changed(built["listing"].name))
		second = dry_run_publication(built["listing"].name)
		self.assertNotEqual(second.payload_hash, first.payload_hash)
		self.assertNotEqual(second.snapshot, first.name)
		first.reload()
		self.assertEqual(first.canonical_payload, stored)
		self.assertFalse(snapshot_is_current(first.name))
		self.assertTrue(snapshot_is_current(second.snapshot))

	def test_snapshot_does_not_change_review_or_catalogue_state(self):
		built = self._approved("quiet")
		before = self._review_state(built)
		prepare_publication_snapshot(built["listing"].name)
		self.assertEqual(self._review_state(built), before)
		dry_run_publication(built["listing"].name)
		self.assertEqual(self._review_state(built), before)

	def test_training_and_production_targets_stay_distinct(self):
		built = self._catalogue("lane")
		production = self._production_target("lane")
		training_listing = self._approve_pair(built)
		prod_listing = make_listing(
			built["offer"].name,
			production["surface"].name,
			locale="fr-FR",
			audiences=["dealer", "retail"],
		)
		editor, reviewer, manager = built["people"]
		prod_listing = self._approve_listing(prod_listing, editor, reviewer, manager)
		left = build_publication_contract(training_listing.name)
		right = build_publication_contract(prod_listing.name)
		self.assertEqual(left["product"], right["product"])
		self.assertEqual(left["content"], right["content"])
		self.assertNotEqual(left["target"], right["target"])
		self.assertNotEqual(payload_hash(canonical_json(left)), payload_hash(canonical_json(right)))
		training = prepare_publication_snapshot(training_listing.name)
		live = prepare_publication_snapshot(prod_listing.name)
		self.assertNotEqual(training.idempotency_key, live.idempotency_key)
		self.assertEqual(production["instance"].environment, "Production")
		self.assertEqual(production["instance"].outbound_mode, "Disabled")

	def test_external_identity_is_local_and_instance_scoped(self):
		built = self._approved("map")
		listing = built["listing"].name
		preview = preflight_publication(listing)
		self.assertEqual(preview.remote_identity_state, "Unmapped")
		self.assertFalse(preview.existing_external_mapping)
		snapshot = prepare_publication_snapshot(listing)
		self.assertTrue(snapshot.name)
		production = self._production_target("map")
		before_hash = snapshot.payload_hash
		first = record_external_identity(
			built["instance"].name,
			"PIM Listing",
			listing,
			"410",
			locale="fr-FR",
		)
		repeat = record_external_identity(
			built["instance"].name,
			"PIM Listing",
			listing,
			"410",
			locale="fr-FR",
		)
		self.assertEqual(repeat.name, first.name)
		other = record_external_identity(
			production["instance"].name,
			"PIM Listing",
			listing,
			"410",
			locale="fr-FR",
		)
		self.assertNotEqual(other.name, first.name)
		with self.assertRaises(frappe.ValidationError):
			record_external_identity(
				built["instance"].name,
				"PIM Listing",
				listing,
				"411",
				locale="fr-FR",
			)
		second_offer = make_offer(f"{built['code']}-box", built["sku"].name, "Box", quantity=2)
		other_listing = make_listing(
			second_offer.name,
			built["surface"].name,
			locale="fr-FR",
			audiences=["retail"],
		)
		with self.assertRaises(frappe.ValidationError):
			record_external_identity(
				built["instance"].name,
				"PIM Listing",
				other_listing.name,
				"410",
				locale="fr-FR",
			)
		mapped = preflight_publication(listing)
		self.assertEqual(mapped.remote_identity_state, "Mapped")
		self.assertEqual(current_payload_hash(listing), before_hash)

	def test_store_adapters_come_from_installed_apps_and_the_pim_names_none(self):
		from unittest.mock import patch

		import cetech_pim.hooks as hooks
		from cetech_pim.publication import adapter

		self.assertFalse(hasattr(hooks, adapter.HOOK))
		with self.assertRaises(KeyError):
			adapter.get_adapter("not-a-provider")
		# A store app registers its adapter by a dotted path in its own hooks.
		registered = {"example_store": ["cetech_pim.tests.test_publication.ExampleAdapter"]}
		with patch.object(adapter.frappe, "get_hooks", return_value=registered) as get_hooks:
			self.assertEqual(
				adapter.registered_adapters(),
				{"example_store": "cetech_pim.tests.test_publication.ExampleAdapter"},
			)
			built = adapter.get_adapter("example_store")
			get_hooks.assert_called_with(adapter.HOOK)
		self.assertIsInstance(built, ExampleAdapter)
		self.assertEqual(built.to_provider_document({"payload": 1}), {"seen": {"payload": 1}})

	def test_dry_run_and_sync_log_stay_local(self):
		built = self._approved("dry")
		listing = built["listing"].name
		file_private = frappe.db.get_value("File", built["primary_file"], "is_private")
		mappings = frappe.db.count("PIM External Entity Mapping")
		result = self._without_network(lambda: dry_run_publication(listing))
		self.assertEqual(result.contract_version, "1.5")
		self.assertEqual(result.environment, "Staging")
		self.assertEqual(result.target, built["instance"].name)
		self.assertEqual(result.remote_identity_state, "Unmapped")
		self.assertGreater(result.private_media_count, 0)
		self.assertTrue(result.warnings)
		reused = self._without_network(lambda: dry_run_publication(listing))
		self.assertEqual(reused.snapshot, result.snapshot)
		self.assertEqual(frappe.db.get_value("File", built["primary_file"], "is_private"), file_private)
		self.assertEqual(frappe.db.count("PIM External Entity Mapping"), mappings)
		events = set(frappe.get_all("PIM Sync Log", filters={"listing": listing}, pluck="event_type"))
		self.assertIn("Preflight", events)
		self.assertIn("Dry Run", events)
		self.assertIn("Snapshot Prepared", events)
		self.assertIn("Snapshot Reused", events)
		self.assertFalse(events & {"Create", "Update", "Webhook"})
		statuses = set(frappe.get_all("PIM Sync Log", filters={"listing": listing}, pluck="status"))
		self.assertTrue(statuses <= LOCAL_STATUSES)
		status_options = frappe.get_meta("PIM Sync Log").get_field("status").options.split("\n")
		self.assertNotIn("Published", status_options)
		preflight = frappe.db.get_value(
			"PIM Sync Log",
			{"listing": listing, "event_type": "Preflight"},
			["status", "error_message"],
			as_dict=True,
		)
		self.assertEqual(preflight.status, "Succeeded")
		thin = self._thin_listing("dryfail")
		with self.assertRaises(frappe.ValidationError):
			dry_run_publication(thin.name)
		failed = frappe.db.get_value(
			"PIM Sync Log",
			{"listing": thin.name, "event_type": "Validation Failed"},
			["status", "error_code", "error_message"],
			as_dict=True,
		)
		self.assertEqual(failed.status, "Failed")
		self.assertEqual(failed.error_code, "not_eligible")
		self.assertNotIn("password", (failed.error_message or "").lower())
		self.assertEqual(
			safe_error_message("bearer secret token"),
			"Failure recorded without remote diagnostic detail.",
		)
		row = frappe.get_doc("PIM Sync Log", {"listing": listing, "event_type": "Dry Run"})
		row.error_message = "changed"
		with self.assertRaises(frappe.ValidationError):
			row.save()
		editor, _reviewer, _manager = self._people("log")
		self.assertFalse(frappe.has_permission("PIM Sync Log", "write", user=editor.name))
		self.assertNotEqual(row.doctype, "PIM Publication Snapshot")

	def test_outbound_mode_does_not_transmit_and_erp_rows_stay_put(self):
		fresh = make_instance(
			"mode_dev", "Mode", make_system("mode_sys", "Mode").name, environment="Development"
		)
		self.assertEqual(fresh.outbound_mode, "Disabled")
		production = self._production_target("mode")
		self.assertEqual(production["instance"].outbound_mode, "Disabled")
		built = self._approved("erp")
		listing = built["listing"].name
		before = self._erp(built["item"])
		self._without_network(lambda: prepare_publication_snapshot(listing))
		self.assertEqual(self._erp(built["item"]), before)
		instance = frappe.get_doc("PIM External Instance", built["instance"].name)
		instance.outbound_mode = "Dry Run"
		instance.save()
		self._without_network(lambda: dry_run_publication(listing))
		instance.outbound_mode = "Live"
		instance.save()
		self._without_network(lambda: dry_run_publication(listing))
		self.assertEqual(instance.outbound_mode, "Live")
		self.assertEqual(self._erp(built["item"]), before)

	def test_the_confirmed_google_category_is_in_the_snapshot_and_a_proposal_is_not(self):
		from cetech_pim.publication.contract import google_product_category
		from cetech_pim.services.google_categories import ensure_google_categories, propose

		ensure_google_categories()
		built = self._catalogue("gpc")
		model = frappe.get_doc("PIM Product Model", built["model"].name)
		model.google_category = "1169"
		model.save()
		built["listing"] = self._approve_pair(built)
		payload = build_publication_contract(built["listing"].name)
		self.assertEqual(payload["contract"]["contract_version"], "1.5")
		expected = {
			"id": 1169,
			"path": "Hardware > Tools > Anvils",
			"path_fr": "Quincaillerie > Outils > Enclumes",
		}
		self.assertEqual(payload["product"]["google_product_category"], expected)
		self.assertIs(type(payload["product"]["google_product_category"]["id"]), int)
		snapshot = prepare_publication_snapshot(built["listing"].name)
		self.assertEqual(snapshot.contract_version, "1.5")
		self.assertEqual(google_product_category(snapshot.canonical_payload), expected)
		self.assertIn('"google_product_category":{"id":1169,', snapshot.canonical_payload)

		# Only proposed: the payload says null, and the proposal changes nothing that was sealed.
		other = self._catalogue("gpp")
		propose(other["model"].name, "1219", "AI proposal")
		other["listing"] = self._approve_pair(other)
		payload = build_publication_contract(other["listing"].name)
		self.assertIn("google_product_category", payload["product"])
		self.assertIsNone(payload["product"]["google_product_category"])
		self.assertIsNone(google_product_category(payload))
		sealed = prepare_publication_snapshot(other["listing"].name)
		propose(other["model"].name, "2208", "AI proposal")
		self.assertTrue(snapshot_is_current(sealed.name))

	def test_snapshots_made_under_contracts_1_0_to_1_3_are_still_read(self):
		from cetech_pim.publication.contract import google_product_category
		from cetech_pim.publication.snapshots import latest_snapshot
		from cetech_pim.services.google_categories import ensure_google_categories

		ensure_google_categories()
		built = self._catalogue("oldc")
		model = frappe.get_doc("PIM Product Model", built["model"].name)
		model.google_category = "1219"
		model.save()
		built["listing"] = self._approve_pair(built)
		listing = built["listing"].name
		current = json.loads(canonical_json(build_publication_contract(listing)))
		old_names = []
		for index, version in enumerate(("1.0", "1.1", "1.2", "1.3")):
			payload = _older_payload(current, version)
			self.assertNotIn("google_product_category", payload["product"])
			text = canonical_json(payload)
			name = f"PIM-SNAP-OLD{index}"
			frappe.db.sql(
				"""
				insert into `tabPIM Publication Snapshot`
					(name, creation, modified, modified_by, owner, docstatus, idx, naming_series,
					listing, product_model, sellable_offer, sales_surface, external_instance, locale,
					contract_version, payload_hash, idempotency_key, snapshot_key, canonical_payload,
					product_editorial_revision, product_approved_revision, listing_editorial_revision,
					listing_approved_revision, generated_by, generated_on)
				values (%(name)s, %(on)s, %(on)s, 'Administrator', 'Administrator', 0, 0, 'PIM-SNAP-.#####',
					%(listing)s, %(product)s, %(offer)s, %(surface)s, %(instance)s, 'fr-FR',
					%(version)s, %(hash)s, %(hash)s, %(key)s, %(text)s, 1, 1, 1, 1, 'Administrator', %(on)s)
				""",
				{
					"name": name,
					"on": f"2026-11-0{index + 1} 10:00:00",
					"listing": listing,
					"product": built["model"].name,
					"offer": built["offer"].name,
					"surface": built["surface"].name,
					"instance": built["instance"].name,
					"version": version,
					"hash": payload_hash(text),
					"key": f"{listing}|{version}|{payload_hash(text)}|1|1",
					"text": text,
				},
			)
			old_names.append(name)
		for name in old_names:
			old = frappe.get_doc("PIM Publication Snapshot", name)
			payload = frappe.parse_json(old.canonical_payload)
			self.assertEqual(payload["contract"]["contract_version"], old.contract_version)
			self.assertEqual(payload["content"]["title"], "Pompe Silverine")
			# An older copy is read as having no Google category, and as out of date, not as broken.
			self.assertIsNone(google_product_category(old.canonical_payload))
			self.assertIsNone(google_product_category(payload))
			self.assertFalse(snapshot_is_current(old))
			# A sealed copy stays as it was made.
			old.contract_version = "1.4"
			with self.assertRaises(frappe.ValidationError):
				old.save()
		self.assertEqual(latest_snapshot(listing).name, old_names[-1])
		self.assertTrue(publication_changed(listing))
		fresh = prepare_publication_snapshot(listing)
		self.assertEqual(fresh.contract_version, "1.5")
		self.assertTrue(snapshot_is_current(fresh))
		self.assertEqual(google_product_category(fresh.canonical_payload)["id"], 1219)
		self.assertEqual(latest_snapshot(listing).name, fresh.name)

	def _approved(self, code):
		built = self._catalogue(code)
		built["listing"] = self._approve_pair(built)
		built["model"].reload()
		return built

	def _catalogue(self, code):
		ensure_language("fr-FR", "French (France)")
		group = make_group(f"{code}_group", code)
		voltage = make_attribute(f"{code}_voltage", "Voltage", group.name, "Decimal")
		count = make_attribute(f"{code}_count", "Count", group.name, "Integer")
		zero = make_attribute(f"{code}_zero", "Zero", group.name, "Decimal")
		flag = make_attribute(f"{code}_flag", "Flag", group.name, "Boolean")
		family = make_family(
			f"{code}_family",
			code,
			[
				{"attribute": count.name, "sort_order": 10},
				{"attribute": flag.name, "sort_order": 20},
				{"attribute": voltage.name, "required": 1, "sort_order": 30},
				{"attribute": zero.name, "sort_order": 40},
			],
		)
		model = make_model(
			code,
			"Silverine water pump",
			family.name,
			[
				{"attribute": zero.name, "value_decimal": 0},
				{"attribute": voltage.name, "value_decimal": 240},
				{"attribute": flag.name, "value_boolean": 0},
				{"attribute": count.name, "value_integer": 0},
			],
			manufacturer_model=code.upper(),
		)
		parent = make_category(f"{code}_tools", "Tools", is_group=1)
		child = make_category(f"{code}_pumps", "Pumps", parent=parent.name)
		extra = make_category(f"{code}_spare", "Spare")
		home = make_application(f"{code}_home", "Home")
		farm = make_application(f"{code}_farm", "Farm")
		model.primary_category = child.name
		model.append("additional_categories", {"category": extra.name})
		model.append("applications", {"application": farm.name})
		model.append("applications", {"application": home.name})
		model.save()
		item = make_item(code.upper(), item_name=code)
		sku = make_sku(model.name, item.name)
		offer = make_offer(f"{code}-each", sku.name, "Each", quantity=1)
		centimeter = ensure_measured_uom("Centimeter", "Length")
		kilogram = ensure_measured_uom("Kg", "Weight")
		make_sku_logistics(sku.name, length=12.5, width=8, height=6, dimension_uom=centimeter)
		make_offer_logistics(
			offer.name,
			package_length=20,
			package_width=10,
			package_height=8,
			dimension_uom=centimeter,
			gross_weight=4.2,
			weight_uom=kilogram,
			fragile=0,
			fulfillment_class="Freight",
		)
		from cetech_pim.tests.factories import make_catalogue_complete

		make_catalogue_complete(model)
		content = frappe.get_doc("PIM Localized Content", {"product_model": model.name, "locale": "en-GH"})
		content.append("benefits", {"benefit_text": "English only", "sort_order": 1})
		content.save()
		make_localized_content(
			model.name,
			locale="fr-FR",
			title="Pompe Silverine",
			short_description="Courte",
			long_description="Longue",
			applications_text="Maison",
			seo_title="Pompe",
			meta_description="Meta",
			slug=f"{code}-pompe",
			benefits=[
				{"benefit_text": "Starts first", "sort_order": 2},
				{"benefit_text": "Cuts clean", "sort_order": 1},
			],
		)
		primary = frappe.db.get_value(
			"PIM Product Media",
			{"product_model": model.name, "media_role": "primary_image"},
			["name", "media_asset"],
			as_dict=True,
		)
		primary_file = frappe.db.get_value("PIM Media Asset", primary.media_asset, "file")
		frappe.db.set_value("PIM Product Media", primary.name, "sort_order", 20, update_modified=False)
		alternate_file = make_private_file(f"{code}-alt.png", content=b"alt-image")
		alternate = make_media_asset(f"{code}_alt", "Alternate", file=alternate_file.name)
		make_product_media(model.name, alternate.name, "alternate_image", sort_order=10)
		system = make_system(f"{code}_system", code)
		instance = make_instance(f"{code}_instance", code, system.name, environment="Staging")
		surface = make_surface(
			f"{code}_surface",
			code,
			instance.name,
			audiences=["retail", "dealer"],
		)
		people = self._people(code)
		return {
			"code": code,
			"model": model,
			"family": family,
			"item": item,
			"sku": sku,
			"offer": offer,
			"surface": surface,
			"instance": instance,
			"primary_file": primary_file,
			"people": people,
		}

	def _approve_pair(self, built):
		editor, reviewer, manager = built["people"]
		model = self._approve(
			frappe.get_doc("PIM Product Model", built["model"].name), editor, reviewer, manager
		)
		built["model"] = model
		listing = make_listing(
			built["offer"].name,
			built["surface"].name,
			locale="fr-FR",
			audiences=["dealer", "retail"],
		)
		return self._approve_listing(listing, editor, reviewer, manager)

	def _production_target(self, code):
		system = frappe.db.get_value("PIM External System", {"system_code": f"{code}_system"}, "name")
		if not system:
			system = make_system(f"{code}_system", code).name
		instance = self._without_network(
			lambda: make_instance(f"{code}_prod", f"{code} production", system, environment="Production")
		)
		surface = make_surface(
			f"{code}_prod_surface", f"{code} production", instance.name, audiences=["retail", "dealer"]
		)
		return {"instance": instance, "surface": surface}

	def _thin_listing(self, code):
		group = make_group(f"{code}_group", code)
		note = make_attribute(f"{code}_note", "Note", group.name, "Text")
		family = make_family(f"{code}_family", code, [{"attribute": note.name}])
		model = make_model(
			code, "Thin pump", family.name, [{"attribute": note.name, "value_text": "Standard"}]
		)
		item = make_item(code.upper(), item_name=code)
		sku = make_sku(model.name, item.name)
		offer = make_offer(f"{code}-each", sku.name, "Each", quantity=1)
		system = make_system(f"{code}_system", code)
		instance = make_instance(f"{code}_instance", code, system.name)
		surface = make_surface(f"{code}_surface", code, instance.name, audiences=["retail"])
		return make_listing(offer.name, surface.name, locale="en-GH", audiences=["retail"])

	def _people(self, suffix):
		return (
			make_user(f"pim.editor.{suffix}@example.com", "PIM Editor"),
			make_user(f"pim.reviewer.{suffix}@example.com", "PIM Reviewer"),
			make_user(f"pim.manager.{suffix}@example.com", "PIM Manager"),
		)

	def _act(self, doc, action, user):
		frappe.set_user(user)
		try:
			apply_workflow(doc, action)
		finally:
			frappe.set_user("Administrator")
		return frappe.get_doc(doc.doctype, doc.name)

	def _approve(self, model, editor, reviewer, manager):
		current = frappe.get_doc(model.doctype, model.name)
		if current.editorial_state == "Draft":
			current = self._act(current, "Begin Enrichment", editor.name)
		if current.editorial_state == "Enrichment":
			current = self._act(current, "Submit for Review", editor.name)
		if current.editorial_state == "Ready for Review":
			current = self._act(current, "Mark Reviewed", reviewer.name)
		if current.editorial_state == "Reviewed":
			current = self._act(current, "Approve", manager.name)
		return current

	def _approve_listing(self, listing, editor, reviewer, manager):
		return self._approve(listing, editor, reviewer, manager)

	def _review_state(self, built):
		product = frappe.db.get_value(
			"PIM Product Model",
			built["model"].name,
			[
				"editorial_revision",
				"approved_revision",
				"approval_current",
				"completeness_state",
				"base_publication_readiness",
			],
			as_dict=True,
		)
		listing = frappe.db.get_value(
			"PIM Listing",
			built["listing"].name,
			["editorial_revision", "approved_revision", "approval_current", "listing_readiness"],
			as_dict=True,
		)
		return {"product": product, "listing": listing}

	def _erp(self, item):
		return {
			"item": frappe.db.get_value(
				"Item",
				item.name,
				["item_code", "item_group", "stock_uom", "valuation_rate"],
				as_dict=True,
			),
			"stock_ledger": frappe.db.count("Stock Ledger Entry"),
			"bin": frappe.db.count("Bin"),
			"gl_entry": frappe.db.count("GL Entry"),
			"item_price": frappe.db.count("Item Price"),
			"pricing_rule": frappe.db.count("Pricing Rule"),
			"conversion": frappe.db.count("UOM Conversion Detail"),
		}

	def _item_price(self, item):
		if not frappe.db.exists("Price List", "Standard Selling"):
			currency = frappe.db.get_value("Currency", {"enabled": 1}, "name") or "USD"
			frappe.get_doc(
				{
					"doctype": "Price List",
					"price_list_name": "Standard Selling",
					"currency": currency,
					"selling": 1,
					"enabled": 1,
				}
			).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "Item Price",
				"item_code": item.item_code,
				"price_list": "Standard Selling",
				"price_list_rate": 19.5,
			}
		).insert(ignore_permissions=True)
		if frappe.get_meta("Item").has_field("valuation_rate"):
			frappe.db.set_value("Item", item.name, "valuation_rate", 12.5, update_modified=False)

	def _stock(self, item):
		warehouse = frappe.db.get_value("Warehouse", {"is_group": 0}, "name")
		if not warehouse:
			return
		existing = frappe.db.get_value("Bin", {"item_code": item.item_code, "warehouse": warehouse}, "name")
		if existing:
			frappe.db.set_value("Bin", existing, "actual_qty", 8, update_modified=False)
			return
		frappe.get_doc(
			{
				"doctype": "Bin",
				"item_code": item.item_code,
				"warehouse": warehouse,
				"actual_qty": 8,
			}
		).insert(ignore_permissions=True)

	def _swap_child_idx(self, doctype, parent_field, parent):
		rows = frappe.get_all(
			doctype, filters={parent_field: parent}, fields=["name", "idx"], order_by="idx asc"
		)
		if len(rows) < 2:
			return
		frappe.db.set_value(doctype, rows[0].name, "idx", rows[1].idx, update_modified=False)
		frappe.db.set_value(doctype, rows[1].name, "idx", rows[0].idx, update_modified=False)

	def _without_network(self, fn):
		calls = {"n": 0}

		def blocked(*args, **kwargs):
			calls["n"] += 1
			raise AssertionError("network")

		original_open = urllib.request.urlopen
		original_socket = socket.create_connection
		urllib.request.urlopen = blocked
		socket.create_connection = blocked
		try:
			result = fn()
		finally:
			urllib.request.urlopen = original_open
			socket.create_connection = original_socket
		self.assertEqual(calls["n"], 0)
		return result


def _older_payload(current, version):
	"""What a payload of the same listing looked like under an older contract, from today's.

	Each raise added keys and 1.3 took one away (`identity.pack_code`); see
	`cetech_pim/publication/__init__.py`.
	"""
	payload = json.loads(json.dumps(current))
	payload["contract"]["contract_version"] = version
	payload["product"].pop("google_product_category", None)
	payload.pop("names", None)
	(payload.get("content") or {}).pop("search_keyword", None)
	logistics = payload.get("logistics") or {}
	logistics.pop("handling", None)
	for part, fields in (("offer", ("contains_battery", "flammable")), ("sku", ("measurement_source",))):
		for field in fields:
			(logistics.get(part) or {}).pop(field, None)
	for entry in payload["attributes"] + payload["variant"]["values"]:
		entry.pop("unit_name", None)
	if version in ("1.0", "1.1", "1.2"):
		payload["identity"].pop("single_unit", None)
		payload["identity"]["pack_code"] = None
	if version in ("1.0", "1.1"):
		for entry in payload["attributes"]:
			entry.pop("option_sort_order", None)
	if version == "1.0":
		payload.pop("variant", None)
		payload.pop("identity", None)
		for entry in payload["attributes"]:
			entry.pop("unit_symbol", None)
			entry.pop("option_label", None)
	return payload


def _keys(value):
	found = set()
	if isinstance(value, dict):
		found.update(value)
		for child in value.values():
			found.update(_keys(child))
	elif isinstance(value, list):
		for child in value:
			found.update(_keys(child))
	return found


class ExampleAdapter:
	"""Stands in for a store app's adapter in the registry test."""

	def to_provider_document(self, envelope):
		return {"seen": envelope}
