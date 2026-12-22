# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Every Item needs the cost centre of its shop or business (Frank, 18 Dec 2026).

CETECH Ghana's shops and the businesses inside Consolidated Businesses are cost centres. A sale
line takes its cost centre from the Item's default for that company (Item Defaults, Selling Cost
Center), so an Item without one puts its sales on no shop or business, and the monthly split of
Consolidated Businesses (CETECH-ERPNext `erpnext/consolidated/`) cannot give them to anyone.

When PIM Settings has "Every Item Needs a Shop or Business Cost Centre" ticked (off by default),
ERPNext saves no Item, new or changed, unless at least one of its Item Defaults rows names, as
Selling Cost Center:

- a cost centre that is not a group,
- of the company of that row,
- other than that company's own default cost centre (the one ERPNext makes, such as "Main"),
  which belongs to no shop or business. A company with no shops of its own, such as KingSales
  (a business that is a company, ADR-0011 in CETECH-ERPNext), is itself the business: there the
  default counts (22 Dec 2026).

A switched-off (disabled) Item is let through, so an Item can always be switched off.

This only refuses a save. It writes nothing on the Item or anywhere else.

For an Item the PIM makes, `cost_centre_for` says which cost centre it gets (D35, 22 Dec 2026): the
product's own **Shop or Business Cost Centre**, else its family's, else the default of an owning
company that has no shops. `services/items.py` writes it.
"""

import frappe
from frappe import _
from frappe.utils import cint

SWITCH = "items_need_cost_centre"
# The box on PIM Product Model and on PIM Product Family.
CHOICE = "shop_cost_centre"


def required():
	"""True when PIM Settings asks for a cost centre on every Item."""
	if not frappe.get_meta("PIM Settings").has_field(SWITCH):
		return False
	return bool(cint(frappe.db.get_single_value("PIM Settings", SWITCH)))


def shop_cost_centres(doc):
	"""The Item's Selling Cost Centers that count as a shop or business, and the reasons the others don't."""
	good, reasons = [], []
	for row in doc.get("item_defaults") or []:
		centre = row.get("selling_cost_center")
		if not centre:
			continue
		reason = why_not_a_shop(centre, row.company)
		if reason:
			reasons.append(reason)
		else:
			good.append(centre)
	return good, reasons


def why_not_a_shop(centre, company=None):
	"""Why a cost centre does not count as a shop or business (of the company, when named), or None."""
	found = frappe.db.get_value("Cost Center", centre, ["company", "is_group"], as_dict=True)
	if not found:
		return _("{0} is not a cost centre").format(centre)
	if found.is_group:
		return _("{0} is a group of cost centres, not one shop or business").format(centre)
	if company and found.company != company:
		return _("{0} belongs to {1}, not to {2}").format(centre, found.company, company)
	if centre == _company_default(found.company) and has_shops(found.company):
		return _("{0} is the company's own default cost centre, which belongs to no shop or business").format(
			centre
		)
	return None


def _company_default(company):
	return frappe.get_cached_value("Company", company, "cost_center")


def has_shops(company):
	"""True when the company has a cost centre in use, not a group, besides its own default."""
	return bool(
		frappe.db.exists(
			"Cost Center",
			{
				"company": company,
				"is_group": 0,
				"disabled": 0,
				"name": ["!=", _company_default(company) or ""],
			},
		)
	)


def validate_choice(doc):
	"""Refuse a Shop or Business Cost Centre that is none, on a product or a family. Only when it changes."""
	centre = doc.get(CHOICE)
	if not centre or not doc.has_value_changed(CHOICE):
		return
	reason = why_not_a_shop(centre)
	if not reason and frappe.db.get_value("Cost Center", centre, "disabled"):
		reason = _("{0} is switched off in ERPNext").format(centre)
	if reason:
		frappe.throw(
			_("Choose another Shop or Business Cost Centre: {0}.").format(reason), frappe.ValidationError
		)


def cost_centre_for(product_model, owner=None):
	"""The cost centre an Item the PIM makes for this product gets, or None.

	The product's own choice comes first. The family's counts only for goods of the company it
	belongs to: a family is shared by every business, and a CETECH Ghana shop earns nothing from
	KingSales' goods. ``owner`` is the company that owns the goods; with none known, the family's
	is taken. An owner with no shops of its own is itself the business: its default is taken.
	"""
	if not product_model:
		return None
	product = frappe.db.get_value(
		"PIM Product Model", product_model, [CHOICE, "product_family"], as_dict=True
	)
	if not product:
		return None
	if product.get(CHOICE):
		return product.get(CHOICE)
	centre = product.product_family and frappe.db.get_value(
		"PIM Product Family", product.product_family, CHOICE
	)
	if centre and (not owner or frappe.db.get_value("Cost Center", centre, "company") == owner):
		return centre
	if owner and not has_shops(owner):
		return _company_default(owner) or None
	return None


def check_item_cost_centre(doc, method=None):
	"""Item validate: refuse an Item with no shop or business cost centre, when PIM Settings asks for one."""
	if not required() or cint(doc.get("disabled")):
		return
	good, reasons = shop_cost_centres(doc)
	if good:
		return
	message = _(
		"Item {0} needs the cost centre of its shop or business. Under Item Defaults, add a row for its company and choose the shop or business as Selling Cost Center."
	).format(doc.get("item_code") or doc.name)
	if reasons:
		message += " " + _("Not counted: {0}.").format("; ".join(reasons))
	frappe.throw(message, frappe.ValidationError, title=_("Cost centre needed"))
