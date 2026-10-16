# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe
import MySQLdb

from cetech_pim.services.completeness import evaluate_completeness
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	make_attribute,
	make_family,
	make_group,
	make_media_asset,
	make_model,
	make_private_file,
	make_product_media,
)


class TestPIMMedia(PIMTestCase):
	def test_primary_image_requirement_and_file_privacy(self):
		model = self._model("media_pump", "Media Pump")
		model.save()
		self.assertEqual(model.completeness_state, "Incomplete")
		self.assertTrue(self._open(model.name, "missing_required_media", "media:primary_image"))
		media = evaluate_completeness(model).dimension("Media")
		self.assertAlmostEqual(media.score, 0.0, places=2)

		private_file = make_private_file("pump.png", is_private=1)
		before = frappe.db.get_value(
			"File",
			private_file.name,
			["is_private", "file_name", "file_url", "content_hash"],
			as_dict=True,
		)
		asset = make_media_asset("pump_primary", "Pump Primary", file=private_file.name)
		after = frappe.db.get_value(
			"File",
			private_file.name,
			["is_private", "file_name", "file_url", "content_hash"],
			as_dict=True,
		)
		self.assertEqual(before, after)
		self.assertEqual(int(asset.is_private), 1)
		self.assertEqual(asset.file_name, private_file.file_name)
		self.assertNotEqual(asset.file_url, None)
		placement = make_product_media(model.name, asset.name, "primary_image")
		model.reload()
		self.assertFalse(self._open(model.name, "missing_required_media", "media:primary_image"))
		self.assertAlmostEqual(evaluate_completeness(model).dimension("Media").score, 100.0, places=2)

		second = make_media_asset(
			"pump_primary_two",
			"Second Primary",
			file=make_private_file("pump-two.png").name,
		)
		with self.assertRaises(frappe.ValidationError):
			make_product_media(model.name, second.name, "primary_image")
		with self.assertRaises(frappe.ValidationError):
			make_product_media(model.name, asset.name, "primary_image")

		placement.enabled = 0
		placement.save()
		model.reload()
		self.assertTrue(self._open(model.name, "missing_required_media", "media:primary_image"))
		self.assertEqual(model.base_publication_readiness, "Not Ready")

		with self.assertRaises(frappe.LinkExistsError):
			frappe.delete_doc("File", private_file.name)

	def test_family_manual_and_disabled_asset(self):
		model = self._model(
			"media_tool", "Media Tool", family_media=[{"media_role": "manual", "minimum_count": 1}]
		)
		image = make_media_asset("tool_primary", "Tool Primary", file=make_private_file("tool.png").name)
		make_product_media(model.name, image.name, "primary_image")
		model.reload()
		result = evaluate_completeness(model)
		self.assertAlmostEqual(result.dimension("Media").score, 50.0, places=2)
		self.assertTrue(self._open(model.name, "missing_required_media", "media:manual"))
		self.assertEqual(model.base_publication_readiness, "Not Ready")

		manual = make_media_asset(
			"tool_manual",
			"Tool Manual",
			kind="Document",
			file=make_private_file("tool-manual.txt").name,
		)
		with self.assertRaises(frappe.ValidationError):
			make_product_media(model.name, image.name, "manual")
		manual_placement = make_product_media(model.name, manual.name, "manual")
		model.reload()
		self.assertAlmostEqual(evaluate_completeness(model).dimension("Media").score, 100.0, places=2)
		self.assertFalse(self._open(model.name, "missing_required_media", "media:manual"))

		manual.enabled = 0
		manual.save()
		model.reload()
		self.assertTrue(frappe.db.exists("PIM Product Media", manual_placement.name))
		self.assertTrue(self._open(model.name, "missing_required_media", "media:manual"))
		self.assertTrue(self._open(model.name, "disabled_media_asset_assigned", manual.name))
		self.assertEqual(
			frappe.db.get_value(
				"PIM Quality Issue",
				{
					"entity_name": model.name,
					"quality_rule": "disabled_media_asset_assigned",
					"finding_key": manual.name,
				},
				"blocks_readiness",
			),
			0,
		)
		manual.enabled = 1
		manual.save()
		model.reload()
		self.assertFalse(self._open(model.name, "missing_required_media", "media:manual"))
		self.assertEqual(
			frappe.db.get_value(
				"PIM Quality Issue",
				{
					"entity_name": model.name,
					"quality_rule": "disabled_media_asset_assigned",
					"finding_key": manual.name,
				},
				"status",
			),
			"Resolved",
		)
		manual.enabled = 0
		manual.save()
		self.assertEqual(
			frappe.db.get_value(
				"PIM Quality Issue",
				{
					"entity_name": model.name,
					"quality_rule": "disabled_media_asset_assigned",
					"finding_key": manual.name,
				},
				"status",
			),
			"Open",
		)
		with self.assertRaises(frappe.ValidationError):
			make_product_media(
				self._model("media_other", "Other Tool").name,
				manual.name,
				"manual",
			)

	def test_shared_asset_external_url_and_missing_file_reference(self):
		first = self._model("media_share_a", "Share A")
		second = self._model("media_share_b", "Share B")
		certificate = make_media_asset(
			"shared_certificate",
			"Shared Certificate",
			kind="Document",
			file=make_private_file("certificate.txt").name,
		)
		make_product_media(first.name, certificate.name, "certificate")
		make_product_media(second.name, certificate.name, "certificate")
		self.assertEqual(
			frappe.db.count("PIM Product Media", {"media_asset": certificate.name}),
			2,
		)
		with self.assertRaises(frappe.ValidationError):
			make_media_asset(
				"bad_url", "Bad URL", kind="Video", source_type="External URL", external_url="ftp://files"
			)
		video = make_media_asset(
			"hammer_video",
			"Hammer Video",
			kind="Video",
			source_type="External URL",
			external_url="https://example.com/videos/hammer",
		)
		self.assertEqual(video.file, None)
		make_product_media(first.name, video.name, "video")
		primary = make_media_asset(
			"share_primary",
			"Share Primary",
			file=make_private_file("share.png").name,
		)
		make_product_media(first.name, primary.name, "primary_image")
		first.reload()
		self.assertFalse(self._open(first.name, "missing_required_media", "media:primary_image"))
		frappe.db.sql(
			"update `tabPIM Media Asset` set file=NULL, file_url=NULL where name=%s",
			primary.name,
		)
		from cetech_pim.services.health import refresh_product

		refresh_product(first.name, update_modified=False)
		first.reload()
		self.assertTrue(self._open(first.name, "missing_required_media", "media:primary_image"))

	def test_rotary_hammer_and_cleaning_product_media(self):
		hammer = self._model(
			"ingco_crhli_media",
			"INGCO CRHLI222085",
			family_code="power_tools_media",
			family_media=[{"media_role": "manual", "minimum_count": 1}],
		)
		for code, kind, role, filename in (
			("hammer_primary", "Image", "primary_image", "hammer.png"),
			("hammer_alt", "Image", "alternate_image", "hammer-alt.png"),
			("hammer_manual", "Document", "manual", "hammer-manual.txt"),
			("hammer_tech", "Image", "technical_image", "hammer-tech.png"),
		):
			asset = make_media_asset(code, code, kind=kind, file=make_private_file(filename).name)
			make_product_media(hammer.name, asset.name, role)
		hammer.reload()
		self.assertAlmostEqual(evaluate_completeness(hammer).dimension("Media").score, 100.0, places=2)

		cleaner = self._model(
			"example_cleaner",
			"Example Cleaning Product",
			family_code="cleaning_media",
			family_media=[{"media_role": "sds", "minimum_count": 1}],
		)
		primary = make_media_asset(
			"cleaner_primary",
			"Cleaner Primary",
			file=make_private_file("cleaner.png").name,
		)
		make_product_media(cleaner.name, primary.name, "primary_image")
		cleaner.reload()
		self.assertEqual(cleaner.completeness_state, "Incomplete")
		self.assertTrue(self._open(cleaner.name, "missing_required_media", "media:sds"))
		sds = make_media_asset(
			"cleaner_sds",
			"Cleaner SDS",
			kind="Document",
			file=make_private_file("cleaner-sds.txt").name,
		)
		make_product_media(cleaner.name, sds.name, "sds")
		cleaner.reload()
		self.assertFalse(self._open(cleaner.name, "missing_required_media", "media:sds"))

	def test_disabling_a_role_warns_and_blocks_new_assignment(self):
		model = self._model("media_role_off", "Role Off")
		asset = make_media_asset(
			"role_off_image", "Role Off Image", file=make_private_file("role-off.png").name
		)
		make_product_media(model.name, asset.name, "swatch")
		role = frappe.get_doc("PIM Media Role", "swatch")
		role.enabled = 0
		role.save()
		model.reload()
		self.assertTrue(self._open(model.name, "disabled_media_role_assigned", "swatch"))
		self.assertTrue(
			frappe.db.exists("PIM Product Media", {"product_model": model.name, "media_role": "swatch"})
		)
		other = self._model("media_role_new", "Role New")
		with self.assertRaises(frappe.ValidationError):
			make_product_media(other.name, asset.name, "swatch")

	def test_single_slot_key_rejects_a_second_enabled_primary(self):
		model = self._model("slot_pump", "Slot Pump")
		first = make_media_asset("slot_primary", "Slot Primary", file=make_private_file("slot.png").name)
		second = make_media_asset(
			"slot_primary_b", "Slot Primary B", file=make_private_file("slot-b.png").name
		)
		alternate_a = make_media_asset("slot_alt_a", "Alt A", file=make_private_file("slot-a.png").name)
		alternate_b = make_media_asset("slot_alt_b", "Alt B", file=make_private_file("slot-b2.png").name)
		primary = make_product_media(model.name, first.name, "primary_image")
		self.assertEqual(primary.single_slot_key, f"{model.name}|primary_image")
		with self.assertRaises(frappe.ValidationError):
			make_product_media(model.name, second.name, "primary_image")
		parked = make_product_media(model.name, second.name, "primary_image", enabled=0)
		self.assertIsNone(parked.single_slot_key)
		left = make_product_media(model.name, alternate_a.name, "alternate_image")
		right = make_product_media(model.name, alternate_b.name, "alternate_image")
		self.assertIsNone(left.single_slot_key)
		self.assertIsNone(right.single_slot_key)
		with self.assertRaises(MySQLdb.IntegrityError) as caught:
			frappe.db.sql(
				"update `tabPIM Product Media` set single_slot_key=%s where name=%s",
				(primary.single_slot_key, parked.name),
			)
		self.assertIn("single_slot_key", str(caught.exception))

	def test_role_maximum_cannot_collapse_existing_duplicates(self):
		from cetech_pim.patches.v0_4.backfill_media_single_slot_keys import execute

		model = self._model("slot_cap", "Slot Cap")
		role = frappe.get_doc(
			{
				"doctype": "PIM Media Role",
				"role_code": "gallery",
				"role_name": "Gallery",
				"allows_image": 1,
				"maximum_per_product": 0,
				"enabled": 1,
			}
		).insert()
		first = make_media_asset("gallery_a", "Gallery A", file=make_private_file("gallery-a.png").name)
		second = make_media_asset("gallery_b", "Gallery B", file=make_private_file("gallery-b.png").name)
		make_product_media(model.name, first.name, role.name)
		make_product_media(model.name, second.name, role.name)
		role.maximum_per_product = 1
		with self.assertRaises(frappe.ValidationError):
			role.save()
		self.assertEqual(
			frappe.db.count("PIM Product Media", {"product_model": model.name, "media_role": role.name}), 2
		)
		frappe.db.set_value("PIM Media Role", role.name, "maximum_per_product", 1, update_modified=False)
		with self.assertRaises(frappe.ValidationError):
			execute()
		self.assertEqual(
			frappe.db.count("PIM Product Media", {"product_model": model.name, "media_role": role.name}), 2
		)

	def _model(self, code, product_name, family_code=None, family_media=None):
		group = make_group(f"{code}_group", "Media")
		note = make_attribute(f"{code}_note", "Note", group.name, "Text")
		family = make_family(
			family_code or f"{code}_family",
			product_name,
			[{"attribute": note.name}],
			media_requirements=family_media,
		)
		return make_model(
			code, product_name, family.name, [{"attribute": note.name, "value_text": "Standard"}]
		)

	def _open(self, product, rule, finding_key):
		return bool(
			frappe.db.exists(
				"PIM Quality Issue",
				{
					"entity_name": product,
					"quality_rule": rule,
					"finding_key": finding_key,
					"status": "Open",
				},
			)
		)
