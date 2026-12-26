# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The PIM tells ERPNext how many pieces are in a pack (D77, the part that widens standing rule 1).

Off by default. With "The PIM Also Writes the Units of Its Items" ticked in PIM Settings, saving a
pack such as Carton of 72 of an Item the PIM made writes one row in that Item's table of units,
through `services/items.py`. What the PIM must never do here is in `test_safety_boundary`.
"""

import frappe

from cetech_pim.services import items, simple
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	default_uom,
	ensure_uom,
	leaf_item_group,
	make_attribute,
	make_family,
	make_group,
	make_item,
	make_model,
	make_offer,
	make_option,
	make_sku,
	make_user,
)

UNIT_ROWS = "UOM Conversion Detail"
OFFER = "PIM Sellable Offer"


def switch(units=1, making=1, editors=0):
	frappe.db.set_single_value("PIM Settings", "make_erp_items", making)
	frappe.db.set_single_value("PIM Settings", "editors_make_erp_items", editors)
	frappe.db.set_single_value("PIM Settings", items.UNITS_FIELD, units)
	if making:
		frappe.db.set_single_value("PIM Settings", "new_item_group", leaf_item_group())
		frappe.db.set_single_value("PIM Settings", "new_item_stock_uom", default_uom())


def loose_unit():
	"""A unit goods are sold in parts of, made here and never counted whole: whether the site's own
	units take half a piece is the site's business, and a test that needs one that does makes it."""
	name = "PIM Test Loose Unit"
	if not frappe.db.exists("UOM", name):
		frappe.get_doc({"doctype": "UOM", "uom_name": name, "enabled": 1, "must_be_whole_number": 0}).insert()
	return name


def unit_rows(item):
	"""The Item's table of units as ERPNext holds it, without the stock unit's own row."""
	stock_uom = frappe.db.get_value("Item", item, "stock_uom")
	return {
		row.uom: row.conversion_factor
		for row in frappe.get_all(
			UNIT_ROWS,
			filters={"parent": item, "parenttype": "Item", "parentfield": "uoms"},
			fields=["uom", "conversion_factor"],
		)
		if row.uom != stock_uom
	}


class ItemUnits(PIMTestCase):
	"""A toothbrush in red and blue whose Items the PIM made, and one whose Item came from ERPNext."""

	def setUp(self):
		super().setUp()
		for unit in ("Pack", "Carton"):
			ensure_uom(unit)
		switch(units=0)
		self.manager = make_user("item-units-manager@example.com", "PIM Manager").name
		self.editor = make_user("item-units-editor@example.com", "PIM Editor").name
		self.reviewer = make_user("item-units-reviewer@example.com", "PIM Reviewer").name
		group = make_group("iu_group", "Item units")
		colour = make_attribute("iu_colour", "Colour", group.name, "Select").name
		family = make_family(
			"iu_family", "Item units", [{"attribute": colour, "variant_dimension": 1, "sort_order": 1}]
		)
		self.model = make_model("iu_model", "Toothbrush", family.name).name
		self.colour = colour
		frappe.set_user(self.manager)
		self.made = {}
		for code in ("red", "blue"):
			option = make_option(colour, f"iu_{code}", code.title()).name
			self.made[code] = frappe._dict(items.create_sku_with_item(self.model, {colour: option}))
		frappe.set_user("Administrator")
		self.red, self.blue = self.made["red"], self.made["blue"]
		# Goods ERPNext had before the PIM: the PIM links to this Item and never writes it.
		self.theirs_model = make_model("iu_theirs", "Soap", family.name).name
		self.theirs_item = make_item("IU-SOAP", item_name="Soap").name
		self.theirs = make_sku(
			self.theirs_model,
			self.theirs_item,
			variant_values=[
				{"attribute": colour, "value_option": make_option(colour, "iu_white", "White").name}
			],
		).name

	def tearDown(self):
		switch(units=0, making=0)
		super().tearDown()

	def pack(self, sku, label, quantity, unit, user=None, **values):
		frappe.set_user(user or self.manager)
		try:
			return frappe.get_doc(
				{
					"doctype": OFFER,
					"sku": sku,
					"display_label": label,
					"quantity": quantity,
					"pack_unit": unit,
					"enabled": 1,
					**values,
				}
			).insert()
		finally:
			frappe.set_user("Administrator")

	def notes(self, user=None, product=None):
		frappe.set_user(user or self.manager)
		try:
			return simple.product(product or self.model).get("item_units")
		finally:
			frappe.set_user("Administrator")


class TestThePIMTellsERPNextAPack(ItemUnits):
	def test_switched_off_nothing_is_written_and_the_page_is_as_it_was(self):
		self.assertEqual(frappe.get_meta("PIM Settings").get_field(items.UNITS_FIELD).default, "0")
		before = frappe.db.get_value("Item", self.red.erp_item, "modified")
		rows = frappe.db.count(UNIT_ROWS)
		self.pack(self.red.sku, "Carton of 72", 72, "Carton")
		self.assertEqual(frappe.db.count(UNIT_ROWS), rows)
		self.assertEqual(frappe.db.get_value("Item", self.red.erp_item, "modified"), before)
		self.assertIsNone(self.notes())
		frappe.set_user(self.manager)
		with self.assertRaises(frappe.ValidationError):
			simple.tell_item_units(self.model)
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.count(UNIT_ROWS), rows)
		# The first switch alone decides nothing either: both boxes are needed.
		switch(units=1, making=0)
		self.pack(self.red.sku, "Pack of 6", 6, "Pack")
		self.assertEqual(frappe.db.count(UNIT_ROWS), rows)
		self.assertIsNone(self.notes())

	def test_saving_a_pack_writes_one_row_and_nothing_else_on_the_item(self):
		switch()
		item = frappe.get_doc("Item", self.red.erp_item)
		before = {
			key: value
			for key, value in item.as_dict().items()
			if key not in ("modified", "modified_by", "uoms")
		}
		rows = frappe.db.count(UNIT_ROWS)
		offer = self.pack(self.red.sku, "Carton of 72", 72, "Carton")
		self.assertEqual(frappe.db.count(UNIT_ROWS), rows + 1, "exactly one row")
		self.assertEqual(unit_rows(self.red.erp_item), {"Carton": 72})
		self.assertEqual(unit_rows(self.blue.erp_item), {}, "the other version is another Item")
		after = frappe.get_doc("Item", self.red.erp_item)
		self.assertEqual({key: value for key, value in after.as_dict().items() if key in before}, before)
		self.assertEqual([row.idx for row in after.uoms], [1, 2])
		# The offer itself is what it was: a pack of the PIM, not an ERPNext unit somebody chose.
		self.assertEqual((offer.offer_mapping, offer.erp_uom or None), ("PIM Package", None))
		# ERPNext reads the row as its own, and takes the Item when it is saved there.
		from erpnext.stock.get_item_details import get_conversion_factor

		self.assertEqual(get_conversion_factor(self.red.erp_item, "Carton")["conversion_factor"], 72)
		after.save()
		self.assertEqual(unit_rows(self.red.erp_item), {"Carton": 72})
		self.assertEqual(self.notes(), {"lines": [], "can_tell": False})

	def test_the_item_says_where_the_row_came_from_and_an_open_form_must_reload(self):
		switch()
		open_on_a_screen = frappe.get_doc("Item", self.red.erp_item)
		self.pack(self.red.sku, "Carton of 72", 72, "Carton")
		said = frappe.get_all(
			"Comment",
			filters={
				"reference_doctype": "Item",
				"reference_name": self.red.erp_item,
				"comment_type": "Info",
			},
			pluck="content",
		)
		self.assertEqual(len(said), 1)
		self.assertIn("one Carton is 72", said[0])
		self.assertIn("Carton of 72", said[0])
		open_on_a_screen.description = "Typed before the pack was saved"
		with self.assertRaises(frappe.TimestampMismatchError):
			open_on_a_screen.save()
		self.assertEqual(unit_rows(self.red.erp_item), {"Carton": 72})

	def test_saving_the_pack_again_writes_no_second_row(self):
		switch()
		offer = self.pack(self.red.sku, "Carton of 72", 72, "Carton")
		rows = frappe.db.count(UNIT_ROWS)
		modified = frappe.db.get_value("Item", self.red.erp_item, "modified")
		offer.display_label = "Carton (72 brushes)"
		offer.save()
		self.assertEqual(frappe.db.count(UNIT_ROWS), rows)
		self.assertEqual(frappe.db.get_value("Item", self.red.erp_item, "modified"), modified)

	def test_only_a_named_pack_of_a_whole_number_is_a_unit(self):
		switch()
		# Half of something is offered only of goods counted in a unit that takes parts. The stock unit
		# of the other versions is counted whole where ERPNext counts it whole, so one version gets a
		# unit of its own.
		loose = loose_unit()
		option = make_option(self.colour, "iu_green", "Green").name
		frappe.set_user(self.manager)
		try:
			green = frappe._dict(
				items.create_sku_with_item(self.model, {self.colour: option}, stock_uom=loose)
			)
		finally:
			frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value("Item", green.erp_item, "stock_uom"), loose)
		rows = frappe.db.count(UNIT_ROWS)
		self.pack(self.red.sku, "1 piece", 1, None)
		self.pack(self.red.sku, "10 together", 10, None)
		self.pack(green.sku, "Half a kilo", 0.5, "Bag")
		self.pack(self.blue.sku, "Carton, switched off", 72, "Carton", enabled=0)
		self.assertEqual(frappe.db.count(UNIT_ROWS), rows)
		self.assertEqual(self.notes(), {"lines": [], "can_tell": False})

	def test_an_item_that_came_from_erpnext_is_never_touched(self):
		switch()
		before = frappe.db.get_value("Item", self.theirs_item, "modified")
		self.pack(self.theirs, "Carton of 72", 72, "Carton")
		self.assertEqual(unit_rows(self.theirs_item), {})
		self.assertEqual(frappe.db.get_value("Item", self.theirs_item, "modified"), before)
		self.assertEqual(self.notes(product=self.theirs_model), {"lines": [], "can_tell": False})
		frappe.set_user(self.manager)
		simple.tell_item_units(self.theirs_model)
		frappe.set_user("Administrator")
		self.assertEqual(unit_rows(self.theirs_item), {})
		# Nor one whose code is not a PIM code, whatever the SKU says.
		frappe.db.set_value("PIM SKU", self.theirs, "item_made_by_pim", 1)
		self.pack(self.theirs, "Pack of 6", 6, "Pack")
		self.assertEqual(unit_rows(self.theirs_item), {})


class TestWhatIsNeverDone(ItemUnits):
	def _erpnext_says(self, item, unit, number):
		doc = frappe.get_doc("Item", item)
		doc.append("uoms", {"uom": unit, "conversion_factor": number})
		doc.save()

	def test_a_number_erpnext_already_holds_is_left_alone_and_the_page_says_so(self):
		switch()
		self._erpnext_says(self.red.erp_item, "Carton", 48)
		modified = frappe.db.get_value("Item", self.red.erp_item, "modified")
		self.pack(self.red.sku, "Carton of 72", 72, "Carton")
		self.assertEqual(unit_rows(self.red.erp_item), {"Carton": 48})
		self.assertEqual(frappe.db.get_value("Item", self.red.erp_item, "modified"), modified)
		notes = self.notes()
		self.assertFalse(notes["can_tell"])
		self.assertEqual(
			notes["lines"],
			[
				"Red · Carton of 72: ERPNext says one Carton is 48 Nos, and this pack has 72. The PIM changed nothing in ERPNext. Whoever looks after stock items decides which is right, and changes the pack here or the unit on the stock item there."
			],
		)
		frappe.set_user(self.manager)
		simple.tell_item_units(self.model)
		frappe.set_user("Administrator")
		self.assertEqual(unit_rows(self.red.erp_item), {"Carton": 48})
		# The same number is nothing to say.
		self.pack(self.blue.sku, "Carton of 72", 72, "Carton")
		self.assertEqual(len(self.notes()["lines"]), 1)

	def test_a_pack_whose_number_is_changed_later_does_not_change_erpnext(self):
		switch()
		offer = self.pack(self.red.sku, "Carton of 72", 72, "Carton")
		offer.quantity = 48
		offer.display_label = "Carton of 48"
		offer.save()
		self.assertEqual(unit_rows(self.red.erp_item), {"Carton": 72})
		self.assertIn("ERPNext says one Carton is 72 Nos, and this pack has 48", self.notes()["lines"][0])

	def test_a_second_pack_of_the_same_word_with_another_number_is_refused(self):
		switch()
		self.pack(self.red.sku, "Pack of 6", 6, "Pack")
		with self.assertRaises(frappe.ValidationError) as refused:
			self.pack(self.red.sku, "Pack of 12", 12, "Pack")
		words = str(refused.exception)
		self.assertIn("already sold as Pack of 6", words)
		self.assertIn("one Pack cannot be 6 and also 12", words)
		self.assertIn("Call this pack something else", words)
		self.assertEqual(unit_rows(self.red.erp_item), {"Pack": 6})
		# Another word is another unit, and another version is another Item.
		self.pack(self.red.sku, "Carton of 12", 12, "Carton")
		self.pack(self.blue.sku, "Pack of 12", 12, "Pack")
		self.assertEqual(unit_rows(self.red.erp_item), {"Pack": 6, "Carton": 12})
		self.assertEqual(unit_rows(self.blue.erp_item), {"Pack": 12})

	def test_a_pair_from_before_the_switch_can_still_be_saved(self):
		small = self.pack(self.red.sku, "Pack of 6", 6, "Pack")
		large = self.pack(self.red.sku, "Pack of 12", 12, "Pack")
		switch()
		self.assertEqual(
			self.notes()["lines"][0], "Red · Pack of 6: ERPNext does not know yet that one Pack is 6 Nos."
		)
		large.reload()
		large.display_label = "Pack of twelve"
		large.save()
		self.assertEqual(unit_rows(self.red.erp_item), {"Pack": 12}, "the one that is saved first is told")
		small.reload()
		small.minimum_quantity = 2
		small.save()
		self.assertEqual(unit_rows(self.red.erp_item), {"Pack": 12})
		self.assertIn("ERPNext says one Pack is 12 Nos, and this pack has 6", self.notes()["lines"][0])
		# Changing what makes it a pack is asked the rule.
		small.quantity = 8
		self.assertRaises(frappe.ValidationError, small.save)

	def test_a_unit_erpnext_does_not_have_is_not_made_and_the_page_names_it(self):
		switch()
		self.assertFalse(frappe.db.exists("UOM", "Pallet"))
		units = frappe.db.count("UOM")
		self.pack(self.red.sku, "Pallet of 720", 720, "Pallet")
		self.assertEqual(frappe.db.count("UOM"), units)
		self.assertEqual(unit_rows(self.red.erp_item), {})
		notes = self.notes()
		self.assertFalse(notes["can_tell"])
		self.assertEqual(
			notes["lines"],
			[
				"Red · Pallet of 720: ERPNext has no unit called Pallet, so it was not told that one Pallet is 720 Nos. Whoever looks after ERPNext adds the unit Pallet there. Then it can be told from here."
			],
		)
		ensure_uom("Pallet")
		notes = self.notes()
		self.assertTrue(notes["can_tell"])
		self.assertEqual(
			notes["lines"], ["Red · Pallet of 720: ERPNext does not know yet that one Pallet is 720 Nos."]
		)
		frappe.set_user(self.manager)
		page = simple.tell_item_units(self.model)
		frappe.set_user("Administrator")
		self.assertEqual(page["item_units"], {"lines": [], "can_tell": False})
		self.assertEqual(unit_rows(self.red.erp_item), {"Pallet": 720})

	def test_a_unit_that_is_switched_off_or_is_the_stock_unit_is_said_too(self):
		switch()
		frappe.db.set_value("UOM", "Carton", "enabled", 0)
		self.pack(self.red.sku, "Carton of 72", 72, "Carton")
		stock_unit = frappe.db.get_value("Item", self.blue.erp_item, "stock_uom")
		self.pack(self.blue.sku, "Twelve together", 12, None, erp_uom=None)
		frappe.db.set_value(OFFER, {"sku": self.blue.sku, "quantity": 12}, "pack_unit", stock_unit)
		self.assertEqual(unit_rows(self.red.erp_item), {})
		lines = sorted(self.notes()["lines"])
		self.assertEqual(len(lines), 2)
		self.assertIn(f"this stock item is counted in {stock_unit}", lines[0])
		self.assertIn("the unit Carton is switched off in ERPNext", lines[1])
		frappe.set_user(self.manager)
		simple.tell_item_units(self.model)
		frappe.set_user("Administrator")
		self.assertEqual((unit_rows(self.red.erp_item), unit_rows(self.blue.erp_item)), ({}, {}))


class TestWhoMayTellERPNext(ItemUnits):
	def test_an_editor_s_pack_waits_for_a_manager_unless_editors_may_make_items(self):
		switch()
		self.pack(self.red.sku, "Carton of 72", 72, "Carton", user=self.editor)
		self.assertEqual(unit_rows(self.red.erp_item), {}, "the pack is saved, and nothing is written")
		notes = self.notes(self.editor)
		self.assertFalse(notes["can_tell"])
		self.assertEqual(notes["lines"][-1], "A PIM Manager can tell ERPNext from this page.")
		frappe.set_user(self.editor)
		self.assertRaises(frappe.PermissionError, simple.tell_item_units, self.model)
		frappe.set_user("Administrator")
		self.assertTrue(self.notes(self.manager)["can_tell"])
		frappe.set_user(self.manager)
		simple.tell_item_units(self.model)
		frappe.set_user("Administrator")
		self.assertEqual(unit_rows(self.red.erp_item), {"Carton": 72})
		switch(editors=1)
		self.pack(self.blue.sku, "Carton of 72", 72, "Carton", user=self.editor)
		self.assertEqual(unit_rows(self.blue.erp_item), {"Carton": 72})

	def test_a_reviewer_reads_the_notes_and_tells_nothing(self):
		self.pack(self.red.sku, "Carton of 72", 72, "Carton")
		switch()
		notes = self.notes(self.reviewer)
		self.assertFalse(notes["can_tell"])
		self.assertEqual(len(notes["lines"]), 2)
		frappe.set_user(self.reviewer)
		self.assertRaises(frappe.PermissionError, simple.tell_item_units, self.model)
		frappe.set_user("Administrator")
		self.assertEqual(unit_rows(self.red.erp_item), {})

	def test_also_sell_in_packs_tells_erpnext_for_every_version(self):
		switch()
		frappe.set_user(self.manager)
		answer = simple.add_pack(self.model, "Carton of 72", 72, "Carton")
		frappe.set_user("Administrator")
		self.assertEqual((answer["added"], answer["failed"]), (2, []))
		self.assertEqual(unit_rows(self.red.erp_item), {"Carton": 72})
		self.assertEqual(unit_rows(self.blue.erp_item), {"Carton": 72})
		self.assertEqual(answer["product"]["item_units"], {"lines": [], "can_tell": False})
		# A second Carton with another number is refused for each version, in the page's own list.
		frappe.set_user(self.manager)
		answer = simple.add_pack(self.model, "Carton of 48", 48, "Carton")
		frappe.set_user("Administrator")
		self.assertEqual(answer["added"], 0)
		self.assertIn("Call this pack something else", answer["failed"][0]["message"])
		self.assertEqual(unit_rows(self.red.erp_item), {"Carton": 72})
