# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import ast
import inspect

import cetech_pim.install as install
import cetech_pim.services.health as health
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import make_family, make_model


def _called_names(fn):
	"""Names and attributes actually invoked, ignoring docs and comments."""
	func = ast.parse(inspect.getsource(fn)).body[0]
	names = []
	for node in ast.walk(func):
		if not isinstance(node, ast.Call):
			continue
		if isinstance(node.func, ast.Name):
			names.append(node.func.id)
		elif isinstance(node.func, ast.Attribute):
			names.append(node.func.attr)
	return names


class TestCatalogueRebuild(PIMTestCase):
	def test_after_migrate_does_not_rebuild_the_catalogue(self):
		forbidden = {
			"refresh_all",
			"refresh_family",
			"refresh_product",
			"refresh_all_listings",
			"enqueue_catalogue_health_refresh",
			"schedule_catalogue_health_refresh",
		}
		called = set(_called_names(install.after_migrate)) | set(_called_names(install.ensure_pim_setup))
		self.assertFalse(called & forbidden)
		self.assertIn("ensure_pim_setup", _called_names(install.after_migrate))

		calls = {"refresh_all": 0, "enqueue": 0}

		def fail_refresh(*args, **kwargs):
			calls["refresh_all"] += 1
			raise AssertionError("refresh_all must not run from migrate")

		def fail_enqueue(*args, **kwargs):
			calls["enqueue"] += 1
			raise AssertionError("enqueue_catalogue_health_refresh must not run from migrate")

		original_refresh = health.refresh_all
		original_enqueue = health.enqueue_catalogue_health_refresh
		health.refresh_all = fail_refresh
		health.enqueue_catalogue_health_refresh = fail_enqueue
		try:
			install.after_migrate()
		finally:
			health.refresh_all = original_refresh
			health.enqueue_catalogue_health_refresh = original_enqueue
		self.assertEqual(calls, {"refresh_all": 0, "enqueue": 0})

	def test_catalogue_rebuild_uses_keyset_batches(self):
		family = make_family("page_family", "Page Family", [])
		created = []
		for code in ("page_a", "page_b", "page_c", "page_d", "page_e"):
			created.append(make_model(code, code, family.name, []).name)
		original_size = health.HEALTH_BATCH_SIZE
		health.HEALTH_BATCH_SIZE = 2
		try:
			processed = health.refresh_all()
			restarted = health.refresh_all(after_name="page_c")
		finally:
			health.HEALTH_BATCH_SIZE = original_size
		self.assertEqual(processed, created)
		self.assertEqual(len(processed), 5)
		self.assertGreater(len(processed), 2)
		self.assertEqual(restarted, ["page_d", "page_e"])
		self.assertNotIn("limit_start", inspect.getsource(health._refresh_keyset))

	def test_offer_health_patch_enqueues_one_rebuild(self):
		from pathlib import Path

		import cetech_pim.patches.v0_2.enqueue_offer_health_refresh as patch

		patches = Path(install.__file__).with_name("patches.txt").read_text(encoding="utf-8")
		self.assertEqual(patches.count("cetech_pim.patches.v0_2.enqueue_offer_health_refresh"), 1)
		source = inspect.getsource(patch.execute)
		self.assertIn("enqueue_catalogue_health_refresh", source)
		self.assertNotIn("refresh_all", source)
		self.assertNotIn("enqueue_offer_health_refresh", inspect.getsource(install.after_migrate))
		self.assertNotIn("enqueue_offer_health_refresh", inspect.getsource(install.ensure_pim_setup))

		calls = {"enqueue": 0, "refresh_all": 0}

		def record_enqueue():
			calls["enqueue"] += 1

		def fail_refresh(*args, **kwargs):
			calls["refresh_all"] += 1
			raise AssertionError("refresh_all must not run from the patch")

		original_enqueue = health.enqueue_catalogue_health_refresh
		original_refresh = health.refresh_all
		health.enqueue_catalogue_health_refresh = record_enqueue
		health.refresh_all = fail_refresh
		try:
			patch.execute()
		finally:
			health.enqueue_catalogue_health_refresh = original_enqueue
			health.refresh_all = original_refresh
		self.assertEqual(calls, {"enqueue": 1, "refresh_all": 0})

	def test_media_health_patch_enqueues_one_rebuild(self):
		from pathlib import Path

		import cetech_pim.patches.v0_3.enqueue_media_health_refresh as patch

		patches = Path(install.__file__).with_name("patches.txt").read_text(encoding="utf-8")
		self.assertEqual(patches.count("cetech_pim.patches.v0_3.enqueue_media_health_refresh"), 1)
		source = inspect.getsource(patch.execute)
		self.assertIn("enqueue_catalogue_health_refresh", source)
		self.assertNotIn("refresh_all", source)
		self.assertNotIn("enqueue_media_health_refresh", inspect.getsource(install.after_migrate))

		calls = {"enqueue": 0}

		def record_enqueue():
			calls["enqueue"] += 1

		original_enqueue = health.enqueue_catalogue_health_refresh
		health.enqueue_catalogue_health_refresh = record_enqueue
		try:
			patch.execute()
		finally:
			health.enqueue_catalogue_health_refresh = original_enqueue
		self.assertEqual(calls["enqueue"], 1)

	def test_single_slot_patch_does_not_rebuild_health(self):
		from pathlib import Path

		import cetech_pim.patches.v0_4.backfill_media_single_slot_keys as patch

		patches = Path(install.__file__).with_name("patches.txt").read_text(encoding="utf-8")
		self.assertEqual(patches.count("cetech_pim.patches.v0_4.backfill_media_single_slot_keys"), 1)
		source = inspect.getsource(patch.execute)
		self.assertNotIn("refresh_all", source)
		self.assertNotIn("enqueue_catalogue_health_refresh", source)
		self.assertNotIn("refresh_all_listings", source)

	def test_editorial_patch_does_not_rebuild_health(self):
		from pathlib import Path

		import cetech_pim.patches.v0_5.backfill_editorial_defaults as patch

		patches = Path(install.__file__).with_name("patches.txt").read_text(encoding="utf-8")
		self.assertEqual(patches.count("cetech_pim.patches.v0_5.backfill_editorial_defaults"), 1)
		source = inspect.getsource(patch.execute)
		self.assertNotIn("refresh_all", source)
		self.assertNotIn("enqueue_catalogue_health_refresh", source)
		self.assertNotIn("refresh_all_listings", source)
		self.assertNotIn("refresh_product", source)
		self.assertNotIn("refresh_listing", source)

	def test_outbound_mode_patch_does_not_rebuild_health(self):
		from pathlib import Path

		import cetech_pim.patches.v0_6.backfill_outbound_mode as patch

		patches = Path(install.__file__).with_name("patches.txt").read_text(encoding="utf-8")
		self.assertEqual(patches.count("cetech_pim.patches.v0_6.backfill_outbound_mode"), 1)
		source = inspect.getsource(patch.execute)
		self.assertNotIn("refresh_all", source)
		self.assertNotIn("enqueue_catalogue_health_refresh", source)
		self.assertNotIn("refresh_all_listings", source)
		self.assertNotIn("refresh_product", source)
		self.assertNotIn("refresh_listing", source)
