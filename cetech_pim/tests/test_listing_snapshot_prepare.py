# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Native permission checks for preparing a catalogue snapshot from a Listing."""

from unittest.mock import patch

import frappe

from cetech_pim.publication.snapshots import (
	prepare_listing_snapshot,
	prepare_publication_snapshot,
	snapshot_is_current,
)
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import make_user

TRACKED = (
	"Item",
	"Item Price",
	"Stock Ledger Entry",
	"GL Entry",
	"Bin",
	"PIM Publication Snapshot",
	"PIM Sync Log",
	"PIM Quality Issue",
)


class TestListingSnapshotPrepare(PIMTestCase):
	def test_manager_and_system_manager_prepare_once_and_reuse(self):
		helper = self._helper()
		built = helper._approved("snapmgr")
		listing = built["listing"].name
		manager = built["people"][2]
		before = self._source_state(built, listing)
		counts = self._counts()
		frappe.set_user(manager.name)
		try:
			self.assertTrue(frappe.has_permission("PIM Publication Snapshot", "create", user=manager.name))
			first = prepare_listing_snapshot(listing)
			second = prepare_publication_snapshot(listing)
		finally:
			frappe.set_user("Administrator")
		self.assertEqual(set(first), {"name"})
		self.assertEqual(first["name"], second.name)
		self.assertEqual(frappe.db.count("PIM Publication Snapshot", {"listing": listing}), 1)
		row = frappe.db.get_value(
			"PIM Publication Snapshot",
			first["name"],
			["payload_hash", "canonical_payload", "product_approved_revision", "listing_approved_revision"],
			as_dict=True,
		)
		self.assertEqual(row.product_approved_revision, built["model"].approved_revision)
		self.assertEqual(
			row.listing_approved_revision, frappe.db.get_value("PIM Listing", listing, "approved_revision")
		)
		again = frappe.db.get_value(
			"PIM Publication Snapshot",
			first["name"],
			["payload_hash", "canonical_payload", "product_approved_revision", "listing_approved_revision"],
			as_dict=True,
		)
		self.assertEqual(again.payload_hash, row.payload_hash)
		self.assertEqual(again.canonical_payload, row.canonical_payload)
		self.assertEqual(self._events(listing), ["Snapshot Prepared", "Snapshot Reused"])
		self.assertEqual(self._source_state(built, listing), before)
		after = self._counts()
		self.assertEqual(after["PIM Publication Snapshot"], counts["PIM Publication Snapshot"] + 1)
		self.assertEqual(after["PIM Sync Log"], counts["PIM Sync Log"] + 2)
		for doctype in TRACKED:
			if doctype in ("PIM Publication Snapshot", "PIM Sync Log"):
				continue
			self.assertEqual(after[doctype], counts[doctype], doctype)
		system_manager = make_user("listing.snapshot.system@example.com", "System Manager")
		other = helper._approved("snapsys")
		frappe.set_user(system_manager.name)
		try:
			created = prepare_publication_snapshot(other["listing"].name)
			reused = prepare_publication_snapshot(other["listing"].name)
		finally:
			frappe.set_user("Administrator")
		self.assertEqual(created.name, reused.name)
		self.assertEqual(self._events(other["listing"].name), ["Snapshot Prepared", "Snapshot Reused"])

	def test_ineligible_listing_is_rejected_without_a_snapshot(self):
		helper = self._helper()
		built = helper._catalogue("snapbad")
		from cetech_pim.tests.factories import make_listing

		listing = make_listing(
			built["offer"].name,
			built["surface"].name,
			locale="fr-FR",
			audiences=["dealer", "retail"],
		)
		counts = self._counts()
		with self.assertRaises(frappe.ValidationError):
			prepare_publication_snapshot(listing.name)
		self.assertFalse(frappe.db.exists("PIM Publication Snapshot", {"listing": listing.name}))
		self.assertEqual(self._events(listing.name), ["Validation Failed"])
		after = self._counts()
		self.assertEqual(after["PIM Publication Snapshot"], counts["PIM Publication Snapshot"])
		self.assertEqual(after["PIM Sync Log"], counts["PIM Sync Log"] + 1)
		for doctype in ("Item", "Item Price", "Stock Ledger Entry", "GL Entry", "Bin"):
			self.assertEqual(after[doctype], counts[doctype], doctype)

	def test_non_preparers_cannot_create(self):
		helper = self._helper()
		built = helper._approved("snapdeny")
		listing = built["listing"].name
		editor, reviewer, _manager = built["people"]
		users = [
			editor,
			reviewer,
			make_user("listing.snapshot.viewer@example.com", "PIM Viewer"),
			make_user("listing.snapshot.hr@example.com", "HR User"),
			self._website_user(),
		]
		for user in users:
			self._assert_create_denied(user.name, listing)
		self._assert_create_denied("Guest", listing)
		self.assertEqual(frappe.db.count("PIM Publication Snapshot", {"listing": listing}), 0)
		self.assertEqual(self._events(listing), [])

	def test_listing_restriction_denies_when_the_product_is_readable(self):
		helper = self._helper()
		built = helper._approved("snaplist")
		listing = built["listing"]
		manager = built["people"][2]
		other = helper._thin_listing("snaplistb")
		self._limit(manager.name, "PIM Listing", other.name)
		frappe.set_user(manager.name)
		try:
			self.assertFalse(frappe.has_permission("PIM Listing", "read", doc=listing.name))
			self.assertTrue(frappe.has_permission("PIM Product Model", "read", doc=built["model"].name))
			self._assert_denied_before_assembly(listing.name)
		finally:
			frappe.set_user("Administrator")

	def test_denied_product_content_and_file_do_not_create_a_snapshot(self):
		helper = self._helper()
		built = helper._approved("snapprd")
		manager = built["people"][2]
		other = helper._thin_listing("snapprdb")
		other_product = other.product_model or frappe.db.get_value("PIM SKU", other.sku, "product_model")
		self._limit(manager.name, "PIM Product Model", other_product)
		self._assert_independent_denial(manager.name, built, "PIM Product Model", built["model"].name)

		built = helper._approved("snapcon")
		manager = built["people"][2]
		english = frappe.db.get_value(
			"PIM Localized Content",
			{"product_model": built["model"].name, "locale": "en-GH"},
			"name",
		)
		french = frappe.db.get_value(
			"PIM Localized Content",
			{"product_model": built["model"].name, "locale": "fr-FR"},
			"name",
		)
		self._limit(manager.name, "PIM Localized Content", english)
		frappe.set_user(manager.name)
		try:
			self.assertTrue(frappe.has_permission("PIM Listing", "read", doc=built["listing"].name))
			self.assertFalse(frappe.has_permission("PIM Localized Content", "read", doc=french))
			self._assert_denied_before_assembly(built["listing"].name)
		finally:
			frappe.set_user("Administrator")

		built = helper._approved("snapfile")
		manager = built["people"][2]
		self._hide_file(built["primary_file"])
		frappe.set_user(manager.name)
		try:
			self.assertTrue(frappe.has_permission("PIM Listing", "read", doc=built["listing"].name))
			self.assertFalse(frappe.has_permission("File", "read", doc=built["primary_file"]))
			self._assert_denied_before_assembly(built["listing"].name)
		finally:
			frappe.set_user("Administrator")

	def test_unparented_private_file_is_not_adopted_or_consumed(self):
		from cetech_pim.tests.factories import make_private_file

		helper = self._helper()
		built = helper._approved("snapown")
		editor = built["people"][0]
		manager = built["people"][2]
		listing = built["listing"].name
		primary = built["primary_file"]
		self.assertEqual(frappe.db.get_value("File", primary, "attached_to_doctype"), "PIM Media Asset")
		frappe.set_user(manager.name)
		try:
			self.assertTrue(frappe.has_permission("File", "read", doc=primary))
		finally:
			frappe.set_user("Administrator")
		foreign = make_private_file("snapown-foreign.png", content=b"foreign-bytes")
		frappe.db.set_value("File", foreign.name, "owner", editor.name, update_modified=False)
		self.assertFalse(frappe.db.get_value("File", foreign.name, "attached_to_doctype"))
		before = self._file_state(foreign.name)
		shares = self._file_shares(foreign.name)
		frappe.set_user(manager.name)
		try:
			self.assertFalse(frappe.has_permission("File", "read", doc=foreign.name))
			try:
				frappe.get_doc(
					{
						"doctype": "PIM Media Asset",
						"asset_code": "snapown_foreign",
						"asset_name": "Foreign",
						"asset_kind": "Image",
						"source_type": "Frappe File",
						"enabled": 1,
						"file": foreign.name,
					}
				).insert()
			except Exception:
				pass
			self.assertEqual(self._file_state(foreign.name), before)
			self.assertEqual(self._file_shares(foreign.name), shares)
			self.assertFalse(frappe.has_permission("File", "read", doc=foreign.name))
		finally:
			frappe.set_user("Administrator")
		asset_name = frappe.db.get_value("PIM Media Asset", {"file": primary}, "name")
		frappe.db.set_value("PIM Media Asset", asset_name, "file", foreign.name, update_modified=False)
		self.assertEqual(self._file_state(foreign.name), before)
		frappe.set_user(manager.name)
		try:
			self.assertFalse(frappe.has_permission("File", "read", doc=foreign.name))
			self._assert_denied_before_assembly(listing)
			with patch("cetech_pim.publication.snapshots.evaluate_publication_eligibility") as eligibility:
				with patch("cetech_pim.publication.snapshots.build_publication_contract") as builder:
					with self.assertRaises(frappe.PermissionError):
						frappe.get_doc({"doctype": "PIM Publication Snapshot", "listing": listing}).insert()
					eligibility.assert_not_called()
					builder.assert_not_called()
			self.assertEqual(self._events(listing), [])
			self.assertFalse(frappe.db.exists("PIM Publication Snapshot", {"listing": listing}))
			self.assertFalse(frappe.has_permission("File", "read", doc=foreign.name))
		finally:
			frappe.set_user("Administrator")
		self.assertEqual(self._file_state(foreign.name), before)
		self.assertEqual(self._file_shares(foreign.name), shares)

	def test_unreadable_disabled_placement_is_not_consumed(self):
		from cetech_pim.tests.factories import make_media_asset, make_private_file, make_product_media

		helper = self._helper()
		built = helper._catalogue("snapoff")
		manager = built["people"][2]
		model = built["model"].name
		parked_file = make_private_file("snapoff-parked.png", content=b"parked")
		parked = make_media_asset("snapoff_parked", "Parked", file=parked_file.name)
		disabled = make_product_media(model, parked.name, "packaging_image", enabled=0)
		built["listing"] = helper._approve_pair(built)
		built["model"].reload()
		listing = built["listing"].name
		enabled = frappe.get_all(
			"PIM Product Media",
			filters={"product_model": model, "enabled": 1},
			pluck="name",
		)
		self.assertTrue(enabled)
		self.assertNotIn(disabled.name, enabled)
		for name in enabled:
			self._limit(manager.name, "PIM Product Media", name)
		loaded = []
		original_get_doc = frappe.get_doc

		def guarded(*args, **kwargs):
			if args and args[0] == "PIM Product Media":
				loaded.append(args[1] if len(args) > 1 else None)
			return original_get_doc(*args, **kwargs)

		frappe.set_user(manager.name)
		try:
			self.assertTrue(frappe.has_permission("PIM Listing", "read", doc=listing))
			self.assertTrue(frappe.has_permission("PIM Product Media", "read", doc=enabled[0]))
			self.assertFalse(frappe.has_permission("PIM Product Media", "read", doc=disabled.name))
			with patch("frappe.get_doc", side_effect=guarded):
				created = prepare_publication_snapshot(listing)
			self.assertNotIn(disabled.name, loaded)
			for name in enabled:
				self.assertIn(name, loaded)
		finally:
			frappe.set_user("Administrator")
		payload = frappe.db.get_value("PIM Publication Snapshot", created.name, "canonical_payload")
		primary_code = frappe.db.get_value("PIM Media Asset", {"file": built["primary_file"]}, "asset_code")
		self.assertNotIn("snapoff_parked", payload)
		self.assertIn("snapoff_alt", payload)
		self.assertIn(primary_code, payload)
		self.assertEqual(self._events(listing), ["Snapshot Prepared"])

	def test_unreadable_snapshot_is_denied_before_reuse(self):
		helper = self._helper()
		first = helper._approved("snapold")
		second = helper._approved("snapnew")
		original = prepare_publication_snapshot(first["listing"].name)
		other = prepare_publication_snapshot(second["listing"].name)
		manager = first["people"][2]
		self._limit(manager.name, "PIM Publication Snapshot", other.name)
		counts = self._counts()
		events = self._events(first["listing"].name)
		loaded = []
		original_get_doc = frappe.get_doc

		def guarded(*args, **kwargs):
			if args and args[0] == "PIM Publication Snapshot":
				loaded.append(args[1] if len(args) > 1 else None)
			return original_get_doc(*args, **kwargs)

		frappe.set_user(manager.name)
		try:
			with patch("frappe.get_doc", side_effect=guarded):
				with self.assertRaises(frappe.PermissionError) as caught:
					prepare_publication_snapshot(first["listing"].name)
			self.assertNotIn(original.canonical_payload, str(caught.exception))
			self.assertEqual(loaded, [])
		finally:
			frappe.set_user("Administrator")
		self.assertEqual(self._counts()["PIM Publication Snapshot"], counts["PIM Publication Snapshot"])
		self.assertEqual(self._counts()["PIM Sync Log"], counts["PIM Sync Log"])
		self.assertEqual(self._events(first["listing"].name), events)
		self.assertNotIn("Snapshot Reused", self._events(first["listing"].name))

	def test_direct_insert_uses_the_same_guards_and_seals_forged_fields(self):
		helper = self._helper()
		built = helper._approved("snapins")
		listing = built["listing"].name
		editor = built["people"][0]
		manager = built["people"][2]
		counts = self._counts()
		frappe.set_user(editor.name)
		try:
			with self.assertRaises(frappe.PermissionError):
				frappe.get_doc({"doctype": "PIM Publication Snapshot", "listing": listing}).insert(
					ignore_permissions=True
				)
		finally:
			frappe.set_user("Administrator")
		self.assertEqual(self._counts(), counts)
		frappe.set_user(manager.name)
		try:
			forged = frappe.get_doc(
				{
					"doctype": "PIM Publication Snapshot",
					"listing": listing,
					"payload_hash": "ab" * 32,
					"canonical_payload": "{}",
					"generated_by": "Guest",
					"idempotency_key": "forged-by-caller",
				}
			)
			forged.insert()
		finally:
			frappe.set_user("Administrator")
		self.assertNotEqual(forged.payload_hash, "ab" * 32)
		self.assertNotEqual(forged.canonical_payload, "{}")
		self.assertEqual(forged.generated_by, manager.name)
		self.assertNotEqual(forged.idempotency_key, "forged-by-caller")
		self.assertEqual(self._events(listing), [])
		reused = prepare_publication_snapshot(listing)
		self.assertEqual(reused.name, forged.name)
		self.assertEqual(self._events(listing), ["Snapshot Reused"])

	def test_viewer_currentness_does_not_require_create_permission(self):
		helper = self._helper()
		built = helper._approved("snapview")
		listing = built["listing"].name
		snapshot = prepare_publication_snapshot(listing)
		viewer = make_user("listing.snapshot.current@example.com", "PIM Viewer")
		self.assertFalse(frappe.has_permission("PIM Publication Snapshot", "create", user=viewer.name))
		self.assertTrue(
			frappe.has_permission("PIM Publication Snapshot", "read", doc=snapshot.name, user=viewer.name)
		)
		frappe.set_user(viewer.name)
		try:
			with self.assertRaises(frappe.PermissionError):
				prepare_listing_snapshot(listing)
			self.assertTrue(snapshot_is_current(snapshot.name))
		finally:
			frappe.set_user("Administrator")

	def _assert_create_denied(self, user, listing):
		counts = self._counts()
		frappe.set_user(user)
		try:
			self.assertFalse(frappe.has_permission("PIM Publication Snapshot", "create"))
			with self.assertRaises(frappe.PermissionError):
				prepare_listing_snapshot(listing)
		finally:
			frappe.set_user("Administrator")
		self.assertEqual(self._counts(), counts)
		self.assertFalse(frappe.db.exists("PIM Publication Snapshot", {"listing": listing}))

	def _assert_independent_denial(self, user, built, denied_doctype, denied_name):
		frappe.set_user(user)
		try:
			self.assertTrue(frappe.has_permission("PIM Listing", "read", doc=built["listing"].name))
			self.assertFalse(frappe.has_permission(denied_doctype, "read", doc=denied_name))
			self._assert_denied_before_assembly(built["listing"].name)
		finally:
			frappe.set_user("Administrator")

	def _assert_denied_before_assembly(self, listing):
		counts = self._counts()
		with patch("cetech_pim.publication.snapshots.evaluate_publication_eligibility") as eligibility:
			with patch("cetech_pim.publication.snapshots.build_publication_contract") as builder:
				with self.assertRaises(frappe.PermissionError):
					prepare_publication_snapshot(listing)
				eligibility.assert_not_called()
				builder.assert_not_called()
		self.assertEqual(self._counts(), counts)
		self.assertEqual(self._events(listing), [])
		self.assertFalse(frappe.db.exists("PIM Publication Snapshot", {"listing": listing}))

	def _file_state(self, name):
		return frappe.db.get_value(
			"File",
			name,
			[
				"owner",
				"is_private",
				"attached_to_doctype",
				"attached_to_name",
				"attached_to_field",
				"modified",
				"content_hash",
			],
			as_dict=True,
		)

	def _file_shares(self, name):
		return frappe.db.count("DocShare", {"share_doctype": "File", "share_name": name})

	def _hide_file(self, file_name):
		frappe.db.set_value(
			"File",
			file_name,
			{
				"is_private": 1,
				"owner": "Administrator",
				"attached_to_doctype": "User",
				"attached_to_name": "Administrator",
			},
			update_modified=False,
		)

	def _limit(self, user, doctype, name):
		frappe.get_doc(
			{
				"doctype": "User Permission",
				"user": user,
				"allow": doctype,
				"for_value": name,
				"apply_to_all_doctypes": 0,
			}
		).insert(ignore_permissions=True)

	def _website_user(self):
		user = frappe.get_doc(
			{
				"doctype": "User",
				"email": "listing.snapshot.web@example.com",
				"first_name": "Website",
				"send_welcome_email": 0,
				"user_type": "Website User",
				"roles": [{"doctype": "Has Role", "role": "Customer"}],
			}
		)
		user.insert(ignore_permissions=True)
		return user

	def _helper(self):
		from cetech_pim.tests.test_publication import TestPublicationContract

		return TestPublicationContract.__new__(TestPublicationContract)

	def _counts(self):
		return {
			doctype: frappe.db.count(doctype) for doctype in TRACKED if frappe.db.exists("DocType", doctype)
		}

	def _events(self, listing):
		return frappe.db.get_all(
			"PIM Sync Log",
			filters={"listing": listing},
			pluck="event_type",
			order_by="creation asc, name asc",
		)

	def _source_state(self, built, listing):
		return {
			"product": frappe.db.get_value(
				"PIM Product Model",
				built["model"].name,
				["modified", "editorial_state", "approved_revision", "approval_current"],
				as_dict=True,
			),
			"listing": frappe.db.get_value(
				"PIM Listing",
				listing,
				["modified", "editorial_state", "approved_revision", "approval_current"],
				as_dict=True,
			),
			"item": frappe.db.get_value("Item", built["item"].name, ["modified", "item_code"], as_dict=True),
		}
