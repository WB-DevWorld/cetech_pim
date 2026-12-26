# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The line the PIM does not cross in ERPNext.

Until 0.16 (rule 1, decision D1): the PIM never writes an ERPNext Item, stock, price or ledger
record. On 18 Nov 2026 Frank moved D14 ("Yes, decide it now"): the PIM may make the ERPNext
Item for a new PIM SKU, through `services/items.py` and nothing else, when PIM Settings allows
it. This file was changed on purpose for that, and holds the PIM to exactly it:

- with the switch off, no PIM operation creates or changes an Item (the test from before 0.16);
- with it on, an Item is made only for a SKU saved without one, named after the SKU's PIM code,
  marked on the SKU, with every cost field empty, and still no price, stock or ledger record;
- nowhere in the app's code, other than `services/items.py`, is an Item written, and nowhere at
  all is a price, stock or ledger record written.

On 21 Dec 2026 Frank moved the line once more for pricing only (D34): the module ItemProduct
Pricing (`itemproduct_pricing/`) may write an Item Price when a person asks it to. That folder is
left out of the scan below and held by `test_itemproduct_pricing` to Item Price and its own
records; everything else stays as above.

On 22 Dec 2026 he moved it for one more label (D35): the Item the PIM makes also gets the cost
centre of its shop or business, as Selling Cost Center in one Item Defaults row.

On 26 Dec 2026 the line was moved for the units of a stock item, from the owner's description of
selling units (D77): for a pack saved in the PIM, `services/items.py` may add one row to the table
of units of an Item the PIM made (UOM Conversion Detail: the unit, and how many of the stock unit
are in it), when PIM Settings has "The PIM Also Writes the Units of Its Items" ticked as well. That
box starts unticked. A row that is there is never changed or removed, a UOM is never made, an Item
that came from ERPNext is never touched, and everything else stays as above.
"""

import os
import re
from unittest.mock import patch

import frappe

from cetech_pim.services import items
from cetech_pim.services.health import refresh_all
from cetech_pim.tests.base import PIMTestCase
from cetech_pim.tests.factories import (
	default_uom,
	ensure_measured_uom,
	ensure_uom,
	leaf_item_group,
	make_attribute,
	make_family,
	make_group,
	make_instance,
	make_item,
	make_listing,
	make_mapping,
	make_media_asset,
	make_model,
	make_offer,
	make_offer_logistics,
	make_option,
	make_private_file,
	make_product_media,
	make_sku_logistics,
	make_surface,
	make_system,
	make_user,
)

OPERATIONAL_FIELDS = (
	"item_code",
	"item_name",
	"item_group",
	"stock_uom",
	"is_stock_item",
	"disabled",
	"valuation_rate",
	"standard_rate",
	"valuation_method",
	"has_batch_no",
	"has_serial_no",
	"is_purchase_item",
	"is_sales_item",
	"opening_stock",
	"weight_per_unit",
	"weight_uom",
	"modified",
)


# Records the PIM never writes, with the switch on or off.
NEVER_WRITTEN = (
	"Item Price",
	"Pricing Rule",
	"Bin",
	"Stock Ledger Entry",
	"Stock Entry",
	"Stock Reconciliation",
	"Serial and Batch Bundle",
	"GL Entry",
	"Payment Ledger Entry",
	"Journal Entry",
	"Item Group",
	"Warehouse",
	"UOM",
)

APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# The pricing module (D34), which this scan leaves to its own test.
PRICING_MODULE = "itemproduct_pricing"
# The one module that may write an Item.
ITEM_WRITER = os.path.join("services", "items.py")
# D77 (26 Dec 2026): the rows of an Item's table of units. The one module above may add one, and
# no other code in the app may write one at all.
UNIT_ROWS = "UOM Conversion Detail"

ITEM_WRITE = re.compile(
	r'"doctype":\s*"Item"|new_doc\(\s*"Item"|set_value\(\s*"Item"|delete_doc\(\s*"Item"'
	r'|rename_doc\(\s*"Item"'
	r'|"doctype":\s*"UOM Conversion Detail"'
	r"|(update|insert\s+into|replace\s+into|delete\s+from)\s+`tabItem`",
	re.IGNORECASE,
)


def _write_pattern(doctypes):
	names = "|".join(re.escape(doctype) for doctype in doctypes)
	return re.compile(
		rf'"doctype":\s*"({names})"|new_doc\(\s*"({names})"|set_value\(\s*"({names})"'
		rf'|delete_doc\(\s*"({names})"|rename_doc\(\s*"({names})"'
		rf"|(update|insert\s+into|replace\s+into|delete\s+from)\s+`tab({names})`",
		re.IGNORECASE,
	)


def writes_outside_the_item_writer(root=APP_ROOT):
	"""Every place in the app's code that writes an Item or a record in NEVER_WRITTEN.

	A write of an Item in `services/items.py` is the one allowed, and since D77 a new row of an
	Item's units there. Tests are not app code.
	"""
	pattern = _write_pattern(("Item", UNIT_ROWS, *NEVER_WRITTEN))
	found = []
	for folder, subfolders, files in os.walk(root):
		subfolders[:] = [name for name in subfolders if name not in ("tests", "node_modules", "__pycache__")]
		# D34 (Frank, 21 Dec 2026): the pricing module, ItemProduct Pricing, may write an Item
		# Price when a person presses "Use as the price". It is held to that, and to nothing else,
		# by test_itemproduct_pricing; the rest of the PIM stays under rule 1 here.
		if folder == root:
			subfolders[:] = [name for name in subfolders if name != PRICING_MODULE]
		for filename in files:
			if not filename.endswith(".py"):
				continue
			path = os.path.join(folder, filename)
			relative = os.path.relpath(path, root)
			with open(path, encoding="utf-8") as handle:
				text = handle.read()
			for match in pattern.finditer(text):
				if relative == ITEM_WRITER and ITEM_WRITE.fullmatch(match.group(0)):
					continue
				found.append(f"{relative}: {match.group(0)}")
	return found


def _never_written_counts():
	return {doctype: frappe.db.count(doctype) for doctype in NEVER_WRITTEN}


def _item_children_not_of(items_made):
	"""Child rows of every Item, except those of the Items the PIM made in this test."""
	counts = {}
	for field in frappe.get_meta("Item").get_table_fields():
		counts[field.options] = frappe.db.count(
			field.options,
			{"parenttype": "Item", "parent": ["not in", list(items_made) or [""]]},
		)
	return counts


def _item_snapshot(item_name):
	meta = frappe.get_meta("Item")
	fields = [field for field in OPERATIONAL_FIELDS if field == "modified" or meta.has_field(field)]
	return frappe.db.get_value("Item", item_name, fields, as_dict=True)


def _item_and_its_units(item_name):
	"""Every field and child row ERPNext holds of the Item, and apart from them its rows of units."""
	whole = frappe.get_doc("Item", item_name).as_dict()
	return whole, whole.pop("uoms")


class TestPIMSafetyBoundary(PIMTestCase):
	def tearDown(self):
		frappe.db.set_single_value("PIM Settings", "make_erp_items", 0)
		frappe.db.set_single_value("PIM Settings", items.UNITS_FIELD, 0)
		super().tearDown()

	def test_pim_operations_do_not_mutate_stock_gl_or_item(self):
		"""Stock ledger, GL, and ERP Item state stay unchanged across PIM edits.

		This is the regression test for catalogue saves, including PIM SKU linking. It runs with
		"The PIM Makes ERPNext Items" off, which is how every site starts.
		"""
		frappe.db.set_single_value("PIM Settings", "make_erp_items", 0)
		item = make_item("PIM-SAFE-001", item_name="Safety Drill", is_stock_item=1)
		items_before = frappe.db.count("Item")
		centimeter = ensure_measured_uom("Centimeter", "Length")
		kilogram = ensure_measured_uom("Kg", "Weight")
		item.weight_per_unit = 0.5
		item.weight_uom = kilogram
		item.save()
		before_item = _item_snapshot(item.name)
		before = {
			"stock_ledger": frappe.db.count("Stock Ledger Entry"),
			"gl_entry": frappe.db.count("GL Entry"),
			"bin": frappe.db.count("Bin"),
			"item_price": frappe.db.count("Item Price"),
			"pricing_rule": frappe.db.count("Pricing Rule"),
			"item_group": frappe.db.count("Item Group"),
			"warehouse": frappe.db.count("Warehouse"),
			"uom": frappe.db.count("UOM"),
			"uom_conversion": frappe.db.count("UOM Conversion Detail"),
			"barcode": frappe.db.count("Item Barcode"),
		}

		group = make_group("safety", "Safety")
		voltage = make_attribute("safety_voltage", "Voltage", group.name, "Decimal", filterable=1)
		colour = make_attribute("safety_colour", "Colour", group.name, "Select")
		red = make_option(colour.name, "red", "Red")
		family = make_family(
			"safety_family",
			"Safety Family",
			[
				{"attribute": voltage.name, "required": 1, "sort_order": 1},
				{"attribute": colour.name, "required": 1, "sort_order": 2},
			],
		)
		model = make_model(
			"safety_model",
			"Safety Drill Model",
			family.name,
			[
				{"attribute": voltage.name, "value_decimal": 18},
				{"attribute": colour.name, "value_option": red.name},
			],
			manufacturer_model="SAFE-18",
		)
		sku = frappe.get_doc(
			{
				"doctype": "PIM SKU",
				"product_model": model.name,
				"erp_item": item.name,
				"item_code": "MUTATED",
				"stock_uom": "Box",
				"variant_label": "Retail pack",
				"enabled": 1,
			}
		).insert()
		sku.variant_label = "Retail pack revised"
		sku.stock_uom = "Box"
		sku.item_code = "MUTATED-AGAIN"
		sku.save()
		media_file = make_private_file("safety.png", is_private=1)
		private_before = frappe.db.get_value("File", media_file.name, "is_private")
		asset = make_media_asset("safety_primary", "Safety Primary", file=media_file.name)
		make_product_media(model.name, asset.name, "primary_image")
		self.assertEqual(frappe.db.get_value("File", media_file.name, "is_private"), private_before)
		make_sku_logistics(sku.name, length=5, dimension_uom=centimeter)
		safety_offer = make_offer("SAFE-BOX-50", sku.name, "Box of 50", quantity=50)
		make_offer_logistics(
			safety_offer.name,
			package_length=30,
			package_width=20,
			package_height=15,
			dimension_uom=centimeter,
			gross_weight=4.8,
			weight_uom=kilogram,
		)
		system = make_system("safety_commerce", "Safety Commerce")
		instance = make_instance("safety_staging", "Safety Staging", system.name, environment="Staging")
		surface = make_surface("safety_store", "Safety Store", instance.name, audiences=["retail"])
		listing = make_listing(safety_offer.name, surface.name, audiences=["retail"])
		make_mapping(instance.name, "PIM Listing", listing.name, "410")
		model.reload()
		model.attribute_values[0].value_decimal = 20
		model.save()

		after_item = _item_snapshot(item.name)
		self.assertEqual(before_item, after_item)
		self.assertEqual(frappe.db.count("Stock Ledger Entry"), before["stock_ledger"])
		self.assertEqual(frappe.db.count("GL Entry"), before["gl_entry"])
		self.assertEqual(frappe.db.count("Bin"), before["bin"])
		self.assertEqual(frappe.db.count("Item Price"), before["item_price"])
		self.assertEqual(frappe.db.count("Pricing Rule"), before["pricing_rule"])
		self.assertEqual(frappe.db.count("Item Group"), before["item_group"])
		self.assertEqual(frappe.db.count("Warehouse"), before["warehouse"])
		self.assertEqual(frappe.db.count("UOM"), before["uom"])
		self.assertEqual(frappe.db.count("UOM Conversion Detail"), before["uom_conversion"])
		self.assertEqual(frappe.db.count("Item Barcode"), before["barcode"])
		self.assertEqual(sku.item_code, item.item_code)
		self.assertEqual(sku.stock_uom, item.stock_uom)
		self.assertFalse(frappe.db.exists("Stock Ledger Entry", {"item_code": item.item_code}))
		self.assertFalse(frappe.db.exists("GL Entry", {"against": item.item_code}))

		model.reload()
		for row in list(model.attribute_values):
			if row.attribute == voltage.name:
				model.remove(row)
		model.save()
		refresh_all()
		self.assertEqual(model.base_publication_readiness, "Not Ready")
		self.assertGreater(model.blocking_quality_issue_count, 0)
		self.assertTrue(
			frappe.db.exists(
				"PIM Quality Issue",
				{"entity_name": model.name, "status": "Open", "blocks_readiness": 1},
			)
		)
		self.assertEqual(_item_snapshot(item.name), before_item)
		self.assertEqual(frappe.db.count("Stock Ledger Entry"), before["stock_ledger"])
		self.assertEqual(frappe.db.count("GL Entry"), before["gl_entry"])
		self.assertEqual(frappe.db.count("Bin"), before["bin"])
		self.assertEqual(frappe.db.count("Item Price"), before["item_price"])
		self.assertEqual(frappe.db.count("Pricing Rule"), before["pricing_rule"])
		self.assertEqual(frappe.db.count("Item Group"), before["item_group"])
		self.assertEqual(frappe.db.count("Warehouse"), before["warehouse"])
		self.assertEqual(frappe.db.count("UOM"), before["uom"])
		self.assertEqual(frappe.db.count("UOM Conversion Detail"), before["uom_conversion"])
		self.assertEqual(frappe.db.count("Item Barcode"), before["barcode"])
		# With the switch off, a SKU without an Item is refused and no Item is made.
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc({"doctype": "PIM SKU", "product_model": model.name, "enabled": 1}).insert()
		self.assertEqual(frappe.db.count("Item"), items_before)

	def test_with_the_switch_on_only_the_item_for_the_sku_is_made(self):
		"""The PIM makes the Item for a SKU saved without one, and nothing else in ERPNext."""
		frappe.db.set_single_value("PIM Settings", "make_erp_items", 1)
		frappe.db.set_single_value("PIM Settings", "new_item_group", leaf_item_group())
		frappe.db.set_single_value("PIM Settings", "new_item_stock_uom", default_uom())
		manager = "safety.manager@example.com"
		if not frappe.db.exists("User", manager):
			make_user(manager, "PIM Manager")
		existing = make_item("PIM-SAFE-002", item_name="Safety Saw", is_stock_item=1)
		existing_before = _item_snapshot(existing.name)
		centimeter = ensure_measured_uom("Centimeter", "Length")
		items_before = frappe.db.count("Item")
		never_before = _never_written_counts()
		children_before = _item_children_not_of([])

		group = make_group("safety_on", "Safety On")
		colour = make_attribute("safety_on_colour", "Colour", group.name, "Select")
		red = make_option(colour.name, "safety_on_red", "Red")
		blue = make_option(colour.name, "safety_on_blue", "Blue")
		family = make_family(
			"safety_on_family",
			"Safety On Family",
			[{"attribute": colour.name, "variant_dimension": 1, "sort_order": 1}],
		)
		model = make_model("safety_on_model", "Safety Saw Model", family.name)
		picked_model = make_model("safety_on_picked", "Safety Picked Model", family.name)

		frappe.set_user(manager)
		# One through the store app's call, one through an ordinary save, one with an Item picked.
		taken_in = items.create_sku_with_item(model.name, {colour.name: red.name})
		saved = frappe.get_doc(
			{
				"doctype": "PIM SKU",
				"product_model": model.name,
				"enabled": 1,
				"variant_values": [{"attribute": colour.name, "value_option": blue.name}],
			}
		).insert()
		picked = frappe.get_doc(
			{
				"doctype": "PIM SKU",
				"product_model": picked_model.name,
				"erp_item": existing.name,
				"enabled": 1,
				"variant_values": [{"attribute": colour.name, "value_option": red.name}],
			}
		).insert()
		frappe.set_user("Administrator")

		made = {taken_in["sku"]: taken_in["erp_item"], saved.name: saved.erp_item}
		# The SKU's later life writes nothing more in ERPNext.
		for sku_name in made:
			sku = frappe.get_doc("PIM SKU", sku_name)
			sku.save()
			make_sku_logistics(sku.name, length=5, dimension_uom=centimeter)
			offer = make_offer(f"{sku.sku_code}-ONE", sku.name, "1 saw", quantity=1)
			make_offer(f"{sku.sku_code}-TEN", sku.name, "Box of 10", quantity=10)
			self.assertEqual(offer.store_sku, sku.erp_item)

		self.assertEqual(frappe.db.count("Item"), items_before + len(made))
		for sku_name, item_name in made.items():
			sku = frappe.db.get_value(
				"PIM SKU", sku_name, ["sku_code", "erp_item", "item_made_by_pim"], as_dict=True
			)
			self.assertEqual(item_name, sku.sku_code)
			self.assertEqual(sku.erp_item, sku.sku_code)
			self.assertEqual(sku.item_made_by_pim, 1)
			item = frappe.get_doc("Item", item_name)
			self.assertEqual(item.item_code, sku.sku_code)
			for fieldname in items.COST_FIELDS:
				self.assertFalse(item.get(fieldname), f"{item_name}.{fieldname}")
			for row in item.get("item_defaults") or []:
				for fieldname in (
					"default_price_list",
					"buying_cost_center",
					"selling_cost_center",
					"expense_account",
					"income_account",
				):
					self.assertFalse(row.get(fieldname), f"{item_name} default {fieldname}")
		self.assertEqual(picked.item_made_by_pim, 0)
		self.assertEqual(_item_snapshot(existing.name), existing_before)
		self.assertEqual(_never_written_counts(), never_before)
		# Child rows of every other Item are untouched; the new Items' own rows belong to them.
		self.assertEqual(_item_children_not_of(made.values()), children_before)
		for doctype in ("Bin", "Stock Ledger Entry", "Item Price"):
			self.assertFalse(frappe.db.exists(doctype, {"item_code": ["in", list(made.values())]}), doctype)

	def test_with_the_units_switch_on_only_one_row_of_units_is_written(self):
		"""D77: a pack adds one row to the units of an Item the PIM made, and nothing else in ERPNext."""
		frappe.db.set_single_value("PIM Settings", "make_erp_items", 1)
		frappe.db.set_single_value("PIM Settings", "new_item_group", leaf_item_group())
		frappe.db.set_single_value("PIM Settings", "new_item_stock_uom", default_uom())
		self.assertEqual(frappe.get_meta("PIM Settings").get_field(items.UNITS_FIELD).default, "0")
		frappe.db.set_single_value("PIM Settings", items.UNITS_FIELD, 0)
		manager = "safety.manager@example.com"
		if not frappe.db.exists("User", manager):
			make_user(manager, "PIM Manager")
		carton = ensure_uom("Carton")
		existing = make_item("PIM-SAFE-003", item_name="Safety Plane", is_stock_item=1)
		group = make_group("safety_units", "Safety Units")
		colour = make_attribute("safety_units_colour", "Colour", group.name, "Select")
		red = make_option(colour.name, "safety_units_red", "Red")
		family = make_family(
			"safety_units_family",
			"Safety Units Family",
			[{"attribute": colour.name, "variant_dimension": 1, "sort_order": 1}],
		)
		model = make_model("safety_units_model", "Safety Plane Model", family.name)
		picked_model = make_model("safety_units_picked", "Safety Picked Plane", family.name)
		frappe.set_user(manager)
		made = items.create_sku_with_item(model.name, {colour.name: red.name})
		picked = frappe.get_doc(
			{
				"doctype": "PIM SKU",
				"product_model": picked_model.name,
				"erp_item": existing.name,
				"enabled": 1,
				"variant_values": [{"attribute": colour.name, "value_option": red.name}],
			}
		).insert()
		frappe.set_user("Administrator")
		item_name = made["erp_item"]
		rows_before = frappe.db.count(UNIT_ROWS)
		never_before = _never_written_counts()
		children_before = _item_children_not_of([item_name])
		existing_before = _item_snapshot(existing.name)
		item_before, units_before = _item_and_its_units(item_name)

		# With the box unticked, which is how every site starts, a pack touches no Item at all.
		frappe.set_user(manager)
		pack = make_offer("SAFE-CARTON-72", made["sku"], "Carton of 72", quantity=72, pack_unit=carton)
		of_erpnext = make_offer("SAFE-THEIRS-72", picked.name, "Carton of 72", quantity=72, pack_unit=carton)
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.count(UNIT_ROWS), rows_before)
		self.assertEqual(_item_and_its_units(item_name), (item_before, units_before))

		# With it ticked, saving the pack writes its row once. The Item that came from ERPNext gets
		# none, and a unit ERPNext does not have is not made.
		frappe.db.set_single_value("PIM Settings", items.UNITS_FIELD, 1)
		frappe.set_user(manager)
		pack.save()
		pack.save()
		of_erpnext.save()
		words = frappe.get_meta("PIM Sellable Offer").get_field("pack_unit").options.split("\n")
		unknown = next(word for word in words if word and not frappe.db.exists("UOM", word))
		make_offer("SAFE-OTHER-144", made["sku"], f"{unknown} of 144", quantity=144, pack_unit=unknown)
		frappe.set_user("Administrator")

		item_after, units_after = _item_and_its_units(item_name)
		added = [row for row in units_after if row not in units_before]
		self.assertEqual(len(added), 1)
		self.assertEqual([row for row in units_after if row not in added], units_before)
		row = frappe.get_doc(UNIT_ROWS, added[0].name)
		self.assertEqual((row.parent, row.uom, row.conversion_factor), (item_name, carton, 72))
		self.assertEqual(set(items.UNIT_ROW_FIELDS), {"uom", "conversion_factor"})
		self.assertEqual(
			{df.fieldname for df in row.meta.fields if row.get(df.fieldname)}, {"uom", "conversion_factor"}
		)
		# Of the Item itself only when it was last changed, and by whom: a form of it open on a
		# screen then asks to be loaded again and cannot be saved over the new row.
		changed = {key for key in item_before if item_before[key] != item_after[key]}
		self.assertEqual(changed - {"modified_by"}, {"modified"})
		self.assertEqual(frappe.db.count(UNIT_ROWS), rows_before + 1)
		self.assertEqual(_item_snapshot(existing.name), existing_before)
		self.assertEqual(_item_children_not_of([item_name]), children_before)
		self.assertEqual(_never_written_counts(), never_before)
		for doctype in ("Bin", "Stock Ledger Entry", "Item Price"):
			self.assertFalse(frappe.db.exists(doctype, {"item_code": item_name}), doctype)

	def test_no_other_code_in_the_app_writes_an_item_price_stock_or_ledger(self):
		"""Only `services/items.py` writes an Item. No code in the app writes the records in NEVER_WRITTEN."""
		self.assertEqual(
			writes_outside_the_item_writer(),
			[],
			"Only services/items.py may write an ERPNext Item, and no PIM code may write these records.",
		)

	def test_the_item_writer_sets_only_the_agreed_fields(self):
		"""`services/items.py` names no cost, price or stock field among what it writes."""
		self.assertEqual(
			set(items.ITEM_FIELDS_WRITTEN),
			{
				"item_code",
				"item_name",
				"item_group",
				"stock_uom",
				"is_stock_item",
				"brand",
				"description",
				# Frank, 20 Dec 2026 ("PIM asks for the owner"): which company owns the goods. A label.
				"owning_company",
				# Frank, 22 Dec 2026 (D35): the shop or business that earns its sales. One Item Defaults
				# row: its company and Selling Cost Center, held by the test below.
				"item_defaults",
				# D57, 25 Dec 2026: the barcode of the pack, given by a person, behind a switch that starts off.
				"barcodes",
			},
		)
		self.assertFalse(set(items.ITEM_FIELDS_WRITTEN).intersection(items.COST_FIELDS))
		self.assertFalse(set(items.ITEM_FIELDS_WRITTEN).intersection(OPERATIONAL_FIELDS[5:]))

	def test_of_the_item_s_defaults_only_the_company_and_selling_cost_centre_are_set(self):
		"""D35: no account, price list, warehouse or supplier goes on the Item with its shop."""
		item = frappe.get_doc({"doctype": "Item"})
		get_value = frappe.db.get_value

		def company_of(doctype, *args, **kwargs):
			return "A Company" if doctype == "Cost Center" else get_value(doctype, *args, **kwargs)

		with (
			patch.object(items.frappe.db, "get_value", side_effect=company_of),
			patch.object(type(item), "update_defaults_from_item_group"),
		):
			items._give_defaults(item, "A Shop")
		self.assertEqual(len(item.item_defaults), 1)
		row = item.item_defaults[0]
		filled = {df.fieldname for df in row.meta.fields if row.get(df.fieldname)}
		self.assertEqual(filled, {"company", "selling_cost_center"})
