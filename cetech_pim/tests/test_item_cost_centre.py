# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Every Item needs its shop's or business's cost centre, when PIM Settings asks (18 Dec 2026)."""

from unittest.mock import patch

import frappe
from frappe.desk.search import search_link

from cetech_pim.install import ensure_catalogue_read_permissions
from cetech_pim.services import item_cost_centre, items, simple
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	default_uom,
	leaf_item_group,
	make_family,
	make_item,
	make_model,
	make_user,
)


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


def _without_shops(company, default):
	"""Switch off every cost centre of the company but its default and the groups."""
	for name in frappe.get_all(
		"Cost Center", filters={"company": company, "is_group": 0, "name": ["!=", default]}, pluck="name"
	):
		frappe.db.set_value("Cost Center", name, "disabled", 1)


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

	def test_the_default_of_a_company_with_no_shops_counts(self):
		"""KingSales is a company with no shops under it: it is itself the business (22 Dec 2026)."""
		if not self.default:
			self.skipTest("this company has no default cost centre")
		_without_shops(self.company, self.default)
		item = make_item("PIM-CC-ALONE", item_defaults=self._defaults(self.default))
		self.assertEqual(item.item_defaults[0].selling_cost_center, self.default)
		# A shop opened in it: the default no longer says which one.
		frappe.db.set_value("Cost Center", self.shop, "disabled", 0)
		with self.assertRaises(frappe.ValidationError):
			item.save()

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


class TestThePIMGivesTheCostCentre(PIMTestCase):
	"""D35 (Frank, 22 Dec 2026, "yes do that"): an Item the PIM makes gets its shop's cost centre."""

	def setUp(self):
		super().setUp()
		try:
			self.company = _company()
			self.shop = _cost_centre(self.company, "PIM Test Paint Shop")
			self.other_shop = _cost_centre(self.company, "PIM Test Tool Shop")
			self.group = _cost_centre(self.company, "PIM Test Shops", is_group=1)
			self.default = frappe.get_cached_value("Company", self.company, "cost_center")
			self.item_group = leaf_item_group()
			settings = {
				"make_erp_items": 1,
				"new_item_group": self.item_group,
				"new_item_stock_uom": default_uom(),
				"default_owning_business": None,
				item_cost_centre.SWITCH: 1,
			}
			for fieldname, value in settings.items():
				frappe.db.set_single_value("PIM Settings", fieldname, value)
			self.family = make_family("cc_family", "CC Family", [])
			self.model = make_model("cc_model", "CC Paint", self.family.name)
			self.manager = "cc.manager@example.com"
			if not frappe.db.exists("User", self.manager):
				make_user(self.manager, "PIM Manager")
		except Exception:
			frappe.db.rollback()
			raise

	def _choose(self, family=None, product=None):
		frappe.db.set_value("PIM Product Family", self.family.name, item_cost_centre.CHOICE, family)
		frappe.db.set_value("PIM Product Model", self.model.name, item_cost_centre.CHOICE, product)

	def _make(self):
		"""The new item's Item Defaults rows, made as a PIM Manager."""
		frappe.set_user(self.manager)
		try:
			made = items.create_sku_with_item(self.model.name)
		finally:
			frappe.set_user("Administrator")
		return frappe.get_doc("Item", made["erp_item"]).item_defaults

	def _asked(self):
		return items.read_item_making(self.model.name)

	def test_the_family_s_shop_goes_on_the_item(self):
		self._choose(family=self.shop)
		self.assertEqual(self._asked()["cost_centre"], self.shop)
		rows = [row for row in self._make() if row.selling_cost_center]
		self.assertEqual(
			[(row.company, row.selling_cost_center) for row in rows], [(self.company, self.shop)]
		)
		for fieldname in ("default_price_list", "buying_cost_center", "expense_account", "income_account"):
			self.assertFalse(rows[0].get(fieldname), fieldname)

	def test_the_product_s_own_shop_comes_before_the_family_s(self):
		self._choose(family=self.shop, product=self.other_shop)
		self.assertIn(self.other_shop, [row.selling_cost_center for row in self._make()])

	def test_without_one_nothing_is_made_while_every_item_needs_it(self):
		self._choose()
		self.assertTrue(self._asked()["cost_centre_missing"])
		before = (frappe.db.count("Item"), frappe.db.count("PIM SKU"))
		with self.assertRaises(frappe.ValidationError) as caught:
			self._make()
		self.assertIn("Choose Shop or Business Cost Centre on the product", str(caught.exception))
		self.assertEqual((frappe.db.count("Item"), frappe.db.count("PIM SKU")), before)

	def test_without_one_the_item_is_made_as_before_when_the_rule_is_off(self):
		frappe.db.set_single_value("PIM Settings", item_cost_centre.SWITCH, 0)
		self._choose()
		self.assertFalse(self._asked()["cost_centre_missing"])
		self.assertFalse([row for row in self._make() if row.selling_cost_center])

	def test_the_family_s_shop_is_not_used_for_another_company_s_goods(self):
		self._choose(family=self.shop)
		centre = item_cost_centre.cost_centre_for
		self.assertEqual(centre(self.model.name, self.company), self.shop)
		self.assertIsNone(centre(self.model.name, "Another Company"))
		# What a person chose on the product itself stands, whoever owns the goods.
		self._choose(family=self.shop, product=self.other_shop)
		self.assertEqual(centre(self.model.name, "Another Company"), self.other_shop)

	def test_goods_of_a_company_with_no_shops_get_its_default(self):
		if not self.default:
			self.skipTest("this company has no default cost centre")
		self._choose()
		frappe.db.set_value("PIM Product Model", self.model.name, "owning_business", self.company)
		self.assertTrue(self._asked()["cost_centre_missing"])
		_without_shops(self.company, self.default)
		self.assertFalse(self._asked()["cost_centre_missing"])
		self.assertIn(self.default, [row.selling_cost_center for row in self._make()])

	def test_the_item_group_s_own_defaults_are_kept(self):
		"""ERPNext copies a group's defaults only to an Item without any, so the PIM asks for them first."""
		group = frappe.get_doc("Item Group", self.item_group)
		group.set("item_group_defaults", [])
		group.append("item_group_defaults", {"company": self.company, "buying_cost_center": self.other_shop})
		group.save()
		self._choose(family=self.shop)
		rows = self._make()
		self.assertEqual(len(rows), 1)
		self.assertEqual(rows[0].buying_cost_center, self.other_shop)
		self.assertEqual(rows[0].selling_cost_center, self.shop)

	def test_a_group_or_the_company_s_default_cannot_be_chosen(self):
		for record in (self.family, self.model):
			for centre in filter(None, (self.group, self.default)):
				with self.subTest(record=record.doctype, centre=centre):
					doc = frappe.get_doc(record.doctype, record.name)
					doc.set(item_cost_centre.CHOICE, centre)
					with self.assertRaises(frappe.ValidationError) as caught:
						doc.save()
					self.assertIn("Choose another Shop or Business Cost Centre", str(caught.exception))

	def test_a_manager_picks_a_cost_centre_and_opens_none(self):
		ensure_catalogue_read_permissions()
		frappe.set_user(self.manager)
		try:
			found = [row.get("value") for row in search_link("Cost Center", "PIM Test Paint")]
			self.assertIn(self.shop, found)
			family = frappe.get_doc("PIM Product Family", self.family.name)
			family.set(item_cost_centre.CHOICE, self.shop)
			family.save()
			for ptype in ("read", "write", "create", "delete"):
				self.assertFalse(frappe.has_permission("Cost Center", ptype), ptype)
		finally:
			frappe.set_user("Administrator")

	def test_the_page_offers_the_goods_own_shops_first_and_says_whose_each_is(self):
		product = frappe.get_doc("PIM Product Model", self.model.name)
		product.db_set("owning_business", self.company)
		rows = simple.choices("shop", product=product.name)
		found = {row["value"]: row for row in rows}
		self.assertEqual(found[self.shop]["hint"], self.company)
		self.assertNotIn(self.group, found)
		self.assertNotIn(self.default, found, "refused on the save, so not offered")
		own = [row["hint"] == self.company for row in rows]
		self.assertEqual(own, sorted(own, reverse=True), "the goods' own shops come first")

	def test_the_page_names_the_shop_chosen_and_goods_of_another_business(self):
		product = frappe.get_doc("PIM Product Model", self.model.name)
		self.assertIsNone(simple._chosen_shop(product))
		product.set(item_cost_centre.CHOICE, self.shop)
		with patch.object(simple, "owner_for", return_value=self.company):
			chosen = simple._chosen_shop(product)
		self.assertEqual(
			(chosen["value"], chosen["business"], chosen["goods_of"]), (self.shop, self.company, "")
		)
		self.assertIn(self.company, chosen["label"])
		with patch.object(simple, "owner_for", return_value="Another business"):
			self.assertEqual(simple._chosen_shop(product)["goods_of"], "Another business")
