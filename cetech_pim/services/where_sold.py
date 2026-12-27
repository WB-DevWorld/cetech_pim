# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Where a product may not be sold (D33).

Frank, 21 Dec 2026, with the Matlao team: only the PIM, the store app and the store can make a
product sellable; the PIM, and a storefront's own staff, can each stop one. "Upstream can say no,
the storefront can say no, and only upstream can say yes." The PIM's no is kept here, in three
places, and says nothing about any store:

- **Not Sold Online** on the product: kept off every sales surface except the shop till (POS) and
  the internal catalogue. **Stop selling this** on the product's page sets it (D64).
- **Not Sold On** on the product: sales surfaces it may not be sold on, each with a reason.
- **Businesses Whose Goods Are Not Sold Here** on a sales surface: owning businesses (D31) whose
  goods are kept off it, each with a reason.

A product whose Lifecycle Status is **Discontinued** or **Archived** is kept off the same surfaces as one
Not Sold Online (D64). The till sells from ERPNext, so what is left in the shop can still be sold there.

Goods that are not new, and goods with a lowest age to buy, are kept off every surface that has not
said it can show them (D82): **Shows Goods That Are Not New** and **Shows Goods With a Lowest Age** on
the sales surface, both unticked to start with. What the product is comes from its own details, or
those of one of its versions.

A listing on a sales surface its product is kept off is Not Ready (``services/listings.py``), so it
cannot be prepared and its sealed copy is out of date: no store app sends it. A store app that
publishes by some other path asks ``sale_bar`` itself (``cetech_pim.api``). None of this changes an
approval: taking a bar away makes the listing Ready again with the approval it had.
"""

import frappe
from frappe import _

# Sales surface kinds where goods are sold in person, or not sold at all.
IN_PERSON_KINDS = ("POS", "Internal Catalogue")
PRODUCT = "PIM Product Model"
SURFACE = "PIM Sales Surface"
NOT_SOLD_ON = "PIM Product Not Sold On"
BUSINESS_NOT_SOLD = "PIM Surface Business Not Sold"
ITEM_OWNER_FIELD = "owning_company"
# Lifecycle Status of a product CETECH no longer sells.
RETIRED = ("Discontinued", "Archived")
SKU = "PIM SKU"
DETAIL_VALUE = "PIM Product Attribute Value"
# The two details of the ready-made kinds (``data/product_kinds/details.json``) that a shop has to be
# able to show before it may sell the goods, by code.
CONDITION = "condition"
LOWEST_AGE = "age_limit"
NEW = "new"
# A lowest age that is none, however a site wrote it.
NO_AGE = ("", "0", "no", "none")


def sale_bar(product_model, sales_surface, owners=()):
	"""Why this product may not be sold on this sales surface, in words for staff; None when it may.

	``owners`` are more owning businesses to check against the surface's list, beside the
	product's own Owning Business: a store app passes the owners of the ERPNext Items it sends,
	since an Item made before D31 keeps the owner ERPNext gives it. Whether the surface is switched
	on is not asked here: a listing says that itself, and so does a store app.
	"""
	if not product_model or not sales_surface:
		return _("A product and a sales surface are both needed.")
	product = frappe.db.get_value(
		PRODUCT,
		product_model,
		["name", "not_sold_online", "not_sold_online_reason", "lifecycle_status", "owning_business"],
		as_dict=True,
	)
	surface = frappe.db.get_value(
		SURFACE,
		sales_surface,
		["name", "surface_name", "surface_kind", "shows_goods_not_new", "shows_goods_with_lowest_age"],
		as_dict=True,
	)
	if not product or not surface:
		return _("The product or the sales surface no longer exists.")
	place = surface.surface_name or surface.name
	if surface.surface_kind not in IN_PERSON_KINDS:
		if int(product.not_sold_online or 0):
			mark = _("Not Sold Online")
			if product.not_sold_online_reason:
				mark = f"{mark} ({product.not_sold_online_reason})"
			return _(
				"This product is marked {0}, so it is not sold on {1}. Untick Not Sold Online on the product to sell it there."
			).format(mark, place)
		if product.lifecycle_status in RETIRED:
			return _(
				"This product is marked {0}, so it is not sold on {1}. To sell it there, a PIM Manager reopens it and sets Lifecycle Status to Active."
			).format(_(product.lifecycle_status), place)
		if bar := _cannot_show(product.name, surface, place):
			return bar
	reason = frappe.db.get_value(
		NOT_SOLD_ON,
		{"parent": product.name, "parenttype": PRODUCT, "sales_surface": surface.name},
		"reason",
	)
	if reason is not None:
		return _(
			"This product is not sold on {0} ({1}). Take {0} off the product's Not Sold On list to sell it there."
		).format(place, reason or _("no reason given"))
	businesses = {business for business in (product.owning_business, *owners) if business}
	if businesses:
		for row in frappe.get_all(
			BUSINESS_NOT_SOLD,
			filters={
				"parent": surface.name,
				"parenttype": SURFACE,
				"owning_business": ("in", sorted(businesses)),
			},
			fields=["owning_business", "reason"],
			order_by="idx asc",
			limit=1,
		):
			return _(
				"Goods of {0} are not sold on {1} ({2}). A PIM Manager takes {0} off the sales surface's list of businesses to sell them there."
			).format(row.owning_business, place, row.reason or _("no reason given"))
	return None


def _cannot_show(product_model, surface, place):
	"""Why this surface cannot show these goods: not new, or with a lowest age (D82). None when it can."""
	asked = [
		code
		for code, shown in (
			(CONDITION, surface.shows_goods_not_new),
			(LOWEST_AGE, surface.shows_goods_with_lowest_age),
		)
		if not int(shown or 0)
	]
	for row in _details(product_model, asked):
		if row.attribute == CONDITION and _said(row) not in ("", NEW):
			return _(
				"This product is not new ({0}), and {1} is not set up to show that, so it is not sold there. A PIM Manager ticks Shows Goods That Are Not New on the sales surface once the shop can."
			).format(row.display_value, place)
		if row.attribute == LOWEST_AGE and _said(row) not in NO_AGE:
			return _(
				"This product has a lowest age to buy ({0}), and {1} is not set up to check that, so it is not sold there. A PIM Manager ticks Shows Goods With a Lowest Age on the sales surface once the shop can."
			).format(row.display_value, place)
	return None


def _details(product_model, codes):
	"""These details of the product and of its versions in use, the product's own first."""
	if not codes:
		return []
	fields = ["attribute", "value_option", "display_value"]
	own = {"parent": product_model, "parenttype": PRODUCT, "attribute": ("in", codes)}
	rows = frappe.get_all(DETAIL_VALUE, filters=own, fields=fields, order_by="idx asc")
	versions = frappe.get_all(SKU, filters={"product_model": product_model, "enabled": 1}, pluck="name")
	if versions:
		theirs = {"parent": ("in", versions), "parenttype": SKU, "attribute": ("in", codes)}
		rows += frappe.get_all(DETAIL_VALUE, filters=theirs, fields=fields, order_by="parent asc, idx asc")
	return rows


def _said(row):
	"""What a detail says, in small letters: the choice's code, or the words where the site has it as text."""
	code = (
		frappe.db.get_value("PIM Attribute Option", row.value_option, "option_code")
		if row.value_option
		else ""
	)
	return (code or row.display_value or "").strip().lower()


def may_be_sold_on(product_model, sales_surface, owners=()):
	"""True when the PIM has no bar on this product for this sales surface."""
	return sale_bar(product_model, sales_surface, owners) is None


def item_owner(item_code):
	"""The Owning business of an ERPNext Item, where the site's set-up made that field; else None."""
	if not item_code or not frappe.db.has_column("Item", ITEM_OWNER_FIELD):
		return None
	return frappe.db.get_value("Item", item_code, ITEM_OWNER_FIELD) or None


def mark_not_sold_online(doc):
	"""PIM Product Model: who marked it Not Sold Online, and when. Nobody types these."""
	before = doc.get_doc_before_save() or (None if doc.is_new() else frappe.get_doc(PRODUCT, doc.name))
	was = int(before.get("not_sold_online") or 0) if before else 0
	now = int(doc.get("not_sold_online") or 0)
	if now and not was:
		doc.not_sold_online_by = frappe.session.user
		doc.not_sold_online_on = frappe.utils.now()
		return
	doc.not_sold_online_by = before.get("not_sold_online_by") if now else None
	doc.not_sold_online_on = before.get("not_sold_online_on") if now else None
	if not now:
		doc.not_sold_online_reason = None


def validate_not_sold_on(doc):
	"""PIM Product Model: one row for each sales surface, each with a reason."""
	seen = set()
	for row in doc.get("not_sold_on") or []:
		row.reason = (row.reason or "").strip()
		if not row.reason:
			frappe.throw(
				_("Row {0} of Not Sold On needs a reason, so the next person knows why.").format(row.idx),
				frappe.ValidationError,
			)
		if row.sales_surface in seen:
			frappe.throw(
				_("{0} is twice on Not Sold On. Remove one of the rows.").format(row.sales_surface),
				frappe.ValidationError,
			)
		seen.add(row.sales_surface)


def validate_businesses_not_sold(doc):
	"""PIM Sales Surface: one row for each business, each with a reason."""
	seen = set()
	for row in doc.get("businesses_not_sold_here") or []:
		row.reason = (row.reason or "").strip()
		if not row.reason:
			frappe.throw(
				_(
					"Row {0} of Businesses Whose Goods Are Not Sold Here needs a reason, so the next person knows why."
				).format(row.idx),
				frappe.ValidationError,
			)
		if row.owning_business in seen:
			frappe.throw(
				_("{0} is twice on Businesses Whose Goods Are Not Sold Here. Remove one of the rows.").format(
					row.owning_business
				),
				frappe.ValidationError,
			)
		seen.add(row.owning_business)
