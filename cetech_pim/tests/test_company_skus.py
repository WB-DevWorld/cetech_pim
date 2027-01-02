# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""A SKU of its own for each company that sells an item (D73).

The item keeps its one PIM code and its one ERPNext Item. Each company that sells it gets a second
code from the same counter. What must never happen is a code that stands for two things, a code
that somebody typed or changed, or two codes for one company and one item.
"""

import frappe
from frappe.permissions import add_user_permission

from cetech_pim import api
from cetech_pim.services import company_skus
from cetech_pim.services.examples import REMOVAL_FLAG
from cetech_pim.services.sku_codes import (
	CODE_PATTERN,
	EXAMPLE_FIRST_NUMBER,
	SERIES_KEY,
	code_number,
	ensure_code_counter,
	format_sku_code,
)
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	default_uom,
	make_attribute,
	make_family,
	make_group,
	make_item,
	make_model,
	make_offer,
	make_sku,
	make_user,
)

DOCTYPE = "PIM Company SKU"
PACKS = "PIM Company Pack SKU"


def company(name, abbr):
	"""A plain company row: a bare test site has no setup wizard, and only the name is read here."""
	if frappe.db.exists("Company", name):
		return name
	doc = frappe.new_doc("Company")
	doc.update(
		{"name": name, "company_name": name, "abbr": abbr, "default_currency": "GHS", "country": "Ghana"}
	)
	doc.db_insert()
	return name


def _counter():
	return int(frappe.db.sql("select `current` from `tabSeries` where `name` = %s", (SERIES_KEY,))[0][0])


def _set_counter(number):
	frappe.db.sql("update `tabSeries` set `current` = %s where `name` = %s", (number, SERIES_KEY))


class TestCompanySKUs(PIMTestCase):
	def setUp(self):
		super().setUp()
		ensure_code_counter()
		self.owner = company("Company SKU Owner Ltd", "CSOL")
		self.shop = company("Company SKU Shop Ltd", "CSSL")
		self.other = company("Company SKU Other Ltd", "CSXL")
		group = make_group("csku_group", "Company SKU")
		note = make_attribute("csku_note", "Company SKU note", group.name, "Text")
		family = make_family("csku_family", "Company SKU family", [{"attribute": note.name}])
		self.model = make_model("csku_model", "Company SKU product", family.name, owning_business=self.owner)
		self.editor = make_user("csku.editor@example.test", "PIM Editor").name
		self.reviewer = make_user("csku.reviewer@example.test", "PIM Reviewer").name
		self.manager = make_user("csku.manager@example.test", "PIM Manager").name
		self.viewer = make_user("csku.viewer@example.test", "PIM Viewer").name

	def version(self, item_code):
		item = make_item(item_code, stock_uom=default_uom())
		return make_sku(self.model.name, item.name)

	# ---- the code

	def test_a_company_gets_the_next_code_of_the_same_counter(self):
		version = self.version("CSKU-ITEM-001")
		before = _counter()
		code = company_skus.company_sku(version.name, self.owner, make=True)
		self.assertTrue(CODE_PATTERN.match(code))
		self.assertEqual(code, format_sku_code(before + 1))
		self.assertEqual(_counter(), before + 1)
		# The item keeps its own code and its one ERPNext Item.
		self.assertEqual(frappe.db.get_value("PIM SKU", version.name, "sku_code"), version.sku_code)
		self.assertEqual(frappe.db.get_value("PIM SKU", version.name, "erp_item"), "CSKU-ITEM-001")
		self.assertNotEqual(code, version.sku_code)
		# Asking again gives the same code and takes no number.
		self.assertEqual(company_skus.company_sku(version.name, self.owner, make=True), code)
		self.assertEqual(company_skus.company_sku(version.name, self.owner), code)
		self.assertEqual(_counter(), before + 1)
		self.assertIsNone(company_skus.company_sku(version.name, self.shop))

	def test_no_code_is_ever_shared_by_items_packs_and_companies(self):
		codes = []
		for number in range(12):
			version = self.version(f"CSKU-LOOP-{number:03d}")
			codes.append(version.sku_code)
			pack = make_offer(f"CSKU-LOOP-PACK-{number}", version.name, "Box of 6", quantity=6)
			codes.append(pack.store_sku)
			for seller in (self.owner, self.shop, self.other):
				codes.append(company_skus.company_sku(version.name, seller, make=True))
			codes += company_skus.company_skus(pack=pack.name).values()
		self.assertEqual(len(codes), 12 * 8)
		self.assertEqual(len(set(codes)), len(codes))
		self.assertTrue(all(CODE_PATTERN.match(code) for code in codes))
		# One counter: the numbers are the next ones, with no gap and none twice.
		numbers = sorted(code_number(code) for code in codes)
		self.assertEqual(numbers, list(range(numbers[0], numbers[0] + len(codes))))

	# ---- packs

	def test_each_company_that_sells_an_item_has_a_code_for_each_of_its_packs(self):
		version = self.version("CSKU-PACK-1")
		one = company_skus.company_sku(version.name, self.owner, make=True)
		frappe.set_user(self.editor)
		# Added by an editor after the company began to sell the item.
		box = make_offer("CSKU-BOX", version.name, "Box of 50", quantity=50)
		frappe.set_user("Administrator")
		[(seller, code)] = company_skus.company_skus(pack=box.store_sku).items()
		self.assertEqual(seller, self.owner)
		self.assertNotIn(code, (one, box.store_sku, version.sku_code))
		self.assertEqual(company_skus.company_skus(pack=box.name), {self.owner: code})
		# A second company that starts to sell it has a code for the pack that is there already.
		company_skus.company_sku(version.name, self.shop, make=True)
		self.assertEqual(list(company_skus.company_skus(pack=box.name)), [self.owner, self.shop])
		# What reads one unit reads one unit, as before.
		self.assertEqual(company_skus.company_skus(sku=version.name)[self.owner], one)
		self.assertEqual(company_skus.company_sku(version.name, self.owner), one)
		# Saving the pack again, or asking again, gives nothing new.
		before = _counter()
		frappe.get_doc("PIM Sellable Offer", box.name).save()
		company_skus.company_sku(version.name, self.owner, make=True)
		self.assertEqual(_counter(), before)
		rows = company_skus.for_page([{"sku": version.name}], {version.name: self.owner})[version.name]
		self.assertEqual(rows[0]["packs"], [{"label": "Box of 50", "code": code}])

	def test_a_pack_s_code_is_never_taken_for_one_piece(self):
		version = self.version("CSKU-PACK-2")
		company_skus.company_sku(version.name, self.owner, make=True)
		box = make_offer("CSKU-BOX-2", version.name, "Box of 50", quantity=50)
		code = company_skus.company_skus(pack=box.name)[self.owner]
		self.assertIsNone(company_skus.company_sku_owner(code), "a store app that does not ask for packs")
		found = company_skus.company_sku_owner(code, packs=True)
		self.assertEqual(
			(found["item_code"], found["company"], found["quantity"], found["pack"], found["enabled"]),
			("CSKU-PACK-2", self.owner, 50, box.store_sku, True),
		)
		one = company_skus.company_sku(version.name, self.owner)
		self.assertNotIn("quantity", company_skus.company_sku_owner(one, packs=True))

	def test_a_company_that_stops_selling_the_item_sells_no_pack_of_it(self):
		version = self.version("CSKU-PACK-3")
		company_skus.company_sku(version.name, self.owner, make=True)
		first = make_offer("CSKU-BOX-3", version.name, "Box of 50", quantity=50)
		code = company_skus.company_skus(pack=first.name)[self.owner]
		record = frappe.get_doc(DOCTYPE, {"sku": version.name, "company": self.owner})
		record.enabled = 0
		record.save()
		self.assertEqual(company_skus.company_skus(pack=first.name), {})
		# An old order may still carry it.
		found = company_skus.company_sku_owner(code, packs=True)
		self.assertEqual((found["item_code"], found["enabled"]), ("CSKU-PACK-3", False))
		second = make_offer("CSKU-CARTON-3", version.name, "Carton of 500", quantity=500)
		self.assertEqual(company_skus.company_skus(pack=second.name), {})
		record.enabled = 1
		record.save()
		self.assertEqual(company_skus.company_skus(pack=first.name), {self.owner: code}, "the same code")
		self.assertEqual(len(company_skus.company_skus(pack=second.name)), 1, "and one for the new pack")

	def test_a_pack_that_is_deleted_takes_its_codes_along_and_nobody_else_deletes_one(self):
		version = self.version("CSKU-PACK-4")
		company_skus.company_sku(version.name, self.owner, make=True)
		box = make_offer("CSKU-BOX-4", version.name, "Box of 50", quantity=50)
		name = frappe.db.get_value(PACKS, {"sellable_offer": box.name})
		frappe.set_user(self.manager)
		with self.assertRaises((frappe.ValidationError, frappe.PermissionError)):
			frappe.delete_doc(PACKS, name)
		frappe.set_user("Administrator")
		frappe.delete_doc("PIM Sellable Offer", box.name)
		self.assertFalse(frappe.db.exists(PACKS, name))

	def test_a_counter_set_back_steps_over_a_company_s_code(self):
		version = self.version("CSKU-ITEM-010")
		code = company_skus.company_sku(version.name, self.owner, make=True)
		_set_counter(code_number(version.sku_code) - 1)
		second = self.version("CSKU-ITEM-011")
		self.assertEqual(code_number(second.sku_code), code_number(code) + 1)
		# Setting the counter up again never brings it below a company's code.
		_set_counter(0)
		ensure_code_counter()
		self.assertGreaterEqual(_counter(), code_number(second.sku_code))
		frappe.db.set_value("PIM SKU", second.name, "sku_code", None)
		_set_counter(0)
		ensure_code_counter()
		self.assertEqual(_counter(), code_number(code))

	def test_a_typed_code_is_not_used_and_a_changed_code_is_put_back(self):
		version = self.version("CSKU-ITEM-020")
		before = _counter()
		doc = frappe.get_doc(
			{"doctype": DOCTYPE, "sku": version.name, "company": self.owner, "code": "MY-OWN-SKU"}
		).insert()
		self.assertEqual(doc.code, format_sku_code(before + 1))
		given = doc.code
		doc.code = version.sku_code
		doc.save()
		self.assertEqual(doc.code, given)
		doc.code = None
		doc.save()
		self.assertEqual(frappe.db.get_value(DOCTYPE, doc.name, "code"), given)
		# Saving again takes no number, and a copy does not carry the code along.
		self.assertEqual(_counter(), before + 1)
		self.assertFalse(frappe.copy_doc(doc, ignore_no_copy=False).code)

	def test_the_item_and_the_company_of_a_code_never_change(self):
		first, second = self.version("CSKU-ITEM-030"), self.version("CSKU-ITEM-031")
		company_skus.company_sku(first.name, self.owner, make=True)
		doc = frappe.get_doc(DOCTYPE, {"sku": first.name, "company": self.owner})
		doc.company = self.shop
		with self.assertRaises(frappe.ValidationError):
			doc.save()
		doc.reload()
		doc.sku = second.name
		with self.assertRaises(frappe.ValidationError):
			doc.save()

	def test_one_code_for_a_company_and_an_item(self):
		version = self.version("CSKU-ITEM-040")
		code = company_skus.company_sku(version.name, self.owner, make=True)
		with self.assertRaises(frappe.ValidationError) as refused:
			frappe.get_doc({"doctype": DOCTYPE, "sku": version.name, "company": self.owner}).insert()
		self.assertIn(code, str(refused.exception))
		self.assertEqual(frappe.db.count(DOCTYPE, {"sku": version.name, "company": self.owner}), 1)
		# The database has the last word when two saves pass the check at the same moment.
		with self.assertRaises(Exception) as caught:
			frappe.db.sql(
				f"insert into `tab{DOCTYPE}` (name, sku, company, code, enabled) values (%s, %s, %s, %s, 1)",
				("csku-raw-row", version.name, self.owner, "PIM-999998"),
			)
		self.assertIn("pim_company_sku_pair", str(caught.exception))
		# The same company may sell another item, and another company this one.
		other_version = self.version("CSKU-ITEM-041")
		self.assertTrue(company_skus.company_sku(other_version.name, self.owner, make=True))
		self.assertTrue(company_skus.company_sku(version.name, self.shop, make=True))

	def test_the_database_refuses_one_code_on_two_records(self):
		first, second = self.version("CSKU-ITEM-050"), self.version("CSKU-ITEM-051")
		code = company_skus.company_sku(first.name, self.owner, make=True)
		company_skus.company_sku(second.name, self.owner, make=True)
		with self.assertRaises(Exception) as caught:
			frappe.db.sql(f"update `tab{DOCTYPE}` set code = %s where sku = %s", (code, second.name))
		self.assertIn("code", str(caught.exception))

	def test_an_item_that_is_switched_off_gets_no_code(self):
		version = self.version("CSKU-ITEM-060")
		version.enabled = 0
		version.save()
		before = _counter()
		with self.assertRaises(frappe.ValidationError):
			company_skus.company_sku(version.name, self.owner, make=True)
		self.assertEqual(_counter(), before)

	def test_an_example_item_takes_the_code_from_the_example_range(self):
		version = self.version("CSKU-ITEM-070")
		frappe.db.set_value("PIM SKU", version.name, "sku_code", format_sku_code(EXAMPLE_FIRST_NUMBER + 500))
		before = _counter()
		code = company_skus.company_sku(version.name, self.owner, make=True)
		self.assertGreaterEqual(code_number(code), EXAMPLE_FIRST_NUMBER)
		self.assertEqual(_counter(), before)

	# ---- who may

	def test_an_editor_gives_the_owner_its_code_and_only_a_manager_another_company(self):
		version = self.version("CSKU-ITEM-080")
		frappe.set_user(self.editor)
		self.assertEqual(company_skus.owner_of(version.name), self.owner)
		code = company_skus.company_sku(version.name, self.owner, make=True)
		self.assertTrue(CODE_PATTERN.match(code))
		with self.assertRaises(frappe.PermissionError):
			company_skus.company_sku(version.name, self.shop, make=True)
		with self.assertRaises(frappe.PermissionError):
			company_skus.add_company(self.model.name, version.name, self.shop)
		self.assertIsNone(company_skus.company_sku(version.name, self.shop))
		frappe.set_user(self.manager)
		answer = company_skus.add_company(self.model.name, version.name, self.shop)
		self.assertEqual(answer["code"], company_skus.company_sku(version.name, self.shop))
		shown = answer["product"]["general"]["company_skus"][version.name]
		self.assertEqual(
			[(row["company"], row["owner"]) for row in shown], [(self.owner, True), (self.shop, False)]
		)

	def test_a_login_limited_to_some_companies_is_offered_only_those(self):
		"""Seen on staging: all ten companies stood in the list, and nine of them ended in a refusal that
		said the login had lost its role."""
		version = self.version("CSKU-ITEM-085")
		self.assertFalse(company_skus.are_limited())
		frappe.set_user(self.manager)
		self.assertLessEqual({self.owner, self.shop, self.other}, set(company_skus.companies()))
		frappe.set_user("Administrator")
		# A limit that counts for another record only leaves the list as it is.
		add_user_permission("Company", self.owner, self.manager, applicable_for="PIM Private Paper")
		frappe.set_user(self.manager)
		self.assertIn(self.other, company_skus.companies())
		frappe.set_user("Administrator")
		for name in (self.owner, self.shop):
			add_user_permission("Company", name, self.manager)
		frappe.set_user(self.manager)
		self.assertEqual(company_skus.companies(), [self.owner, self.shop])
		with self.assertRaisesRegex(frappe.PermissionError, "limited to other companies"):
			company_skus.add_company(self.model.name, version.name, self.other)
		answer = company_skus.add_company(self.model.name, version.name, self.shop)
		general = answer["product"]["general"]
		self.assertEqual(
			(general["companies"], general["companies_limited"]), ([self.owner, self.shop], True)
		)

	def test_a_reviewer_and_a_viewer_read_the_codes_and_give_none(self):
		version = self.version("CSKU-ITEM-090")
		code = company_skus.company_sku(version.name, self.owner, make=True)
		for user in (self.reviewer, self.viewer):
			frappe.set_user(user)
			self.assertEqual(company_skus.company_sku(version.name, self.owner), code)
			with self.assertRaises(frappe.PermissionError):
				company_skus.company_sku(version.name, self.shop, make=True)
			with self.assertRaises(frappe.PermissionError):
				frappe.get_doc({"doctype": DOCTYPE, "sku": version.name, "company": self.shop}).insert()

	def test_the_owner_is_the_one_of_pim_settings_when_the_product_names_none(self):
		frappe.db.set_value("PIM Product Model", self.model.name, "owning_business", None)
		frappe.db.set_single_value("PIM Settings", "default_owning_business", self.other)
		version = self.version("CSKU-ITEM-100")
		self.assertEqual(company_skus.owner_of(version.name), self.other)
		frappe.set_user(self.editor)
		self.assertTrue(company_skus.company_sku(version.name, self.other, make=True))
		with self.assertRaises(frappe.PermissionError):
			company_skus.company_sku(version.name, self.owner, make=True)

	# ---- kept, not deleted

	def test_a_code_is_switched_off_and_not_deleted(self):
		version = self.version("CSKU-ITEM-110")
		code = company_skus.company_sku(version.name, self.shop, make=True)
		name = frappe.db.get_value(DOCTYPE, {"code": code}, "name")
		for user in (self.editor, self.manager):
			frappe.set_user(user)
			with self.assertRaises((frappe.PermissionError, frappe.ValidationError)):
				frappe.delete_doc(DOCTYPE, name)
		# Past the rights of the role, the record itself still says no to a catalogue login.
		with self.assertRaises(frappe.ValidationError):
			frappe.delete_doc(DOCTYPE, name, ignore_permissions=True)
		frappe.set_user(self.editor)
		doc = frappe.get_doc(DOCTYPE, name)
		doc.enabled = 0
		with self.assertRaises(frappe.PermissionError):
			doc.save()
		frappe.set_user(self.manager)
		doc = frappe.get_doc(DOCTYPE, name)
		doc.enabled = 0
		doc.save()
		self.assertEqual(api.company_skus(sku=version.name), {})
		self.assertEqual(api.company_sku_owner(code)["enabled"], False)
		# The company has one code for the item, for good: no second one, and the first one back.
		before = _counter()
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc({"doctype": DOCTYPE, "sku": version.name, "company": self.shop}).insert()
		self.assertEqual(company_skus.company_sku(version.name, self.shop, make=True), code)
		self.assertEqual(_counter(), before)
		doc.enabled = 1
		doc.save()
		self.assertEqual(api.company_skus(sku=version.name), {self.shop: code})

	def test_removing_examples_and_a_system_manager_are_not_held_back(self):
		version = self.version("CSKU-ITEM-120")
		first = company_skus.company_sku(version.name, self.owner, make=True)
		second = company_skus.company_sku(version.name, self.shop, make=True)
		frappe.set_user(self.manager)
		frappe.delete_doc(
			DOCTYPE,
			frappe.db.get_value(DOCTYPE, {"code": first}, "name"),
			ignore_permissions=True,
			flags={REMOVAL_FLAG: True},
		)
		frappe.set_user("Administrator")
		frappe.delete_doc(DOCTYPE, frappe.db.get_value(DOCTYPE, {"code": second}, "name"))
		self.assertEqual(frappe.db.count(DOCTYPE, {"sku": version.name}), 0)
		# A code that was given is not given again, also after its record is gone.
		third = company_skus.company_sku(version.name, self.owner, make=True)
		self.assertGreater(code_number(third), code_number(second))

	# ---- for the store app

	def test_the_store_app_reads_who_sells_an_item_and_whose_a_code_is(self):
		self.assertIn("company_skus", api.__all__)
		self.assertIn("company_sku_owner", api.__all__)
		version = self.version("CSKU-ITEM-130")
		pack = make_offer("CSKU-PACK-130", version.name, "Box of 6", quantity=6)
		self.assertEqual(api.company_skus(item_code="CSKU-ITEM-130"), {})
		owner_code = company_skus.company_sku(version.name, self.owner, make=True)
		shop_code = company_skus.company_sku(version.name, self.shop, make=True)
		wanted = {self.owner: owner_code, self.shop: shop_code}
		self.assertEqual(api.company_skus(item_code="CSKU-ITEM-130"), wanted)
		self.assertEqual(api.company_skus(sku=version.name), wanted)
		self.assertEqual(api.company_skus(sku=version.sku_code), wanted)
		self.assertEqual(list(api.company_skus(sku=version.name)), [self.owner, self.shop])
		self.assertEqual(api.company_skus(), {})
		self.assertEqual(api.company_skus(item_code="CSKU-NO-SUCH-ITEM"), {})
		self.assertEqual(api.company_skus(sku="PIM-000000"), {})
		self.assertEqual(
			api.company_sku_owner(shop_code),
			{
				"sku_code": version.sku_code,
				"item_code": "CSKU-ITEM-130",
				"company": self.shop,
				"enabled": True,
			},
		)
		self.assertEqual(api.company_sku_owner(owner_code)["company"], self.owner)
		# An item's own code and a pack's code are not a company's.
		for code in (version.sku_code, pack.store_sku, "CSKU-ITEM-130", "", None, "PIM-000000"):
			self.assertIsNone(api.company_sku_owner(code), code)

	def test_an_item_code_means_the_item_in_use(self):
		old = self.version("CSKU-ITEM-140")
		company_skus.company_sku(old.name, self.owner, make=True)
		old.enabled = 0
		old.save()
		new = make_sku(self.model.name, "CSKU-ITEM-140")
		code = company_skus.company_sku(new.name, self.shop, make=True)
		self.assertEqual(api.company_skus(item_code="CSKU-ITEM-140"), {self.shop: code})
