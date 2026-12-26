# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""A unit the test helper makes is as ERPNext's own set-up would make it.

On one image these tests share a site with the store app's. A unit left there unlike a real site's
breaks the next app's tests: on 26 Dec 2026 "Nos" stood there without Must be Whole Number, and a
test of the store app that counts whole pieces failed. `factories.default_uom` now asks ERPNext's own
list of units.
"""

from unittest.mock import patch

import frappe

from cetech_pim.tests import factories
from cetech_pim.tests.base import PIMTestCase

MADE_UP = "PIM Test Unit Nobody Lists"


class TestUnitsTheHelperMakes(PIMTestCase):
	def test_erpnext_counts_nos_whole_and_a_kilogram_not(self):
		self.assertEqual(factories.whole_in_erpnext("Nos"), 1)
		self.assertEqual(factories.whole_in_erpnext("Kg"), 0)

	def test_a_unit_erpnext_does_not_list_is_not_counted_whole(self):
		self.assertEqual(factories.whole_in_erpnext(MADE_UP), 0)
		name = factories.default_uom(MADE_UP)
		self.assertEqual(frappe.db.get_value("UOM", name, "must_be_whole_number"), 0)

	def test_a_unit_it_makes_is_whole_where_erpnext_says_so(self):
		with patch.object(factories, "whole_in_erpnext", return_value=1) as asked:
			name = factories.default_uom(MADE_UP)
		asked.assert_called_once_with(MADE_UP)
		self.assertEqual(frappe.db.get_value("UOM", name, ["must_be_whole_number", "enabled"]), (1, 1))

	def test_a_unit_that_is_there_is_left_as_it_is(self):
		made = frappe.get_doc({"doctype": "UOM", "uom_name": MADE_UP, "enabled": 1}).insert()
		with patch.object(factories, "whole_in_erpnext", return_value=1) as asked:
			self.assertEqual(factories.default_uom(MADE_UP), made.name)
		asked.assert_not_called()
		self.assertEqual(frappe.db.get_value("UOM", made.name, "must_be_whole_number"), 0)

	def test_a_list_that_cannot_be_read_counts_nothing_whole(self):
		with patch.object(frappe, "get_app_path", side_effect=OSError("no such folder")):
			self.assertEqual(factories.whole_in_erpnext("Nos"), 0)
