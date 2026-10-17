# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from pathlib import Path

import frappe

import cetech_pim.hooks as hooks
from cetech_pim.install import CATALOGUE_INDEXES
from cetech_pim.tests.base import PIMTestCase


class TestPIMApp(PIMTestCase):
	def test_required_apps_are_erpnext_only(self):
		self.assertEqual(list(hooks.required_apps), ["erpnext"])
		self.assertNotIn("hrms", hooks.required_apps)

	def test_catalogue_indexes_exist(self):
		for spec in CATALOGUE_INDEXES:
			doctype, _columns, index_name = spec[0], spec[1], spec[2]
			table = f"tab{doctype}"
			found = frappe.db.sql(
				"""
				SELECT 1
				FROM information_schema.statistics
				WHERE table_schema = DATABASE()
					AND table_name = %s
					AND index_name = %s
				LIMIT 1
				""",
				(table, index_name),
			)
			self.assertTrue(found, index_name)

	def test_no_external_publication_client(self):
		root = Path(__file__).resolve().parents[1]
		for path in root.rglob("*.py"):
			if "tests" in path.parts:
				continue
			text = path.read_text(encoding="utf-8").lower()
			self.assertNotRegex(text, r"(?m)^\s*(import requests|from requests)\b", path.name)
			self.assertNotRegex(text, r"(?m)^\s*(import httpx|from httpx)\b", path.name)
			self.assertNotRegex(text, r"(?m)^\s*(import urllib\.request|from urllib\.request)\b", path.name)
			self.assertNotIn("wp-json", text, path.name)
			self.assertNotIn("wpml", text, path.name)
			self.assertNotIn("consumer_key", text, path.name)
			self.assertNotIn("consumer_secret", text, path.name)
			if "woocommerce" in text:
				self.assertNotIn("wp-json", text, path.name)
				self.assertNotRegex(text, r"(?m)^\s*(import requests|from requests)\b", path.name)
