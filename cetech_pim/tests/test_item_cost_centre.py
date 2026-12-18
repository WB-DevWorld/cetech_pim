# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Every Item needs its shop's or business's cost centre, when PIM Settings asks (18 Dec 2026)."""

import frappe

from cetech_pim.services import item_cost_centre
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import make_item


def _company():
	"""A company to hang cost centres on.

	A bare test site (CI) has no company and no setup wizard fixtures, so a full
	Company insert fails on its default warehouses. A plain row plus a root cost
	centre is all the rule reads."""
	name = frappe.db.get_value("Company", {}, "name")
	if name:
		return name
	name = "PIM Cost Centre Test Co"
	company = frappe.new_doc("Company")
	company.update(
		{
			"name": name,
			"company_name": name,
			"abbr": "PCCT",
			"default_currency": "GHS",
			"country": "Ghana",
		}
	)
	company.db_insert()
	root = frappe.get_doc(
		{
			"doctype": "Cost Center",
			"cost_center_name": name,
			"company": name,
			"is_group": 1,
		}
	)
	# ERPNext makes a company's root cost centre the same way: it has no parent.
	root.flags.ignore_mandatory = True
	root.insert(ignore_permissions=True)
	main = _cost_centre(name, "Main", parent=root.name)
	frappe.db.set_value("Company", name, "cost_center", main, update_modified=False)
	frappe.clear_document_cache("Company", name)
	return name


def _cost_centre(company, name, is_group=0, parent=None):
	abbr = frappe.get_cached_value("Company", company, "abbr")
	full = f"{name} - {abbr}"
	if frappe.db.exists("Cost Center", full):
		return full
	if not parent:
		parent = frappe.db.get_value(
			"Cost Center",
			{"company": company, "is_group": 1, "parent_cost_center": ["is", "not set"]},
			"name",
		)
	return (
		frappe.get_doc(
			{
				"doctype": "Cost Center",
				"cost_center_name": name,
				"parent_cost_center": parent,
				"company": company,
				"is_group": is_group,
			}
		)
		.insert()
		.name
	)


class TestItemCostCentre(PIMTestCase):
	def setUp(self):
		super().setUp()
		try:
			self.company = _company()
			self.shop = _cost_centre(self.company, "PIM Test Paint Shop")
			self.group = _cost_centre(self.company, "PIM Test Shops", is_group=1)
			self.default = frappe.get_cached_value("Company", self.company, "cost_center")
			frappe.db.set_single_value("PIM Settings", item_cost_centre.SWITCH, 1)
		except Exception:
			# tearDown does not run when setUp fails; leave no open transaction for the next test.
			frappe.db.rollback()
			raise

	def _defaults(self, centre):
		return [{"company": self.company, "selling_cost_center": centre}]

	def test_off_by_default_lets_every_item_save(self):
		frappe.db.set_single_value("PIM Settings", item_cost_centre.SWITCH, 0)
		self.assertTrue(make_item("PIM-CC-OFF").name)

	def test_an_item_without_a_cost_centre_is_refused(self):
		with self.assertRaises(frappe.ValidationError) as caught:
			make_item("PIM-CC-NONE")
		self.assertIn("needs the cost centre of its shop or business", str(caught.exception))
		self.assertFalse(frappe.db.exists("Item", "PIM-CC-NONE"))

	def test_an_item_with_a_shop_saves(self):
		item = make_item("PIM-CC-SHOP", item_defaults=self._defaults(self.shop))
		self.assertEqual(item.item_defaults[0].selling_cost_center, self.shop)

	def test_a_group_does_not_count(self):
		with self.assertRaises(frappe.ValidationError):
			make_item("PIM-CC-GROUP", item_defaults=self._defaults(self.group))

	def test_the_company_default_does_not_count(self):
		if not self.default:
			self.skipTest("this company has no default cost centre")
		with self.assertRaises(frappe.ValidationError) as caught:
			make_item("PIM-CC-MAIN", item_defaults=self._defaults(self.default))
		self.assertIn("own default cost centre", str(caught.exception))

	def test_a_changed_item_is_checked_too(self):
		frappe.db.set_single_value("PIM Settings", item_cost_centre.SWITCH, 0)
		item = make_item("PIM-CC-LATER")
		frappe.db.set_single_value("PIM Settings", item_cost_centre.SWITCH, 1)
		item.item_name = "Later, renamed"
		with self.assertRaises(frappe.ValidationError):
			item.save()

	def test_a_switched_off_item_can_be_saved(self):
		frappe.db.set_single_value("PIM Settings", item_cost_centre.SWITCH, 0)
		item = make_item("PIM-CC-DISABLE")
		frappe.db.set_single_value("PIM Settings", item_cost_centre.SWITCH, 1)
		item.disabled = 1
		item.save()
		self.assertEqual(frappe.db.get_value("Item", item.name, "disabled"), 1)

	def test_the_hook_is_registered(self):
		hooks = frappe.get_hooks("doc_events").get("Item", {})
		self.assertIn(
			"cetech_pim.services.item_cost_centre.check_item_cost_centre", hooks.get("validate", [])
		)
