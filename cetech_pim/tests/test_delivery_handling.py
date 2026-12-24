# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""How a pack is handled on delivery (decision 6 of the integration plan, 5 Dec 2026; contract 1.5).

The PIM Manager sets each family's logistics profile and flags; the Editor enters sizes and where
they come from; only a PIM Reviewer or Manager ticks a pack's battery and flammable flags.
"""

import frappe

from cetech_pim.publication.contract import handling
from cetech_pim.services.logistics import set_handling_flags
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	ensure_measured_uom,
	make_attribute,
	make_family,
	make_group,
	make_instance,
	make_item,
	make_listing,
	make_model,
	make_offer,
	make_offer_logistics,
	make_sku,
	make_sku_logistics,
	make_surface,
	make_system,
	make_user,
)


class TestDeliveryHandling(PIMTestCase):
	def setUp(self):
		super().setUp()
		group = make_group("dh_group", "Delivery handling")
		note = make_attribute("dh_note", "Note", group.name, "Text")
		self.family = make_family("dh_family", "Delivery Handling", [{"attribute": note.name}])
		model = make_model(
			"dh_model", "Delivery Handling", self.family.name, [{"attribute": note.name, "value_text": "x"}]
		)
		item = make_item("DH-ITEM-1", item_name="Delivery handling")
		self.sku = make_sku(model.name, item.name)
		self.offer = make_offer("DH-OFFER-1", self.sku.name, "Single", quantity=1)
		self.editor = make_user("dh.editor@example.com", "PIM Editor").name
		self.reviewer = make_user("dh.reviewer@example.com", "PIM Reviewer").name

	def as_user(self, user, function, *args, **kwargs):
		frappe.set_user(user)
		try:
			return function(*args, **kwargs)
		finally:
			frappe.set_user("Administrator")

	def test_the_family_sets_the_profile_and_a_pack_may_add_a_flag(self):
		self.family.logistics_profile = "Bulky Truck Load"
		self.family.fragile = 1
		self.family.save()
		self.assertEqual(
			handling(self.family, None),
			{
				"logistics_profile": "Bulky Truck Load",
				"fragile": True,
				"contains_battery": False,
				"flammable": False,
			},
		)
		self.assertTrue(handling(self.family, {"flammable": True})["flammable"])
		# A pack never takes a family's flag away.
		self.assertTrue(handling(self.family, {"fragile": False})["fragile"])
		self.assertEqual(handling(None, None)["logistics_profile"], None)

	def test_a_profile_not_in_the_list_is_refused(self):
		self.family.logistics_profile = "Hovercraft"
		with self.assertRaises(frappe.ValidationError):
			self.family.save()

	def test_where_the_sizes_come_from(self):
		centimeter = ensure_measured_uom("Centimeter", "Length")
		row = make_sku_logistics(
			self.sku.name, length=5, dimension_uom=centimeter, measurement_source="From Supplier"
		)
		self.assertEqual(row.measurement_source, "From Supplier")
		row.measurement_source = "Guessed"
		with self.assertRaises(frappe.ValidationError):
			row.save()

	def test_an_editor_may_not_tick_the_battery_or_flammable_flag(self):
		frappe.set_user(self.editor)
		try:
			with self.assertRaises(frappe.PermissionError):
				make_offer_logistics(self.offer.name, contains_battery=1)
			pack = make_offer_logistics(self.offer.name, fragile=1)
			pack.flammable = 1
			with self.assertRaises(frappe.PermissionError):
				pack.save()
		finally:
			frappe.set_user("Administrator")

	def test_a_reviewer_sets_the_flags_without_changing_the_rest(self):
		result = self.as_user(self.reviewer, set_handling_flags, self.offer.name, 1, 0)
		self.assertEqual(result, {"contains_battery": 1, "flammable": 0})
		pack = frappe.get_doc("PIM Offer Logistics", self.offer.name)
		self.assertEqual((pack.contains_battery, pack.flammable, pack.fragile), (1, 0, 0))
		with self.assertRaises(frappe.PermissionError):
			self.as_user(self.editor, set_handling_flags, self.offer.name, 0, 1)

	def test_sent_abroad_is_the_pack_s_answer_or_its_family_s_and_empty_is_not_decided(self):
		from cetech_pim.api import sent_abroad

		system = make_system("dh_store", "Store")
		instance = make_instance("dh_store_live", "Store", system.name)
		surface = make_surface("dh_surface", "Shop", instance.name)
		listing = make_listing(self.offer.name, surface.name, audiences=["retail"]).name

		def told():
			return sent_abroad([listing])[listing]

		self.assertIsNone(told())
		self.family.sent_abroad = "No"
		self.family.save()
		self.assertEqual(told(), "no")
		pack = make_offer_logistics(self.offer.name, sent_abroad="Ask First")
		self.assertEqual(told(), "ask_first")
		pack.sent_abroad = "Perhaps"
		with self.assertRaises(frappe.ValidationError):
			pack.save()
		self.family.sent_abroad = "Perhaps"
		with self.assertRaises(frappe.ValidationError):
			self.family.save()

	def test_an_editor_may_not_say_that_a_pack_can_be_sent_abroad(self):
		frappe.set_user(self.editor)
		try:
			with self.assertRaises(frappe.PermissionError):
				make_offer_logistics(self.offer.name, sent_abroad="Yes")
		finally:
			frappe.set_user("Administrator")


class TestSearchKeyword(PIMTestCase):
	"""A text's search keyword (Frank's answers of 5 Dec 2026, section 2; contract 1.5)."""

	def setUp(self):
		super().setUp()
		group = make_group("kw_group", "Search keyword")
		note = make_attribute("kw_note", "Note", group.name, "Text")
		family = make_family("kw_family", "Search Keyword", [{"attribute": note.name}])
		self.model = make_model(
			"kw_model", "Search Keyword", family.name, [{"attribute": note.name, "value_text": "x"}]
		)

	def test_kept_as_one_line_of_plain_words(self):
		from cetech_pim.tests.factories import make_localized_content

		text = make_localized_content(self.model.name, search_keyword="  cordless\n drill   18V ")
		self.assertEqual(text.search_keyword, "cordless drill 18V")

	def test_longer_than_a_hundred_characters_is_refused(self):
		from cetech_pim.tests.factories import make_localized_content

		with self.assertRaises(frappe.ValidationError):
			make_localized_content(self.model.name, search_keyword="drill " * 20)

	def test_the_contract_carries_it(self):
		from cetech_pim.publication.contract import _content

		doc = frappe._dict(
			locale="en-GH",
			title="T",
			short_description=None,
			long_description=None,
			benefits=[],
			applications_text=None,
			seo_title=None,
			meta_description=None,
			search_keyword="cordless drill",
			slug="t",
		)
		self.assertEqual(_content(doc)["search_keyword"], "cordless drill")
