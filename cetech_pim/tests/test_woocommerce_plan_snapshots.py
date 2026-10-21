# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import socket
import urllib.request
from unittest.mock import patch

import frappe

from cetech_pim.publication.snapshots import prepare_publication_snapshot
from cetech_pim.publication.woocommerce.plan import preflight_woocommerce_plan
from cetech_pim.publication.woocommerce.plan_snapshots import (
	capture_woocommerce_plan,
	evaluate_woocommerce_plan_currentness,
)
from cetech_pim.tests.base import PIMTestCase, validation_errors
import cetech_pim.tests.test_woocommerce as woo_tests
from cetech_pim.tests.factories import ensure_language, make_mapping, make_user

DOCTYPE = "PIM WooCommerce Plan Snapshot"


class TestWooCommercePlanSnapshots(PIMTestCase):
	def test_capture_binds_plan_and_reuses_until_inputs_change(self):
		helper = self._helper()
		built = helper._approved("freeze", "Freeze Pump")
		profile = helper._profile(built, "Simple", [built["listing"].name])
		before_plan = preflight_woocommerce_plan(profile.name)
		snapshot_payload = frappe.db.get_value(
			"PIM Publication Snapshot",
			before_plan["simple_product"]["snapshot"],
			"canonical_payload",
		)
		logs = frappe.db.count("PIM Sync Log")
		captures = frappe.db.count(DOCTYPE)
		first = self._offline(lambda: capture_woocommerce_plan(profile.name))
		second = capture_woocommerce_plan(profile.name)
		doc = frappe.get_doc(DOCTYPE, first)
		self.assertEqual(first, second)
		self.assertEqual(frappe.db.count(DOCTYPE), captures + 1)
		self.assertEqual(doc.capture_status, "Captured for review")
		self.assertEqual(doc.provider_document_hash, before_plan["provider_document_hash"])
		self.assertNotEqual(doc.material_input_hash, doc.provider_document_hash)
		manifest = frappe.parse_json(doc.material_manifest)
		self.assertEqual(manifest["final_plan"]["provider_document_hash"], doc.provider_document_hash)
		self.assertEqual(manifest["profile"]["participating_listings"], [built["listing"].name])
		self.assertNotIn("description", manifest["profile"])
		self.assertEqual(
			frappe.db.get_value(
				"PIM Publication Snapshot", before_plan["simple_product"]["snapshot"], "canonical_payload"
			),
			snapshot_payload,
		)
		self.assertEqual(frappe.db.count("PIM Sync Log"), logs)
		profile.description = "Internal note only"
		profile.save()
		self.assertTrue(evaluate_woocommerce_plan_currentness(doc.name)["current"])
		self.assertEqual(capture_woocommerce_plan(profile.name), doc.name)
		instance = frappe.get_doc("PIM External Instance", built["instance"].name)
		frappe.db.set_value(
			"PIM External Instance", instance.name, "base_url", "https://staging.example.test", update_modified=False
		)
		self.assertFalse(evaluate_woocommerce_plan_currentness(doc.name)["current"])
		self.assertIn("target_url_changed", evaluate_woocommerce_plan_currentness(doc.name)["reasons"])
		changed = capture_woocommerce_plan(profile.name)
		self.assertNotEqual(changed, doc.name)
		original = frappe.get_doc(DOCTYPE, doc.name)
		self.assertEqual(original.provider_document_hash, before_plan["provider_document_hash"])
		self.assertEqual(original.material_input_hash, doc.material_input_hash)

	def test_nonmaterial_edits_stay_current_and_material_edits_do_not(self):
		helper = self._helper()
		built = helper._catalogue("order", "Order Pump")
		second = helper._sibling_listing(built, "20L", "20 L")
		built["model"] = helper._approve(built["model"], built["editor"], built["reviewer"], built["manager"])
		built["listing"] = helper._approve(
			built["listing"], built["editor"], built["reviewer"], built["manager"]
		)
		second = helper._approve(second, built["editor"], built["reviewer"], built["manager"])
		prepare_publication_snapshot(built["listing"].name)
		prepare_publication_snapshot(second.name)
		profile = helper._profile(built, "Variable", [second.name, built["listing"].name])
		name = capture_woocommerce_plan(profile.name)
		rows = list(profile.participating_listings)
		rows.reverse()
		profile.participating_listings = rows
		profile.description = "Reordered note"
		profile.save()
		family = frappe.db.get_value("PIM Product Model", built["model"].name, "product_family")
		attribute = frappe.db.get_value(
			"PIM Family Attribute", {"parent": family, "variant_dimension": 1}, "attribute"
		)
		frappe.db.set_value(
			"PIM Attribute", attribute, "description", "Internal attribute note", update_modified=False
		)
		other_locale = ensure_language("fr-FR", "French (France)")
		make_mapping(
			built["instance"].name,
			"PIM Product Model",
			built["model"].name,
			"unrelated-remote",
			entity_type="product",
			locale=other_locale,
		)
		current = evaluate_woocommerce_plan_currentness(name)
		self.assertTrue(current["current"], current["reasons"])
		frappe.db.set_value("PIM Attribute", attribute, "enabled", 0, update_modified=False)
		disabled = evaluate_woocommerce_plan_currentness(name)
		self.assertFalse(disabled["current"])
		self.assertIn("attribute_disabled", disabled["reasons"])
		frappe.db.set_value("PIM Attribute", attribute, "enabled", 1, update_modified=False)
		category = frappe.db.get_value("PIM Category", {"category_code": f"{built['code']}_pumps"}, "name")
		make_mapping(
			built["instance"].name, "PIM Category", category, "15", entity_type="category", locale=None
		)
		captured_with_fallback = capture_woocommerce_plan(profile.name)
		make_mapping(
			built["instance"].name, "PIM Category", category, "15", entity_type="category", locale="en-GH"
		)
		fallback = evaluate_woocommerce_plan_currentness(captured_with_fallback)
		self.assertFalse(fallback["current"])
		self.assertIn("mapping_fallback_changed", fallback["reasons"])
		frappe.db.set_value(
			"PIM External Instance", built["instance"].name, "environment", "Production", update_modified=False
		)
		self.assertIn(
			"target_environment_changed",
			evaluate_woocommerce_plan_currentness(captured_with_fallback)["reasons"],
		)
		frappe.db.set_value(
			"PIM External Instance", built["instance"].name, "outbound_mode", "Dry Run", update_modified=False
		)
		self.assertIn(
			"target_mode_changed",
			evaluate_woocommerce_plan_currentness(captured_with_fallback)["reasons"],
		)
		frappe.db.set_value("PIM Sales Surface", built["surface"].name, "enabled", 0, update_modified=False)
		self.assertIn(
			"target_disabled",
			evaluate_woocommerce_plan_currentness(captured_with_fallback)["reasons"],
		)
		frappe.db.set_value(
			"PIM Sales Surface", built["surface"].name, "requires_erp_uom_mapping", 1, update_modified=False
		)
		self.assertIn(
			"target_uom_gate_changed",
			evaluate_woocommerce_plan_currentness(captured_with_fallback)["reasons"],
		)

	def test_rejected_and_stale_inputs_do_not_create_a_partial_capture(self):
		helper = self._helper()
		built = helper._approved("block", "Blocked Pump")
		profile = helper._profile(built, "Simple", [built["listing"].name])
		name = capture_woocommerce_plan(profile.name)
		profile.topology = "Unconfigured"
		profile.participating_listings = []
		profile.save()
		with self.assertRaises(validation_errors()):
			capture_woocommerce_plan(profile.name)
		self.assertEqual(frappe.db.count(DOCTYPE), 1)
		self._act_reopen(helper, built)
		stale = evaluate_woocommerce_plan_currentness(name)
		self.assertFalse(stale["current"])
		self.assertTrue(
			{"snapshot_ineligible", "profile_not_transformable", "snapshot_missing"} & set(stale["reasons"])
		)
		with self.assertRaises(validation_errors()):
			capture_woocommerce_plan(profile.name)
		self.assertTrue(frappe.db.exists(DOCTYPE, name))
		self.assertEqual(frappe.db.count(DOCTYPE), 1)
		missing = evaluate_woocommerce_plan_currentness("PIM-WPLAN-DOES-NOT-EXIST")
		self.assertEqual(missing, {"current": False, "reasons": ["missing_capture"]})

	def test_server_seals_forged_values_and_blocks_later_changes(self):
		helper = self._helper()
		built = helper._approved("seal", "Sealed Pump")
		profile = helper._profile(built, "Simple", [built["listing"].name])
		forged = frappe.get_doc(
			{
				"doctype": DOCTYPE,
				"woocommerce_profile": profile.name,
				"provider_document_hash": "f" * 64,
				"material_input_hash": "a" * 64,
				"capture_status": "Approved",
				"captured_by": "Guest",
				"provider_plan": "{\"forged\": true}",
			}
		)
		forged.insert()
		self.assertEqual(forged.capture_status, "Captured for review")
		self.assertNotEqual(forged.provider_document_hash, "f" * 64)
		self.assertEqual(forged.captured_by, "Administrator")
		self.assertNotIn("forged", forged.provider_plan or "")
		self.assertEqual(capture_woocommerce_plan(profile.name), forged.name)
		forged.topology = "Variable"
		with self.assertRaises(validation_errors()):
			forged.save()
		with self.assertRaises(validation_errors()):
			forged.delete()
		frappe.set_user(built["manager"].name)
		try:
			with self.assertRaises((frappe.PermissionError, *validation_errors())):
				frappe.delete_doc(DOCTYPE, forged.name)
		finally:
			frappe.set_user("Administrator")
		with self.assertRaises(validation_errors()):
			frappe.rename_doc(DOCTYPE, forged.name, f"{forged.name}-RENAMED", force=True)

	def test_permissions_follow_roles_and_profile_access(self):
		helper = self._helper()
		first = helper._approved("allow", "Allowed Pump")
		second = helper._approved("other", "Other Pump")
		profile_a = helper._profile(first, "Simple", [first["listing"].name])
		profile_b = helper._profile(second, "Simple", [second["listing"].name])
		capture_a = capture_woocommerce_plan(profile_a.name)
		capture_b = capture_woocommerce_plan(profile_b.name)
		viewer = make_user("woo.viewer.allow@example.com", "PIM Viewer")
		reviewer = first["reviewer"]
		editor = first["editor"]
		manager = first["manager"]
		system_manager = make_user("woo.system.allow@example.com", "System Manager")
		for user, can_create in (
			(manager, True),
			(system_manager, True),
			(editor, False),
			(reviewer, False),
			(viewer, False),
		):
			self.assertEqual(
				bool(frappe.has_permission(DOCTYPE, "create", user=user.name)),
				can_create,
			)
			self.assertTrue(frappe.has_permission(DOCTYPE, "read", user=user.name))
			self.assertFalse(frappe.has_permission(DOCTYPE, "write", user=user.name))
			self.assertFalse(frappe.has_permission(DOCTYPE, "delete", user=user.name))
		frappe.set_user(editor.name)
		try:
			with self.assertRaises(frappe.PermissionError):
				capture_woocommerce_plan(profile_a.name)
		finally:
			frappe.set_user("Administrator")
		hr = make_user("woo.hr.allow@example.com", "HR Manager")
		website = frappe.get_doc(
			{
				"doctype": "User",
				"email": "woo.website.allow@example.com",
				"first_name": "Website",
				"send_welcome_email": 0,
				"user_type": "Website User",
			}
		).insert(ignore_permissions=True)
		for user in (hr.name, website.name, "Guest"):
			self.assertFalse(frappe.has_permission(DOCTYPE, "read", user=user))
			self.assertFalse(frappe.has_permission(DOCTYPE, "create", user=user))
		self.assertFalse(frappe.has_permission("Item", "write", user=viewer.name))
		self.assertFalse(frappe.has_permission("Employee", "read", user=viewer.name))
		frappe.get_doc(
			{
				"doctype": "User Permission",
				"user": viewer.name,
				"allow": "PIM WooCommerce Publication Profile",
				"for_value": profile_a.name,
				"apply_to_all_doctypes": 1,
			}
		).insert(ignore_permissions=True)
		frappe.set_user(viewer.name)
		try:
			visible = frappe.get_list(DOCTYPE, pluck="name")
			self.assertIn(capture_a, visible)
			self.assertNotIn(capture_b, visible)
			from frappe.desk.form.load import getdoc

			getdoc(DOCTYPE, capture_a)
			with self.assertRaises(frappe.PermissionError):
				getdoc(DOCTYPE, capture_b)
		finally:
			frappe.set_user("Administrator")

	def test_duplicate_race_and_mid_capture_change_fail_closed(self):
		helper = self._helper()
		built = helper._approved("race", "Race Pump")
		profile = helper._profile(built, "Simple", [built["listing"].name])
		first = capture_woocommerce_plan(profile.name)
		real = __import__(
			"cetech_pim.publication.woocommerce.plan_snapshots", fromlist=["_existing"]
		)._existing
		calls = {"n": 0}

		def miss_once(capture_key):
			calls["n"] += 1
			if calls["n"] == 1:
				return None
			return real(capture_key)

		with patch(
			"cetech_pim.publication.woocommerce.plan_snapshots._existing", side_effect=miss_once
		):
			second = capture_woocommerce_plan(profile.name)
		self.assertEqual(second, first)
		self.assertEqual(frappe.db.count(DOCTYPE), 1)
		calls["n"] = 0

		def drift(profile_name):
			collected = real_collect(profile_name)
			calls["n"] += 1
			if calls["n"] == 2:
				collected["manifest"] = dict(collected["manifest"])
				collected["manifest"]["profile"] = dict(collected["manifest"]["profile"])
				collected["manifest"]["profile"]["locale"] = "fr-FR"
			return collected

		real_collect = __import__(
			"cetech_pim.publication.woocommerce.plan", fromlist=["collect_woocommerce_specification"]
		).collect_woocommerce_specification
		with patch(
			"cetech_pim.publication.woocommerce.plan_snapshots.collect_woocommerce_specification",
			side_effect=drift,
		):
			with self.assertRaises(validation_errors()):
				capture_woocommerce_plan(profile.name)
		self.assertEqual(frappe.db.count(DOCTYPE), 1)

	def test_capture_and_currentness_leave_operational_records_unchanged(self):
		helper = self._helper()
		built = helper._approved("bound", "Boundary Pump")
		profile = helper._profile(built, "Simple", [built["listing"].name])
		before = self._operations(built["item"])
		name = self._offline(lambda: capture_woocommerce_plan(profile.name))
		current = self._offline(lambda: evaluate_woocommerce_plan_currentness(name))
		preflight_woocommerce_plan(profile.name)
		after = self._operations(built["item"])
		self.assertTrue(current["current"])
		self.assertEqual(after["captures"], before["captures"] + 1)
		for key in ("item", "item_price", "stock_ledger", "gl_entry", "salary_slip", "employee", "sync_logs", "snapshots"):
			self.assertEqual(after[key], before[key], key)

	def _helper(self):
		return woo_tests.TestWooCommerceProvider("test_simple_plan_is_deterministic_and_has_no_price_or_stock")

	def _act_reopen(self, helper, built):
		helper._act(frappe.get_doc("PIM Product Model", built["model"].name), "Reopen", built["manager"].name)

	def _operations(self, item):
		return {
			"item": frappe.db.get_value("Item", item.name, ["item_code", "item_group", "stock_uom"], as_dict=True),
			"item_price": frappe.db.count("Item Price"),
			"stock_ledger": frappe.db.count("Stock Ledger Entry"),
			"gl_entry": frappe.db.count("GL Entry"),
			"salary_slip": frappe.db.count("Salary Slip"),
			"employee": frappe.db.count("Employee"),
			"captures": frappe.db.count(DOCTYPE),
			"sync_logs": frappe.db.count("PIM Sync Log"),
			"snapshots": frappe.db.count("PIM Publication Snapshot"),
		}

	def _offline(self, fn):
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
