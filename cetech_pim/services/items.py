# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The one place where the PIM makes an ERPNext Item (D14, moved by Frank on 18 Nov 2026).

Until 0.16 the PIM only linked to Items made in ERPNext. Frank decided that the PIM may make
the Item for a CETECH item (a PIM SKU), so that products found in the shop with nothing in the
PIM can be taken in as new, and so that the Item code is the item's own PIM code (D21).

What this module writes, and nothing more:

- one ERPNext Item for one PIM SKU, with the SKU's PIM code (``PIM-000123``) as its Item code;
- its name, item group, stock unit, whether it is a stock item, and its brand when the product
  has one. The item group is the one of the product's family (`PIM Product Family.erp_item_group`),
  or PIM Settings' group for a family that has none (`item_group_for`);
- the shop or business that earns its sales, as Selling Cost Center in one Item Defaults row (D35,
  Frank, 22 Dec 2026): the product's choice, or its family's (`item_cost_centre.cost_centre_for`);
- its barcode, when a person gave one with the item and PIM Settings has "Barcode on New Items"
  ticked (D57): one Item Barcode row, checked digit by digit, and refused when another Item has it;
- for the undo of an import, the removal of an Item it made, once no SKU links it and nothing in
  ERPNext uses it: no price, no Bin, no variant, no other record (`remove_item_made_by_pim`).

What it never writes: an Item Price, a valuation or standard rate, opening stock, a Bin, a Stock
Ledger Entry, or any accounting record. Every cost field of the Item is left at ERPNext's empty
value. It never changes an Item that already exists. `tests/test_safety_boundary.py` holds the
PIM to this and fails if an Item is made anywhere else in the app.

It only happens when PIM Settings has "The PIM Makes ERPNext Items" ticked (off by default),
and only for a person who may (`ITEM_MAKER_ROLES`, and PIM Editors where their switch is on). With the box unticked everything is as
before 0.16: the ERPNext Item is picked, and a SKU without one is refused.

The Item is made while the SKU is being saved, in the same database transaction, behind a
savepoint (`PIMSKU.insert`): if the SKU is refused for any reason, the Item and the PIM code go
back with it, also where a caller catches the error and carries on.

For the store app: `create_sku_with_item` takes a product in as new.
"""

import frappe
from frappe import _
from frappe.utils import cint

from cetech_pim.services.item_cost_centre import cost_centre_for, required, shop_cost_centres

# Catalogue roles cannot make Items in ERPNext's own screens (D8), and that stays so. The PIM
# makes the Item on their behalf, so the PIM decides who may: a PIM Manager, as for every other
# setting that reaches outside the catalogue. A PIM Editor picks an Item, or asks, unless PIM Settings
# has "Editors Too" ticked (off by default; Frank, 22 Dec 2026: "Yes, as a switch you turn on").
# Only the making: taking away an Item the PIM made stays with these roles.
ITEM_MAKER_ROLES = frozenset({"PIM Manager", "System Manager"})
EDITORS_FIELD = "editors_make_erp_items"

# The only Item fields this module sets. Everything else is ERPNext's default.
ITEM_FIELDS_WRITTEN = (
	"item_code",
	"item_name",
	"item_group",
	"stock_uom",
	"is_stock_item",
	"brand",
	"description",
	# Which company owns the goods (ADR-0011 in CETECH-ERPNext; Frank, 20 Dec 2026: "PIM asks for the
	# owner"). Written only where the site's set-up made the field (CETECH-ERPNext
	# erpnext/receipts/receipt_templates.py). A label: no cost, price or stock.
	"owning_company",
	# One Item Defaults row, and of it only the company and its Selling Cost Center (D35; Frank, 22 Dec
	# 2026). ERPNext itself adds the item group's defaults to a new Item, as it does for any Item.
	"item_defaults",
	# One Item Barcode row, off until Barcode on New Items is ticked in PIM Settings (D57).
	"barcodes",
)

OWNER_FIELD = "owning_company"

# Cost, price and stock fields of an Item. They are never set here, and the safety test checks
# that an Item made by the PIM has each of them empty.
COST_FIELDS = (
	"valuation_rate",
	"standard_rate",
	"opening_stock",
	"last_purchase_rate",
)

BARCODE_FIELD = "barcode_on_new_items"
# ERPNext's names for barcodes of each length.
BARCODE_TYPES = {8: "EAN-8", 12: "UPC-A", 13: "EAN-13", 14: "GTIN-14"}

ITEM_NAME_LENGTH = 140
MAX_CODES_STEPPED_OVER = 50


def unit_for_new_item(chosen=None):
	"""The stock unit to put on a new SKU whose Item the PIM makes: the one chosen, else PIM Settings'.

	It is named on the record before the insert, because Frappe fills an empty Stock UOM with
	ERPNext's own default (such as "Nos") first, and the unit of PIM Settings was then never used.
	"""
	return chosen or settings().stock_uom


def settings():
	"""What PIM Settings says about making Items."""

	def value(fieldname):
		return frappe.db.get_single_value("PIM Settings", fieldname)

	# Read raw: where nothing is stored yet (before the first migrate on 0.16), the default is ticked.
	stock = _stored(STOCK_ITEM_FIELD)
	return frappe._dict(
		enabled=bool(cint(value("make_erp_items"))),
		editors=bool(cint(value(EDITORS_FIELD))),
		item_group=value("new_item_group") or None,
		stock_uom=value("new_item_stock_uom") or None,
		is_stock_item=1 if stock is None else cint(stock),
		owning_business=value("default_owning_business") or None,
		barcodes=bool(cint(value(BARCODE_FIELD))),
	)


STOCK_ITEM_FIELD = "new_items_are_stock_items"


def ensure_item_settings():
	"""Store "New Items Are Stock Items" as ticked where it was never stored. Run on install and migrate.

	Its default is ticked, but Frappe gives a Single's Check with no stored value as 0, to the
	form as well: on a site upgraded from before 0.16 a PIM Manager's first save of PIM Settings
	would store it unticked without anyone choosing that. Found by the store app's session on
	18 Nov 2026 and seen on the laptop. A site that unticked it keeps that.
	"""
	if not frappe.db.exists("DocType", "PIM Settings"):
		return
	if not frappe.get_meta("PIM Settings").has_field(STOCK_ITEM_FIELD):
		return
	if _stored(STOCK_ITEM_FIELD) is None:
		frappe.db.set_single_value("PIM Settings", STOCK_ITEM_FIELD, 1)


def _stored(fieldname):
	"""The raw stored value, or None when it was never stored."""
	rows = frappe.db.sql(
		"select `value` from `tabSingles` where `doctype` = %s and `field` = %s",
		("PIM Settings", fieldname),
	)
	return rows[0][0] if rows else None


def may_make_items(user=None):
	"""True when the switch is on and this person may have the PIM make an Item."""
	current = settings()
	if not current.enabled:
		return False
	user = user or frappe.session.user
	if user == "Administrator":
		return True
	roles = ITEM_MAKER_ROLES | {"PIM Editor"} if current.editors else ITEM_MAKER_ROLES
	return bool(roles.intersection(frappe.get_roles(user)))


@frappe.whitelist()
def read_item_making(product_model=None):
	"""What the SKU form needs to say whether the Item box may be left empty, and where the Item goes."""
	if not frappe.has_permission("PIM SKU", "read"):
		frappe.throw(
			_("Your login may not open PIM SKUs. Ask a PIM Manager if it should."), frappe.PermissionError
		)
	current = settings()
	item_group = item_group_for(product_model)
	centre = cost_centre_for(product_model, owner_for(product_model))
	probe = frappe.get_doc({"doctype": "Item", "item_group": item_group})
	_give_defaults(probe, centre)
	return {
		"enabled": current.enabled,
		"may_make": may_make_items(),
		"item_group": item_group,
		"stock_uom": current.stock_uom,
		"cost_centre": centre,
		"cost_centre_missing": bool(product_model) and required() and not shop_cost_centres(probe)[0],
	}


def owner_for(product_model):
	"""The company that owns the product's goods: the product's, else PIM Settings' for new Items."""
	owner = product_model and frappe.db.get_value("PIM Product Model", product_model, "owning_business")
	return owner or settings().owning_business


def _give_defaults(item, centre):
	"""The new Item's defaults: ERPNext's from its item group, then its shop's Selling Cost Center.

	ERPNext copies the item group's defaults only to an Item with no Item Defaults row, so they are
	asked for first; otherwise the row added here would leave the Item without them.
	"""
	item.update_defaults_from_item_group()
	if not centre:
		return
	company = frappe.db.get_value("Cost Center", centre, "company")
	row = next((row for row in item.item_defaults if row.company == company), None)
	if not row:
		row = item.append("item_defaults", {"company": company})
	row.selling_cost_center = centre


def item_group_for(product_model=None, explicit=None):
	"""The ERPNext item group a new Item goes in: the one asked for, else the family's, else PIM Settings'.

	The site's item groups are by kind of product, as the families are, so the family knows where its
	products belong. PIM Settings' group is the fallback for a family that has none.
	"""
	explicit = (explicit or "").strip()
	if explicit:
		return explicit
	if product_model:
		family = frappe.db.get_value("PIM Product Model", product_model, "product_family")
		if family:
			group = frappe.db.get_value("PIM Product Family", family, "erp_item_group")
			if group:
				return group
	return settings().item_group


def validate_leaf_item_group(group, where):
	"""Refuse an item group that does not exist or that has groups under it: ERPNext puts no Item there."""
	if not group:
		return
	row = frappe.db.get_value("Item Group", group, ["name", "is_group"], as_dict=True)
	if not row:
		frappe.throw(
			_("Item group {0} does not exist. Choose one from the list in {1}.").format(group, where),
			frappe.ValidationError,
		)
	if cint(row.is_group):
		frappe.throw(
			_(
				"Item group {0} has groups under it, and ERPNext puts no Item there. Choose one of the groups under it in {1}."
			).format(group, where),
			frappe.ValidationError,
		)


def needs_item(doc):
	"""True for a new SKU saved without an ERPNext Item: the PIM is asked to make one."""
	return doc.is_new() and not (doc.get("erp_item") or "").strip()


def make_item_for_sku(doc):
	"""Make the ERPNext Item for a new SKU that has none, and link it. Called from `validate_sku`.

	Does nothing when the SKU already names an Item, or when the switch is off: the SKU's own
	check then asks for the Item, as before 0.16.
	"""
	if not needs_item(doc):
		return
	current = settings()
	if not current.enabled:
		return
	if not may_make_items():
		frappe.throw(
			_(
				"Only a PIM Manager can have the PIM make the ERPNext Item. Pick an existing ERPNext Item, or ask a PIM Manager to add this item."
			),
			frappe.PermissionError,
		)
	item_group = item_group_for(doc.product_model, doc.flags.get("new_item_group"))
	if not item_group:
		frappe.throw(
			_(
				"No item group is set for this product's family, and none in PIM Settings. A PIM Manager sets ERPNext Item Group on the family, or one for every family in PIM Settings, under ERPNext Items."
			),
			frappe.ValidationError,
		)
	validate_leaf_item_group(item_group, _("the family or PIM Settings"))
	stock_uom = (doc.get("stock_uom") or current.stock_uom or "").strip()
	if not stock_uom or not frappe.db.exists("UOM", stock_uom):
		frappe.throw(
			_(
				"Choose the stock unit for the new ERPNext Item, or ask a PIM Manager to set one in PIM Settings, under ERPNext Items."
			),
			frappe.ValidationError,
		)
	product = frappe.db.get_value(
		"PIM Product Model", doc.product_model, ["product_name", "brand"], as_dict=True
	)

	# The Item code is the item's own PIM code (D21), so the code is given now, before the Item.
	code = _free_code()
	doc.sku_code = code
	doc.flags.sku_code_given = True

	name = _item_name(product.product_name, doc)
	values = {
		"doctype": "Item",
		"item_code": code,
		"item_name": name,
		"description": name,
		"item_group": item_group,
		"stock_uom": stock_uom,
		"is_stock_item": current.is_stock_item,
	}
	if product.brand:
		values["brand"] = product.brand
	owner = owner_for(doc.product_model)
	if owner and frappe.get_meta("Item").has_field(OWNER_FIELD):
		values[OWNER_FIELD] = owner
	if barcode := _new_barcode(doc.flags.get("new_item_barcode")):
		values["barcodes"] = [
			{"barcode": barcode, "barcode_type": BARCODE_TYPES[len(barcode)], "uom": stock_uom}
		]
	# A guard against a later edit here: nothing but the agreed fields reaches the Item.
	if set(values) - {"doctype", *ITEM_FIELDS_WRITTEN}:
		raise AssertionError("services/items.py may only write ITEM_FIELDS_WRITTEN on an Item.")
	item = frappe.get_doc(values)
	_give_defaults(item, cost_centre_for(doc.product_model, owner))
	if required() and not shop_cost_centres(item)[0]:
		frappe.throw(
			_(
				"The PIM cannot make the ERPNext Item yet: every Item needs its shop or business. Choose Shop or Business Cost Centre on the product, or ask a PIM Manager to set it on the product's family."
			),
			frappe.ValidationError,
			title=_("Cost centre needed"),
		)
	# Catalogue roles hold no create right on Item (D8). The PIM makes it on their behalf, and the
	# check above has already decided who may.
	item.flags.ignore_permissions = True
	item.flags.made_by_pim = True
	item.insert(set_name=code)

	doc.erp_item = item.name
	doc.item_made_by_pim = 1


def _new_barcode(code):
	"""The barcode for a new Item, checked, or "" when none was given."""
	from cetech_pim.services.check_in_measures import clean_barcode, ways_to_write

	barcode = clean_barcode(code)
	if not barcode:
		return ""
	if not settings().barcodes:
		frappe.throw(
			_(
				"The PIM does not put barcodes on ERPNext Items on this site. A PIM Manager can switch it on in PIM Settings, under ERPNext Items."
			),
			frappe.ValidationError,
		)
	if other := frappe.db.get_value("Item Barcode", {"barcode": ["in", ways_to_write(barcode)]}, "parent"):
		frappe.throw(
			_(
				"Barcode {0} is already on stock item {1}. Choose that item, or check the barcode on the pack."
			).format(barcode, other),
			frappe.ValidationError,
		)
	return barcode


def _free_code():
	"""The next PIM code that no ERPNext Item is named after yet.

	Someone may have made an Item called PIM-000123 in ERPNext by hand. The PIM never takes over
	an Item it did not make, so that code is stepped over: the counter moves past it and it is
	not given to any SKU. A code stepped over is not reused, as with every PIM code.
	"""
	from cetech_pim.services.sku_codes import allocate_sku_code

	example = bool(frappe.flags.get("pim_example_codes"))
	for _attempt in range(MAX_CODES_STEPPED_OVER):
		code = allocate_sku_code(example=example)
		if not frappe.db.exists("Item", code):
			return code
	frappe.throw(
		_(
			"The next {0} PIM codes are all already used as ERPNext Item codes, so the PIM cannot make the Item. Ask whoever looks after ERPNext Items why Items with PIM codes were made there."
		).format(MAX_CODES_STEPPED_OVER),
		frappe.ValidationError,
	)


def _item_name(product_name, doc):
	# `validate_variant_values` has already written the label from the values.
	label = (doc.get("variant_label") or "").strip()
	name = (product_name or "").strip()
	if label:
		name = f"{name} {label}".strip()
	return (name or doc.product_model)[:ITEM_NAME_LENGTH]


def create_sku_with_item(
	product_model,
	variant_values=None,
	stock_uom=None,
	item_group=None,
	variant_label=None,
	enabled=1,
	barcode=None,
):
	"""Take a product in as new: make one PIM SKU and its ERPNext Item, all or nothing.

	For the store app (`cetech_commerce_bridge`), when a product found in the shop has no item in
	the PIM. The product itself (`PIM Product Model`) must exist first.

	- ``product_model``: the name of the PIM Product Model.
	- ``variant_values``: ``{attribute: value}`` for the family's variant dimensions, as in
	  `services.bulk_items.create_items`: the option's name for a Select, ``{"value": number,
	  "uom": unit}`` for a Measurement, the plain value otherwise. Empty for a product with one item.
	- ``stock_uom``: the new Item's stock unit; PIM Settings' unit when left out, else ERPNext's default.
	- ``item_group``: the new Item's item group; the family's group when left out, else PIM Settings'.
	- ``variant_label``: only for a family with no variant dimensions; otherwise written from the values.
	- ``enabled``: 1 by default.
	- ``barcode``: the barcode on the pack of one stock unit, where PIM Settings has Barcode on New
	  Items ticked; refused where it is not.

	Runs under the signed-in person's own permissions: they need create on PIM SKU and must be
	allowed to have the PIM make Items (`may_make_items`). Returns
	``{"sku": name, "sku_code": "PIM-000123", "erp_item": "PIM-000123"}``. On any refusal nothing
	is left behind, neither the SKU nor the Item nor the code, and the error is raised.
	"""
	if not settings().enabled:
		frappe.throw(
			_(
				"The PIM does not make ERPNext Items on this site. A PIM Manager can switch it on in PIM Settings, under ERPNext Items."
			),
			frappe.ValidationError,
		)
	if not product_model or not frappe.db.exists("PIM Product Model", product_model):
		frappe.throw(
			_("Product {0} does not exist. Save the product first, then add its item.").format(product_model),
			frappe.ValidationError,
		)
	if not frappe.has_permission("PIM SKU", "create"):
		frappe.throw(
			_("Your login may not add items to a product. Ask a PIM Manager if it should."),
			frappe.PermissionError,
		)
	from cetech_pim.services.bulk_items import _value_rows
	from cetech_pim.services.variants import product_variant_dimensions

	dimensions = {d.attribute: d for d in product_variant_dimensions(product_model)}
	sku = frappe.get_doc(
		{
			"doctype": "PIM SKU",
			"product_model": product_model,
			"erp_item": None,
			"stock_uom": unit_for_new_item(stock_uom),
			"variant_label": variant_label or None,
			"enabled": cint(enabled),
			"variant_values": _value_rows(dict(variant_values or {}), dimensions),
		}
	)
	if item_group:
		sku.flags.new_item_group = item_group
	sku.flags.new_item_barcode = barcode
	sku.insert()
	return {"sku": sku.name, "sku_code": sku.sku_code, "erp_item": sku.erp_item}


# What ERPNext removes with an Item, without asking (`Item.on_trash`): its Bins and its Item
# Prices. An Item that has any of these, or variants, is never removed here.
REMOVAL_STOPS = ("Item Price", "Bin")


def remove_item_made_by_pim(item_code):
	"""Remove an ERPNext Item the PIM made, for an undo of what made it. Returns its code.

	Only an Item marked as made by the PIM on a SKU that no longer exists, so an Item someone made
	in ERPNext is never removed. Refused, with nothing removed, while a PIM SKU still links it,
	while it has an Item Price, a Bin or a variant (ERPNext would delete the price and the Bin
	with it), or while anything else in ERPNext links to it (ERPNext's own check).
	"""
	if not item_code or not frappe.db.exists("Item", item_code):
		return None
	check_item_can_go(item_code)
	if frappe.db.exists("PIM SKU", {"erp_item": item_code}):
		frappe.throw(
			_(
				"ERPNext Item {0} is still the item of a product in the PIM, so it was not removed. Take it off that product first."
			).format(item_code),
			frappe.ValidationError,
		)
	frappe.delete_doc("Item", item_code, ignore_permissions=True)
	return item_code


def check_item_can_go(item_code):
	"""Raise, saying why, when `remove_item_made_by_pim` would refuse this Item. Reads only."""
	user = frappe.session.user
	if user != "Administrator" and not ITEM_MAKER_ROLES.intersection(frappe.get_roles(user)):
		frappe.throw(
			_("Only a PIM Manager can have the PIM remove an ERPNext Item it made. Ask a PIM Manager."),
			frappe.PermissionError,
		)
	# The PIM made it only if its code is a PIM code: a code an ERPNext user chose is never one.
	from cetech_pim.services.sku_codes import is_plain_code

	if not is_plain_code(item_code):
		frappe.throw(
			_(
				"ERPNext Item {0} was not made by the PIM, so the PIM does not remove it; it stays in ERPNext."
			).format(item_code),
			frappe.ValidationError,
		)
	words = {"Item Price": _("a price"), "Bin": _("a stock record")}
	in_use = [
		words[doctype] for doctype in REMOVAL_STOPS if frappe.db.exists(doctype, {"item_code": item_code})
	]
	if frappe.db.exists("Item", {"variant_of": item_code}):
		in_use.append(_("variants"))
	if in_use:
		frappe.throw(
			_(
				"ERPNext Item {0} is in use in ERPNext (it has {1}), so it was not removed. Whoever looks after ERPNext Items decides what happens to it."
			).format(item_code, _(" and ").join(in_use)),
			frappe.LinkExistsError,
		)


def refuse_rename_of_linked_item(doc, method=None, old=None, new=None, merge=False):
	"""Keep the Item code of an Item a PIM SKU holds (audit item E10, "the PIM wins").

	An ERPNext Item's code is the CETECH identity of a PIM SKU: the PIM code (``PIM-000123``) for
	an Item the PIM made (D21), or the code a PIM Editor picked. ERPNext lets a System Manager
	rename an Item, or merge it into another, and the PIM SKU would follow without a word, so the
	store's ids, the catalogue snapshot and the shop's SKU would no longer agree. Hooked to the
	Item's ``before_rename``. An Item no PIM SKU holds is renamed as ERPNext allows.
	"""
	old = old or doc.name
	if not old or frappe.flags.get("pim_may_rename_item"):
		return
	skus = frappe.get_all("PIM SKU", filters={"erp_item": old}, pluck="name", limit=3)
	if not skus:
		return
	frappe.throw(
		_(
			"Item {0} is the item of the PIM's {1}, so its code cannot be changed or merged in ERPNext. The PIM keeps the code: the store and the catalogue know the item by it. Ask a PIM Manager first."
		).format(old, ", ".join(skus)),
		frappe.ValidationError,
	)
