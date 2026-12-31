# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""A SKU of its own for each pack that a company sells (D73, completed on 31 December 2026).

The owner: "the pim sku is use to differentiate the some items sold by different companies on the same
or different storefronts". A company had a code of its own for one unit of an item; a box of 50 of the
same item carried the same pack code whoever sold it. Now each pack (a PIM Sellable Offer of several
units) has a second code too, one for each company that sells the item, kept as a PIM Company Pack SKU.

It follows the item: a company sells the packs of what it sells. So nobody asks for these codes.
They are given when the company gets its code for the item, when a pack is added to an item that
companies sell, and by ``company_skus.company_sku(..., make=True)`` for what was there before. A company
that stops selling the item sells no pack of it either: its pack codes are then not answered, and are
there again when it sells the item again. The code is one of the counter's, says nothing, never changes
and is never given to anything else, as every code of the PIM (D21, D32).

It is a record of its own and not a box on the PIM Company SKU, so that whoever reads those records
goes on reading one code for one company and one item. ``cetech_pim.api.company_sku_owner`` answers a
pack's code only when it is asked for packs: a store app that does not know them would book a box of 50
as one piece.
"""

import frappe
from frappe import _
from frappe.utils import cint, flt

from cetech_pim.services.sku_codes import allocate_company_code, is_single_unit

DOCTYPE = "PIM Company Pack SKU"
OF_THE_ITEM = "PIM Company SKU"
OFFER = "PIM Sellable Offer"


# ---------------------------------------------------------------- the record


def validate_company_pack_sku(doc):
	"""From validate: the pack and the company stay, the pair is there once, and the code is given."""
	if not doc.is_new():
		stored = frappe.db.get_value(DOCTYPE, doc.name, ["code", "sellable_offer", "company"], as_dict=True)
		if doc.sellable_offer != stored.sellable_offer or doc.company != stored.company:
			frappe.throw(_("A company SKU stays with its pack and its company."), frappe.ValidationError)
		doc.code = stored.code
		return
	pack = frappe.db.get_value(OFFER, doc.sellable_offer, ["sku", "quantity", "store_sku"], as_dict=True)
	if not pack or is_single_unit(pack):
		frappe.throw(_("Choose a pack of several units."), frappe.ValidationError)
	doc.sku = pack.sku
	if not frappe.db.exists(OF_THE_ITEM, {"sku": pack.sku, "company": doc.company}):
		frappe.throw(
			_(
				"{0} has no company SKU for the item in this pack yet. It gets one for the item first, on the product's page."
			).format(doc.company),
			frappe.ValidationError,
		)
	doc.enabled = 1
	doc.code = allocate_company_code(pack.store_sku)


def refuse_deleting(doc):
	"""From on_trash. As a company's code for the item: kept, and switched off instead."""
	from cetech_pim.services import company_skus

	if not doc.flags.with_its_pack:
		company_skus.refuse_deleting(doc)


# ---------------------------------------------------------------- giving


def of_a_company(sku, company):
	"""The company ``company`` sells the item ``sku``: each of its packs gets a code for it, where it has
	none. Returns the codes given now."""
	packs = frappe.get_all(
		OFFER, filters={"sku": sku, "enabled": 1}, fields=["name", "quantity"], order_by="creation asc"
	)
	return [code for pack in packs if not is_single_unit(pack) for code in _give(pack.name, [company])]


def of_a_pack(offer):
	"""PIM Sellable Offer ``on_update``: a pack of an item that companies sell gets a code for each of them."""
	if not cint(offer.enabled) or is_single_unit(offer):
		return []
	companies = frappe.get_all(
		OF_THE_ITEM, filters={"sku": offer.sku, "enabled": 1}, pluck="company", order_by="creation asc"
	)
	return _give(offer.name, companies)


def _give(offer, companies):
	have = set(frappe.get_all(DOCTYPE, filters={"sellable_offer": offer}, pluck="company"))
	return [
		# Whoever may add the pack, or the company, has done what needs a right. The code follows from it.
		frappe.get_doc({"doctype": DOCTYPE, "sellable_offer": offer, "company": company})
		.insert(ignore_permissions=True)
		.code
		for company in companies
		if company not in have
	]


def gone_with(offer):
	"""PIM Sellable Offer ``on_trash``: a pack that may be deleted takes its codes with it."""
	for name in frappe.get_all(DOCTYPE, filters={"sellable_offer": offer}, pluck="name"):
		frappe.delete_doc(DOCTYPE, name, ignore_permissions=True, flags={"with_its_pack": True})


# ---------------------------------------------------------------- reading


def codes_of(pack):
	"""``{company: code}`` for one pack, for the companies that sell its item now. ``pack``: the name of
	the PIM Sellable Offer or its code."""
	found = frappe.db.sql(
		f"""select packed.company, packed.code from `tab{DOCTYPE}` packed
		join `tab{OFFER}` offer on offer.name = packed.sellable_offer
		join `tab{OF_THE_ITEM}` one on one.sku = offer.sku and one.company = packed.company
		where (offer.name = %(pack)s or offer.store_sku = %(pack)s) and packed.enabled = 1 and one.enabled = 1
		order by packed.creation asc, packed.name asc""",
		{"pack": pack},
	)
	return dict(found)


def owner_of(code):
	"""Whose a pack's company SKU is, or None: as ``company_skus.company_sku_owner`` answers for one unit,
	with ``pack`` (the pack's own code) and ``quantity`` (the units in it)."""
	row = frappe.db.sql(
		f"""select version.sku_code, version.erp_item as item_code, packed.company,
			packed.enabled and ifnull(one.enabled, 0) as enabled, offer.store_sku as pack, offer.quantity
		from `tab{DOCTYPE}` packed
		join `tab{OFFER}` offer on offer.name = packed.sellable_offer
		join `tabPIM SKU` version on version.name = offer.sku
		left join `tab{OF_THE_ITEM}` one on one.sku = offer.sku and one.company = packed.company
		where packed.code = %s""",
		(code,),
		as_dict=True,
	)
	if not row:
		return None
	return {**row[0], "enabled": bool(row[0].enabled), "quantity": flt(row[0].quantity) or 1.0}


def for_page(versions):
	"""``{PIM SKU: {company: [{"label", "code"}]}}`` for the product's page."""
	names = [version["sku"] for version in versions]
	found = {}
	for row in frappe.db.sql(
		f"""select offer.sku, packed.company, packed.code, offer.display_label
		from `tab{DOCTYPE}` packed join `tab{OFFER}` offer on offer.name = packed.sellable_offer
		where offer.sku in %s and packed.enabled = 1 and offer.enabled = 1
		order by offer.quantity asc, packed.creation asc""",
		(tuple(names or [""]),),
		as_dict=True,
	):
		companies = found.setdefault(row.sku, {})
		companies.setdefault(row.company, []).append({"label": row.display_label, "code": row.code})
	return found
