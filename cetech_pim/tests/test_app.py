# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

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
