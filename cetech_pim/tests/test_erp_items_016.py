# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The PIM makes the ERPNext Item for a new item (D14, moved by Frank on 18 Nov 2026).

Off by default. When switched on in PIM Settings, a PIM Manager can save a new PIM SKU with no
Item, and `services/items.py` makes one: Item code = the SKU's PIM code, no price, cost or stock.
`services.items.create_sku_with_item` is the call the store app uses to take a product in as new.
"""

from unittest.mock import patch

import frappe

from cetech_pim.services import items
from cetech_pim.services.sku_codes import SERIES_KEY, format_sku_code, is_plain_code
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	default_uom,
	leaf_item_group,
	make_attribute,
	make_family,
	make_group,
	make_item,
	make_model,
	make_offer,
	make_option,
	make_user,
)

COUNTED = ("Item", "Item Price", "Bin", "Stock Ledger Entry", "GL Entry", "Pricing Rule")


def _counts():
	return {doctype: frappe.db.count(doctype) for doctype in COUNTED}


def _counter():
	rows = frappe.db.sql("select `current` from `tabSeries` where `name` = %s", (SERIES_KEY,))
	return int(rows[0][0]) if rows else 0


def _switch(on=1, item_group=None, stock_uom=None, stock_item=None):
	frappe.db.set_single_value("PIM Settings", "make_erp_items", on)
	frappe.db.set_single_value("PIM Settings", "new_item_group", item_group)
	frappe.db.set_single_value("PIM Settings", "new_item_stock_uom", stock_uom)
	if stock_item is not None:
		frappe.db.set_single_value("PIM Settings", "new_items_are_stock_items", stock_item)


def _brand(name):
	if not frappe.db.exists("Brand", name):
		frappe.get_doc({"doctype": "Brand", "brand": name}).insert(ignore_permissions=True)
	return name


def _person(email, role):
	if frappe.db.exists("User", email):
		return email
	return make_user(email, role).name


def _set_up(case):
	"""The product, family and people both test classes use."""
	case.group = leaf_item_group()
	case.uom = default_uom()
	_switch(0)
	case.manager = _person("items016.manager@example.com", "PIM Manager")
	case.editor = _person("items016.editor@example.com", "PIM Editor")
	attr_group = make_group("items016", "Items 016")
	case.colour = make_attribute("items016_colour", "Colour", attr_group.name, "Select")
	case.cream = make_option(case.colour.name, "items016_cream", "Cream")
	case.grey = make_option(case.colour.name, "items016_grey", "Grey")
	family = make_family(
		"items016_paint",
		"Items 016 Paint",
		[{"attribute": case.colour.name, "variant_dimension": 1, "sort_order": 1}],
	)
	case.model = make_model("items016_azartex", "Azartex Paint", family.name, brand=_brand("Items016 Brand"))


class TestPIMMakesERPItems(PIMTestCase):
	def setUp(self):
		super().setUp()
		_set_up(self)

	def tearDown(self):
		_switch(0)
		super().tearDown()

	def _new_sku(self, **kwargs):
		values = {
			"doctype": "PIM SKU",
			"product_model": self.model.name,
			"enabled": 1,
			"variant_values": [{"attribute": self.colour.name, "value_option": self.cream.name}],
		}
		values.update(kwargs)
		return frappe.get_doc(values)

	# The switch off: nothing changes from before 0.16.

	def test_switched_off_a_sku_without_an_item_is_refused_and_nothing_is_made(self):
		before, counter = _counts(), _counter()
		frappe.set_user(self.manager)
		with self.assertRaises(frappe.ValidationError) as caught:
			self._new_sku().insert()
		self.assertIn("Choose the ERPNext Item", str(caught.exception))
		frappe.set_user("Administrator")
		self.assertEqual(_counts(), before)
		self.assertEqual(_counter(), counter)

	def test_off_by_default(self):
		self.assertEqual(frappe.get_meta("PIM Settings").get_field("make_erp_items").default, "0")
		frappe.db.sql(
			"delete from `tabSingles` where `doctype` = 'PIM Settings' and `field` = 'make_erp_items'"
		)
		self.assertFalse(items.settings().enabled)
		self.assertFalse(items.may_make_items("Administrator"))

	def test_editors_make_items_only_where_their_own_switch_is_on(self):
		editor = make_user("erp016.switch@example.com", "PIM Editor").name
		reviewer = make_user("erp016.switch.r@example.com", "PIM Reviewer").name
		self.assertEqual(frappe.get_meta("PIM Settings").get_field(items.EDITORS_FIELD).default, "0")
		_switch(1, self.group, self.uom)
		frappe.db.set_single_value("PIM Settings", items.EDITORS_FIELD, 0)
		self.assertFalse(items.may_make_items(editor))
		frappe.db.set_single_value("PIM Settings", items.EDITORS_FIELD, 1)
		self.assertTrue(items.may_make_items(editor))
		self.assertFalse(items.may_make_items(reviewer))
		frappe.set_user(editor)
		sku = self._new_sku().insert()
		self.assertEqual(sku.erp_item, sku.sku_code)
		# Taking an Item away again stays with a Manager, and the main switch still rules.
		with self.assertRaises(frappe.PermissionError):
			items.check_item_can_go(sku.erp_item)
		frappe.set_user("Administrator")
		_switch(0)
		self.assertFalse(items.may_make_items(editor))

	def test_new_items_are_stock_items_is_stored_ticked_where_never_stored(self):
		"""On an upgraded site the first save of PIM Settings must not untick it by itself."""
		delete = "delete from `tabSingles` where `doctype` = 'PIM Settings' and `field` = %s"
		frappe.db.sql(delete, (items.STOCK_ITEM_FIELD,))
		frappe.clear_document_cache("PIM Settings", "PIM Settings")
		# What Frappe gives the form and a script when nothing is stored: unticked.
		self.assertFalse(frappe.get_single("PIM Settings").new_items_are_stock_items)
		items.ensure_item_settings()
		frappe.clear_document_cache("PIM Settings", "PIM Settings")
		settings = frappe.get_single("PIM Settings")
		self.assertEqual(settings.new_items_are_stock_items, 1)
		settings.save()
		self.assertEqual(items._stored(items.STOCK_ITEM_FIELD), "1")
		# A site that unticked it keeps that.
		frappe.db.set_single_value("PIM Settings", items.STOCK_ITEM_FIELD, 0)
		items.ensure_item_settings()
		self.assertEqual(items._stored(items.STOCK_ITEM_FIELD), "0")

	def test_install_and_migrate_store_it(self):
		# Not run here: ensure_pim_setup can create indexes, which would commit the test's data.
		import inspect

		from cetech_pim import install

		self.assertIn("ensure_item_settings()", inspect.getsource(install.ensure_pim_setup))

	def test_create_sku_with_item_is_refused_while_switched_off(self):
		with self.assertRaises(frappe.ValidationError) as caught:
			items.create_sku_with_item(self.model.name, {self.colour.name: self.cream.name})
		self.assertIn("does not make ERPNext Items", str(caught.exception))

	# The switch on.

	def test_manager_saves_a_sku_without_an_item_and_the_pim_makes_it(self):
		_switch(1, self.group, self.uom)
		before = _counts()
		frappe.set_user(self.manager)
		sku = self._new_sku().insert()
		frappe.set_user("Administrator")

		self.assertTrue(is_plain_code(sku.sku_code))
		self.assertEqual(sku.erp_item, sku.sku_code)
		self.assertEqual(sku.item_code, sku.sku_code)
		self.assertEqual(sku.item_made_by_pim, 1)
		item = frappe.get_doc("Item", sku.erp_item)
		self.assertEqual(item.item_code, sku.sku_code)
		self.assertEqual(item.item_name, "Azartex Paint Cream")
		self.assertEqual(item.item_group, self.group)
		self.assertEqual(item.stock_uom, self.uom)
		self.assertEqual(item.brand, "Items016 Brand")
		self.assertEqual(item.is_stock_item, 1)
		for fieldname in items.COST_FIELDS:
			self.assertFalse(item.get(fieldname), fieldname)
		after = _counts()
		self.assertEqual(after["Item"], before["Item"] + 1)
		for doctype in COUNTED[1:]:
			self.assertEqual(after[doctype], before[doctype], doctype)

	def test_the_offer_for_one_unit_carries_the_same_code_as_the_item(self):
		_switch(1, self.group, self.uom)
		sku = self._new_sku().insert()
		offer = make_offer("ITEMS016-ONE", sku.name, "1 bucket", quantity=1)
		self.assertEqual(offer.store_sku, sku.erp_item)

	def test_the_stock_unit_chosen_on_the_sku_is_used(self):
		other = default_uom("Box")
		_switch(1, self.group, self.uom)
		sku = self._new_sku(stock_uom=other).insert()
		self.assertEqual(frappe.db.get_value("Item", sku.erp_item, "stock_uom"), other)
		self.assertEqual(sku.stock_uom, other)

	def test_the_unit_of_pim_settings_comes_before_erpnext_s_default(self):
		"""Staging, 22 Dec 2026: Frappe put ERPNext's default unit on the SKU, so the setting was never used."""
		box, before = default_uom("Box"), frappe.db.get_default("stock_uom")
		self.addCleanup(frappe.db.set_default, "stock_uom", before)
		frappe.db.set_default("stock_uom", self.uom)
		_switch(1, self.group, box)
		made = items.create_sku_with_item(self.model.name, {self.colour.name: self.cream.name})
		self.assertEqual(frappe.db.get_value("Item", made["erp_item"], "stock_uom"), box)

	def test_not_a_stock_item_when_settings_say_so(self):
		_switch(1, self.group, self.uom, stock_item=0)
		sku = self._new_sku().insert()
		self.assertEqual(frappe.db.get_value("Item", sku.erp_item, "is_stock_item"), 0)

	def test_editor_may_not_have_the_item_made_and_nothing_is_left(self):
		_switch(1, self.group, self.uom)
		before, counter = _counts(), _counter()
		frappe.set_user(self.editor)
		with self.assertRaises(frappe.PermissionError) as caught:
			self._new_sku().insert()
		self.assertIn("Only a PIM Manager", str(caught.exception))
		frappe.set_user("Administrator")
		self.assertEqual(_counts(), before)
		self.assertEqual(_counter(), counter)

	def test_editor_still_picks_an_existing_item(self):
		_switch(1, self.group, self.uom)
		item = make_item("ITEMS016-PICKED")
		frappe.set_user(self.editor)
		sku = self._new_sku(erp_item=item.name).insert()
		frappe.set_user("Administrator")
		self.assertEqual(sku.erp_item, item.name)
		self.assertEqual(sku.item_made_by_pim, 0)

	def test_no_item_group_set_is_refused_with_what_to_do(self):
		_switch(1, None, self.uom)
		before = _counts()
		with self.assertRaises(frappe.ValidationError) as caught:
			self._new_sku().insert()
		self.assertIn("PIM Settings, under ERPNext Items", str(caught.exception))
		self.assertEqual(_counts(), before)

	def test_a_sku_refused_after_the_item_was_made_takes_the_item_back(self):
		"""All or nothing, also when the caller catches the error and carries on."""
		_switch(1, self.group, self.uom)
		before, counter = _counts(), _counter()
		expected = format_sku_code(counter + 1)
		with patch(
			"cetech_pim.pim.doctype.pim_sku.pim_sku.refresh_product",
			side_effect=frappe.ValidationError("refused after the Item was written"),
		):
			with self.assertRaises(frappe.ValidationError):
				self._new_sku().insert()
		self.assertFalse(frappe.db.exists("Item", expected))
		self.assertFalse(frappe.db.exists("PIM SKU", {"sku_code": expected}))
		self.assertEqual(_counts(), before)
		self.assertEqual(_counter(), counter)

	def test_a_code_already_used_by_an_item_made_in_erpnext_is_stepped_over(self):
		_switch(1, self.group, self.uom)
		taken = format_sku_code(_counter() + 1)
		make_item(taken, item_name="Made by hand in ERPNext")
		sku = self._new_sku().insert()
		self.assertNotEqual(sku.sku_code, taken)
		self.assertEqual(sku.erp_item, sku.sku_code)
		self.assertEqual(frappe.db.get_value("Item", taken, "item_name"), "Made by hand in ERPNext")

	def test_the_mark_cannot_be_entered(self):
		item = make_item("ITEMS016-MARK")
		sku = self._new_sku(erp_item=item.name, item_made_by_pim=1).insert()
		self.assertEqual(sku.item_made_by_pim, 0)
		_switch(1, self.group, self.uom)
		made = self._new_sku(
			variant_values=[{"attribute": self.colour.name, "value_option": self.grey.name}]
		).insert()
		made.item_made_by_pim = 0
		made.save()
		self.assertEqual(made.item_made_by_pim, 1)

	def test_an_item_already_linked_is_not_changed_by_a_later_save(self):
		_switch(1, self.group, self.uom)
		sku = self._new_sku().insert()
		before = frappe.db.get_value("Item", sku.erp_item, ["item_name", "modified"], as_dict=True)
		sku.reload()
		sku.variant_values[0].value_option = self.grey.name
		sku.save()
		after = frappe.db.get_value("Item", sku.erp_item, ["item_name", "modified"], as_dict=True)
		self.assertEqual(before, after)

	# The call for the store app.

	def test_create_sku_with_item_takes_a_product_in_as_new(self):
		_switch(1, self.group, self.uom)
		before = _counts()
		frappe.set_user(self.manager)
		result = items.create_sku_with_item(self.model.name, {self.colour.name: self.grey.name})
		frappe.set_user("Administrator")
		self.assertEqual(set(result), {"sku", "sku_code", "erp_item"})
		self.assertEqual(result["erp_item"], result["sku_code"])
		sku = frappe.get_doc("PIM SKU", result["sku"])
		self.assertEqual(sku.variant_label, "Grey")
		self.assertEqual(sku.item_made_by_pim, 1)
		self.assertEqual(frappe.db.get_value("Item", result["erp_item"], "item_name"), "Azartex Paint Grey")
		self.assertEqual(_counts()["Item"], before["Item"] + 1)

	def test_create_sku_with_item_takes_an_item_group_and_a_stock_unit(self):
		_switch(1, self.group, self.uom)
		box = default_uom("Box")
		result = items.create_sku_with_item(
			self.model.name, {self.colour.name: self.cream.name}, stock_uom=box, item_group=self.group
		)
		self.assertEqual(frappe.db.get_value("Item", result["erp_item"], "stock_uom"), box)

	def test_create_sku_with_item_leaves_nothing_when_refused(self):
		_switch(1, self.group, self.uom)
		items.create_sku_with_item(self.model.name, {self.colour.name: self.cream.name})
		before, counter = _counts(), _counter()
		# The same colour twice on one product is refused.
		with self.assertRaises(frappe.ValidationError):
			items.create_sku_with_item(self.model.name, {self.colour.name: self.cream.name})
		with self.assertRaises(frappe.ValidationError):
			items.create_sku_with_item(self.model.name, {"not_a_dimension": "x"})
		self.assertEqual(_counts(), before)
		self.assertEqual(_counter(), counter)

	def test_create_sku_with_item_as_editor_is_refused(self):
		_switch(1, self.group, self.uom)
		before = _counts()
		frappe.set_user(self.editor)
		with self.assertRaises(frappe.PermissionError):
			items.create_sku_with_item(self.model.name, {self.colour.name: self.cream.name})
		frappe.set_user("Administrator")
		self.assertEqual(_counts(), before)

	def test_the_form_is_told_who_may_leave_the_item_empty(self):
		_switch(1, self.group, self.uom)
		frappe.set_user(self.manager)
		self.assertTrue(items.read_item_making()["may_make"])
		frappe.set_user(self.editor)
		answer = items.read_item_making()
		self.assertTrue(answer["enabled"])
		self.assertFalse(answer["may_make"])
		frappe.set_user("Administrator")
		_switch(0)
		frappe.set_user(self.manager)
		self.assertFalse(items.read_item_making()["may_make"])


def _owner_field():
	"""The Item's "Owning business", as the site's set-up makes it (CETECH-ERPNext receipts script). Kept."""
	if not frappe.get_meta("Item").has_field(items.OWNER_FIELD):
		from frappe.custom.doctype.custom_field.custom_field import create_custom_field

		create_custom_field(
			"Item",
			{
				"fieldname": items.OWNER_FIELD,
				"label": "Owning business",
				"fieldtype": "Link",
				"options": "Company",
				"ignore_user_permissions": 1,
			},
		)
		frappe.db.commit()


class TestOwningBusiness(PIMTestCase):
	"""Frank, 20 Dec 2026 ("PIM asks for the owner"): each new product names the company that owns its
	goods, PIM Settings names the one for products that name none, and the PIM writes it on the Item."""

	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		_owner_field()

	def setUp(self):
		super().setUp()
		_set_up(self)

	_new_sku = TestPIMMakesERPItems._new_sku

	def _companies(self):
		names = frappe.get_all("Company", pluck="name", order_by="name", limit=2)
		if len(names) < 2:
			self.skipTest("needs two companies on the test site")
		return names

	def _made(self):
		frappe.set_user(self.manager)
		sku = self._new_sku().insert()
		frappe.set_user("Administrator")
		return frappe.db.get_value("Item", sku.erp_item, items.OWNER_FIELD)

	def test_the_product_s_owning_business_goes_on_the_item(self):
		first, second = self._companies()
		_switch(1, self.group, self.uom)
		frappe.db.set_single_value("PIM Settings", "default_owning_business", first)
		frappe.db.set_value("PIM Product Model", self.model.name, "owning_business", second)
		self.assertEqual(self._made(), second)

	def test_a_product_with_none_takes_the_settings_one(self):
		first, _ = self._companies()
		_switch(1, self.group, self.uom)
		frappe.db.set_single_value("PIM Settings", "default_owning_business", first)
		self.assertEqual(self._made(), first)

	def test_with_neither_the_item_has_no_owner(self):
		_switch(1, self.group, self.uom)
		frappe.db.set_single_value("PIM Settings", "default_owning_business", None)
		self.assertIsNone(self._made())

	def tearDown(self):
		frappe.db.set_single_value("PIM Settings", "default_owning_business", None)
		_switch(0)
		super().tearDown()
