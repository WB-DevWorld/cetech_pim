# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Products from the stock items ERPNext already has (page ``pim-home/items``).

ERPNext holds thousands of Items the PIM knows nothing about, and until now each had to be typed
again as a product, or put in a sheet. Here a person chooses Items, says what kind of product they
are, and the PIM starts one draft product for each: its name, brand and owning business, its picture
where the Item shows one, the Item's text as evidence, the Item itself as the product's item, and an
offer of one unit. An ERPNext template becomes one product with an item for each of its variants.

A draft is all it makes. Nothing is sent, approved or listed, and everything a person must still
fill in shows as missing on the product's page. Nothing is written to an Item (rule 1): it is only
read, by its code, name, group, brand, picture, text and variant values, never its cost or price.

An Item that is disabled, or is already the item of a product, is not offered. Nor is one that belongs
to a company outside the limit of this login (ERPNext's User Permission on Company): the product takes
its owner from the Item, and ERPNext would refuse it at the last press. The page says how many those are.
"""

import re

import frappe
from frappe import _
from frappe.utils import cint, cstr

from cetech_pim.services import company_skus, evidence, kind_setup, media, simple
from cetech_pim.services.attributes import allowed_units, format_number
from cetech_pim.services.bulk_items import create_items, offer_name
from cetech_pim.services.content import plain_text
from cetech_pim.services.items import OWNER_FIELD
from cetech_pim.services.number_reader import read_number
from cetech_pim.services.value_source import ERP_ITEM, said_by
from cetech_pim.services.variants import family_variant_dimensions

PRODUCT = "PIM Product Model"
ROWS = 30
# One press may start this many products, with this many items between them, so that it ends well
# within the time one web request has.
MOST_PRODUCTS = 30
MOST_ITEMS = 60
SPELLINGS = {"color": "colour", "colors": "colour", "colours": "colour", "sizes": "size"}

# One row for each plain Item, and one for each template, with the variants not in the PIM yet.
WAITING = """
	from `tabItem` item
	left join `tabPIM SKU` sku on sku.erp_item = item.name and sku.enabled = 1
	left join `tabItem` template on template.name = item.variant_of
	where item.disabled = 0 and item.has_variants = 0 and sku.name is null
"""


def _own():
	"""The condition for Items whose owner this login may name, its opposite, and the companies.

	Empty where the login has no limit, or the site no owner on its Items. An Item without an owner is
	offered to everybody, as the product made from it is shown to everybody.
	"""
	if not company_skus.are_limited() or not frappe.get_meta("Item").has_field(OWNER_FIELD):
		return "", "", {}
	owner = f"coalesce(item.`{OWNER_FIELD}`, '')"
	return (
		f" and {owner} in %(own)s",
		f" and {owner} not in %(own)s",
		{"own": ["", *company_skus.companies()]},
	)


@frappe.whitelist()
def waiting(search=None, item_group=None, start=0):
	"""ERPNext Items that no product has yet, found by code or name, in one item group or in all."""
	_require_may_add()
	text = cstr(search).strip()[:140]
	own, not_own, companies = _own()
	values = {
		"like": f"%{text}%",
		"group": cstr(item_group),
		"start": max(cint(start), 0),
		"rows": ROWS + 1,
		**companies,
	}
	where = ""
	if text:
		where += """ and (item.name like %(like)s or item.item_name like %(like)s
			or template.name like %(like)s or template.item_name like %(like)s)"""
	if item_group:
		where += " and item.item_group = %(group)s"
	rows = frappe.db.sql(
		f"""
		select coalesce(template.name, item.name) as code,
			max(coalesce(template.item_name, item.item_name)) as item_name,
			max(coalesce(nullif(template.image, ''), item.image)) as picture,
			max(coalesce(template.brand, item.brand)) as brand,
			max(item.item_group) as item_group,
			max(item.variant_of is not null and item.variant_of != '') as has_variants,
			count(*) as items
		{WAITING} {where} {own}
		group by coalesce(template.name, item.name)
		order by item_name asc, code asc
		limit %(start)s, %(rows)s
		""",
		values,
		as_dict=True,
	)
	versions = _versions_waiting([row.code for row in rows[:ROWS] if cint(row.has_variants)])
	kinds = kind_setup.kinds_for_groups([row.item_group for row in rows[:ROWS]])
	return {
		"rows": [
			{
				"code": row.code,
				"name": row.item_name or row.code,
				# A private file of the Item would not open for catalogue staff.
				"picture": "" if cstr(row.picture).startswith("/private/") else cstr(row.picture),
				"brand": row.brand or "",
				"item_group": row.item_group or "",
				# All that would come in with it, also where the search met only one of them.
				"versions": versions.get(row.code, 0),
				"kind": kinds.get(row.item_group),
			}
			for row in rows[:ROWS]
		],
		"more": len(rows) > ROWS,
		"most": MOST_PRODUCTS,
		"others": _how_many(f"{where} {not_own}", values) if not_own else 0,
	}


def _how_many(where, values):
	return frappe.db.sql(
		f"select count(distinct coalesce(template.name, item.name)) {WAITING} {where}", values
	)[0][0]


def _versions_waiting(templates):
	if not templates:
		return {}
	return dict(
		frappe.db.sql(
			f"select item.variant_of, count(*) {WAITING} and item.variant_of in %(templates)s group by item.variant_of",
			{"templates": templates},
		)
	)


@frappe.whitelist()
def groups():
	"""The item groups that still have such Items, with how many, and the kind of product each suggests."""
	_require_may_add()
	own, _not_own, companies = _own()
	rows = frappe.db.sql(
		f"select item.item_group as name, count(*) as items {WAITING} {own} group by item.item_group order by name",
		companies,
		as_dict=True,
	)
	kinds = kind_setup.kinds_for_groups([row.name for row in rows])
	result = []
	for row in rows:
		family = kinds.get(row.name)
		result.append(
			{
				"name": row.name,
				"items": cint(row["items"]),
				"family": family["value"] if family else "",
				"family_name": family["label"] if family else "",
			}
		)
	return result


@frappe.whitelist(methods=["POST"])
def make(codes, product_family):
	"""Start a draft product for each chosen Item or template. Each is whole or not there at all.

	Returns ``{"made": [{"name", "product_name", "items", "picture"}], "failed": [{"label",
	"message", "code", "set_up"}]}``. ``set_up`` is true where a PIM Manager may let the kind come in
	these versions (`kind_setup.plan_versions`).
	"""
	_require_may_add()
	for doctype in ("PIM SKU", "PIM Sellable Offer"):
		if not frappe.has_permission(doctype, "create"):
			frappe.throw(
				_("Your login may not add items to a product. Ask a PIM Manager if it should."),
				frappe.PermissionError,
			)
	codes = list(dict.fromkeys(cstr(code).strip() for code in frappe.parse_json(codes) or [] if code))
	if not codes:
		frappe.throw(_("Choose at least one stock item."), frappe.ValidationError)
	if len(codes) > MOST_PRODUCTS:
		frappe.throw(
			_("That is {0} products. Start at most {1} at a time.").format(len(codes), MOST_PRODUCTS),
			frappe.ValidationError,
		)
	if not cint(frappe.db.get_value("PIM Product Family", cstr(product_family) or None, "enabled")):
		frappe.throw(_("Choose what kind of product it is."), frappe.ValidationError)
	dimensions = family_variant_dimensions(product_family)
	made, failed, items = [], [], 0
	for index, code in enumerate(codes, start=1):
		point = f"pim_from_item_{index}"
		frappe.db.savepoint(point)
		label = code
		try:
			goods = _goods(code)
			label = goods.name
			items += len(goods.rows)
			if items > MOST_ITEMS and made:
				frappe.throw(
					_("Not started this time, so that the page does not wait too long. Choose it again."),
					frappe.ValidationError,
				)
			with said_by(ERP_ITEM):
				made.append(_product(goods, product_family, dimensions))
		except simple.ROW_ERRORS as exc:
			frappe.db.rollback(save_point=point)
			frappe.clear_messages()
			failed.append(
				{
					"label": label,
					"message": simple._plain(exc),
					"code": code,
					"set_up": _may_be_set_up(code, product_family),
				}
			)
	return {"made": made, "failed": failed}


def _may_be_set_up(code, product_family):
	if not kind_setup.may_set_up() or not cint(frappe.db.get_value("Item", code, "has_variants")):
		return False
	return bool(kind_setup.lacking(code, product_family))


def _goods(code):
	"""What one chosen row stands for: a plain Item, or a template with the variants not in the PIM yet."""
	fields = ["name", "item_name", "brand", "image", "description", "has_variants", "disabled", "stock_uom"]
	if frappe.get_meta("Item").has_field(OWNER_FIELD):
		fields.append(OWNER_FIELD)
	head = frappe.db.get_value("Item", code, fields, as_dict=True)
	if not head:
		frappe.throw(_("ERPNext Item {0} does not exist.").format(code), frappe.ValidationError)
	rows = (
		frappe.get_all(
			"Item", filters={"variant_of": head.name, "disabled": 0}, fields=fields, order_by="name asc"
		)
		if cint(head.has_variants)
		else [head]
		if not cint(head.disabled)
		else []
	)
	taken = {
		row.erp_item: row.product_model
		for row in frappe.get_all(
			"PIM SKU",
			filters={"erp_item": ["in", [row.name for row in rows] or [""]], "enabled": 1},
			fields=["erp_item", "product_model"],
		)
	}
	left = [row for row in rows if row.name not in taken]
	if not left:
		frappe.throw(
			_("It is already in the PIM, or it was switched off in ERPNext. Load the list again."),
			frappe.ValidationError,
		)
	return frappe._dict(
		head=head,
		rows=left,
		name=" ".join(cstr(head.item_name or head.name).split())[:140],
		# Variants of one template belong on one product, so the rest join those already there.
		products=sorted(set(taken.values())),
	)


def _product(goods, product_family, dimensions):
	head = goods.head
	is_template = bool(cint(head.has_variants))
	if is_template and not dimensions:
		kind = frappe.db.get_value("PIM Product Family", product_family, "family_name")
		differs = " and ".join(kind_setup.template_values(head.name)) or _("nothing ERPNext names")
		frappe.throw(
			_(
				"It has {0} versions in ERPNext, which differ by {1}. Products of the kind {2} have no versions yet. Choose a kind that has, or ask a PIM Manager to open the kind {2}, add {1} there and tick Variant Dimension beside it."
			).format(len(goods.rows), differs, kind),
			frappe.ValidationError,
		)
	if goods.products:
		name = _joined(goods, product_family)
	else:
		name = _started(goods, product_family)
	values = _variant_values([row.name for row in goods.rows]) if is_template else {}
	lines = [
		{
			"erp_item": row.name,
			"values": _as_pim_values(row.name, values.get(row.name) or {}, dimensions) if is_template else {},
		}
		for row in goods.rows
	]
	added = create_items(name, lines, offer_name([row.stock_uom for row in goods.rows]))
	refused = [row for row in added["rows"] if not row["ok"]]
	if refused:
		# A product with half its versions would look finished. The whole of it goes back.
		frappe.throw(f"{refused[0]['label']}: {refused[0]['message']}", frappe.ValidationError)
	picture = next((row.image for row in [head, *goods.rows] if cstr(row.image).strip()), None)
	return {
		"name": name,
		"product_name": frappe.db.get_value(PRODUCT, name, "product_name"),
		"items": len(goods.rows),
		"picture": bool(picture) and _with_picture(name, picture),
	}


def _started(goods, product_family):
	head = goods.head
	boxes = {}
	if head.brand and frappe.db.exists("Brand", head.brand):
		boxes["brand"] = head.brand
	owners = {row.get(OWNER_FIELD) for row in goods.rows}
	if len(owners) == 1 and None not in owners and "" not in owners:
		owner = boxes["owning_business"] = owners.pop()
		if company_skus.are_limited() and owner not in company_skus.companies():
			frappe.throw(
				_(
					"It belongs to {0}, and your login does not cover that company. Ask somebody whose login does to bring it in."
				).format(owner),
				frappe.PermissionError,
			)
	name = simple.start_product(goods.name, product_family, **boxes)
	text = plain_text(head.description)
	if text and text.casefold() != goods.name.casefold() and text.casefold() != cstr(head.name).casefold():
		evidence.add_evidence(
			name,
			evidence.NOTE,
			text=text[: evidence.LONGEST_TEXT],
			source=_("Text of ERPNext Item {0}").format(head.name),
		)
	return name


def _joined(goods, product_family):
	"""The product the template's other variants are on already, when the rest can be added to it."""
	if len(goods.products) > 1:
		frappe.throw(
			_(
				"Its versions are already on more than one product. Add the rest on the product they belong to."
			),
			frappe.ValidationError,
		)
	doc = frappe.get_doc(PRODUCT, goods.products[0])
	doc.check_permission("write")
	if doc.product_family != product_family:
		frappe.throw(
			_("Some of its versions are on the product {0}, which is another kind of product.").format(
				doc.product_name
			),
			frappe.ValidationError,
		)
	if not simple._is_open(doc.editorial_state):
		frappe.throw(
			_("Some of its versions are on the product {0}, which is being checked or is approved.").format(
				doc.product_name
			),
			frappe.ValidationError,
		)
	return doc.name


def _with_picture(name, address):
	"""A picture that cannot be used does not stop the product: its page then asks for one."""
	frappe.db.savepoint("pim_from_item_picture")
	try:
		return media.add_item_picture(name, address)
	except (*simple.ROW_ERRORS, OSError):
		frappe.db.rollback(save_point="pim_from_item_picture")
		frappe.clear_messages()
		return False


# ---------------------------------------------------------------- ERPNext's variant values, as the PIM's


def _variant_values(codes):
	"""``{item: {ERPNext attribute: value}}`` for these variants."""
	values = {}
	for row in frappe.get_all(
		"Item Variant Attribute",
		filters={"parent": ["in", codes], "parenttype": "Item"},
		fields=["parent", "attribute", "attribute_value"],
		order_by="idx asc",
	):
		if cstr(row.attribute_value).strip():
			values.setdefault(row.parent, {})[row.attribute] = cstr(row.attribute_value).strip()
	return values


def _key(text):
	text = " ".join(cstr(text).split()).casefold()
	return SPELLINGS.get(text, text)


def _as_pim_values(code, values, dimensions):
	"""The variant's values for the attributes this kind of product differs by, matched by name.

	Every value must find its place. One left out silently would make two versions look the same.
	"""
	if not values:
		frappe.throw(
			_("ERPNext does not say what version {0} is.").format(code),
			frappe.ValidationError,
		)
	by_name = {}
	for dimension in dimensions:
		by_name.setdefault(_key(dimension.attribute_name), dimension)
		by_name.setdefault(_key(dimension.attribute), dimension)
	found = {}
	for attribute, value in values.items():
		dimension = by_name.get(_key(attribute))
		if not dimension:
			frappe.throw(
				_(
					"In ERPNext its versions differ by {0}, and this kind of product does not. Choose another kind of product, or ask a PIM Manager to open this kind, add {0} there and tick Variant Dimension beside it."
				).format(attribute),
				frappe.ValidationError,
			)
		found[dimension.attribute] = _as_pim_value(dimension, attribute, value)
	return found


def _as_pim_value(dimension, attribute, value):
	kind = dimension.data_type
	if kind == "Select":
		for option in frappe.get_all(
			"PIM Attribute Option",
			filters={"attribute": dimension.attribute, "enabled": 1},
			fields=["name", "option_label", "option_code"],
		):
			if _key(value) in (_key(option.option_label), _key(option.option_code)):
				return option.name
		frappe.throw(
			_("{0} has no choice called {1} in the PIM. Ask a PIM Manager to add it.").format(
				dimension.attribute_name, value
			),
			frappe.ValidationError,
		)
	if kind == "Text":
		return value
	number = re.fullmatch(r"(\d[\d.,\s]*)(.*)", value.strip())
	if number and kind in ("Integer", "Decimal", "Measurement"):
		figure = format_number(read_number(number.group(1), attribute))
		if kind == "Measurement":
			unit = number.group(2) and _unit(dimension.attribute, number.group(2))
			if unit:
				return {"value": figure, "uom": unit}
		elif not number.group(2) and (kind == "Decimal" or "." not in figure):
			return figure
	frappe.throw(
		_("The PIM cannot read the {0} {1} of this version. Add this product by hand.").format(
			attribute, value
		),
		frappe.ValidationError,
	)


def _unit(attribute, text):
	"""The unit a value such as 4 Litre or 4L is in, among those the attribute allows; else None."""
	wanted = text.strip().rstrip(".").casefold()
	fields = ["name", "symbol"] if frappe.get_meta("UOM").has_field("symbol") else ["name"]
	allowed = allowed_units(attribute)
	filters = {"enabled": 1, **({"name": ["in", allowed]} if allowed else {})}
	matches = [
		row.name
		for row in frappe.get_all("UOM", filters=filters, fields=fields, limit=0)
		if wanted in (row.name.casefold(), row.name.casefold() + "s", cstr(row.get("symbol")).casefold())
	]
	return matches[0] if len(matches) == 1 else None


def _require_may_add():
	if not simple._can_add():
		frappe.throw(
			_("Your login may not add products. Ask a PIM Manager if it should."), frappe.PermissionError
		)
