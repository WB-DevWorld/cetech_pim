# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Decision D30: Frappe's MCP route is switched off once, and a later choice to switch it on stays."""

from unittest.mock import patch

import frappe

from cetech_pim.services import site_settings
from cetech_pim.tests.base import PIMTestCase


class _Meta:
	def __init__(self, has):
		self._has = has

	def has_field(self, fieldname):
		return self._has and fieldname == site_settings.MCP_FIELD


_real_get_meta = frappe.get_meta


def _meta_with_mcp(has):
	"""System Settings described with or without the MCP setting; every other type as it is."""

	def get_meta(doctype, *args, **kwargs):
		if doctype == "System Settings":
			return _Meta(has)
		return _real_get_meta(doctype, *args, **kwargs)

	return get_meta


class TestMcpSwitchedOffOnce(PIMTestCase):
	def setUp(self):
		super().setUp()
		frappe.db.set_default(site_settings.MCP_DONE_KEY, None)

	def test_nothing_happens_on_a_frappe_without_the_setting(self):
		with (
			patch.object(site_settings.frappe, "get_meta", side_effect=_meta_with_mcp(False)),
			patch.object(site_settings.frappe.db, "set_single_value") as setter,
		):
			self.assertFalse(site_settings.switch_mcp_off_once())
		setter.assert_not_called()
		self.assertFalse(frappe.db.get_default(site_settings.MCP_DONE_KEY))

	def test_it_is_switched_off_the_first_time_and_remembered(self):
		with (
			patch.object(site_settings.frappe, "get_meta", side_effect=_meta_with_mcp(True)),
			patch.object(site_settings.frappe.db, "set_single_value") as setter,
		):
			self.assertTrue(site_settings.switch_mcp_off_once())
			setter.assert_called_once_with("System Settings", site_settings.MCP_FIELD, 0)
			self.assertEqual(frappe.db.get_default(site_settings.MCP_DONE_KEY), "1")
			# A later migrate leaves it alone, so a System Manager who switched it on keeps it on.
			self.assertFalse(site_settings.switch_mcp_off_once())
			setter.assert_called_once()

	def test_on_a_frappe_that_has_mcp_the_setting_ends_off(self):
		if not frappe.get_meta("System Settings").has_field(site_settings.MCP_FIELD):
			self.skipTest("this Frappe has no MCP setting (before 16.53.0)")
		frappe.db.set_single_value("System Settings", site_settings.MCP_FIELD, 1)
		self.assertTrue(site_settings.switch_mcp_off_once())
		self.assertEqual(int(frappe.db.get_single_value("System Settings", site_settings.MCP_FIELD)), 0)
