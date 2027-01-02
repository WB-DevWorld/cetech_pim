# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""A SKU of its own for each company that sells an item (D73).

Frank, in his description of the retail workflow (December 2026): "Item codes and SKUs are not the
same things", and "different companies selling the same physical product should have their own
unique SKUs, even if it's the same item code". An item (a PIM SKU) keeps what it has: one ERPNext
Item, one Item code and one PIM code, for every company (D21, ADR-0014 in CETECH-ERPNext). What is
new is a second code beside it, the **company SKU**: one for each company that sells the item, kept
as a PIM Company SKU.

The code comes from the counter every PIM code comes from, with the same prefix and the next
number (`services/sku_codes.py`), so it says nothing, not even which company it is for (D21, D32),
and no item, pack or company ever shares a code with another. It is given when a company starts to
sell the item, never typed, never changed and never given to anything else. A company has one code
for an item, for good: a company that stops selling it has its record switched off, not deleted,
because a label, a till or an old order may still carry the code (in the spirit of D27).

Who may have one given: whoever may add items to a product, for the company that owns the goods
(D31); a PIM Manager for any other company. The press General details are done
(`services/details_done.py`) gives the owner's code for every version of a product.

A pack of several units has a code for each of these companies too (`services/company_packs.py`).
None of this writes anything in ERPNext, and nothing here says which shop a company sells in:
that is the store app's, which reads the codes through `cetech_pim.api`.
"""

import frappe
from frappe import _
from frappe.permissions import get_allowed_docs_for_doctype, get_user_permissions
from frappe.utils import cint

from cetech_pim.services import company_packs
from cetech_pim.services.items import owner_for
from cetech_pim.services.sku_codes import allocate_company_code
from cetech_pim.services.where_sold import ITEM_OWNER_FIELD, item_owner

DOCTYPE = "PIM Company SKU"
PRODUCT = "PIM Product Model"
VERSION = "PIM SKU"
MANAGER_ROLES = frozenset({"PIM Manager", "System Manager"})


# ---------------------------------------------------------------- the record


def validate_company_sku(doc):
	"""From validate: the item and the company stay, the pair is there once, and the code is given."""
	if not doc.is_new():
		_keep_what_was_given(doc)
		return
	version = _read_version(doc.sku)
	if not doc.company or not frappe.db.exists("Company", doc.company):
		frappe.throw(_("Choose the company that sells the item."), frappe.ValidationError)
	other = frappe.db.get_value(
		DOCTYPE, {"sku": doc.sku, "company": doc.company}, ["code", "enabled"], as_dict=True
	)
	if other:
		frappe.throw(
			_(
				"{0} already has the company SKU {1} for this item. A company has one code for an item."
			).format(doc.company, other.code)
			if cint(other.enabled)
			else _(
				"{0} had the company SKU {1} for this item, and it is switched off. To sell the item again, a PIM Manager ticks Enabled on that company SKU: the code stays the same."
			).format(doc.company, other.code),
			frappe.ValidationError,
		)
	require_may_give(doc.sku, doc.company)
	doc.enabled = 1
	# Last, so that a save refused above takes no number. Whatever was typed or sent is not looked at.
	doc.code = allocate_company_code(version.sku_code)


def _keep_what_was_given(doc):
	"""The code, the item and the company of a company SKU never change. Only Enabled does."""
	stored = frappe.db.get_value(DOCTYPE, doc.name, ["code", "sku", "company"], as_dict=True)
	if doc.sku != stored.sku or doc.company != stored.company:
		frappe.throw(
			_(
				"A company SKU stays with its item and its company. For another company, add a new one on the product's page."
			),
			frappe.ValidationError,
		)
	doc.code = stored.code


def _read_version(sku):
	version = sku and frappe.db.get_value(VERSION, sku, ["name", "sku_code", "enabled"], as_dict=True)
	if not version:
		frappe.throw(_("Choose the item the company sells."), frappe.ValidationError)
	if not cint(version.enabled):
		frappe.throw(
			_("This item is switched off, so no company SKU is given for it. Switch the item on first."),
			frappe.ValidationError,
		)
	return version


def refuse_deleting(doc):
	"""From on_trash. A code that was given is kept: the record is switched off instead.

	Remove example products takes the company SKUs of example items away with them, and a System
	Manager is not held back, as with an approved product (D27).
	"""
	from cetech_pim.services.examples import REMOVAL_FLAG
	from cetech_pim.services.review import may_delete_approved

	if doc.flags.get(REMOVAL_FLAG) or may_delete_approved():
		return
	frappe.throw(
		_(
			"A company SKU is not deleted once it is given, because a label, a till or an order may carry it. Untick Enabled on it instead."
		),
		frappe.ValidationError,
	)


# ---------------------------------------------------------------- who may


def is_manager(user=None):
	user = user or frappe.session.user
	return user == "Administrator" or bool(MANAGER_ROLES.intersection(frappe.get_roles(user)))


def owner_of(sku):
	"""The company that owns the goods of an item (D31), or None.

	The ERPNext Item says it where the site's set-up made that box and it is filled in: an Item keeps
	its owner. Else the product's Owning Business, else the one of PIM Settings.
	"""
	version = sku and frappe.db.get_value(VERSION, sku, ["erp_item", "product_model"], as_dict=True)
	if not version:
		return None
	return item_owner(version.erp_item) or owner_for(version.product_model)


def owners_of(product, versions):
	"""``{PIM SKU: owner}`` for the versions of one product, as `simple._versions` gives them."""
	usual = owner_for(product)
	codes = [version["item"] for version in versions if version["item"]]
	own = {}
	if codes and frappe.db.has_column("Item", ITEM_OWNER_FIELD):
		own = dict(
			frappe.get_all(
				"Item",
				filters={"name": ["in", codes], ITEM_OWNER_FIELD: ["is", "set"]},
				fields=["name", ITEM_OWNER_FIELD],
				as_list=True,
			)
		)
	return {version["sku"]: own.get(version["item"]) or usual for version in versions}


def require_may_give(sku, company):
	"""Raise unless this person may have a company SKU given to ``company`` for the item ``sku``."""
	if not frappe.has_permission(VERSION, "create"):
		frappe.throw(
			_(
				"Your login may not add items to a product, so it cannot have a company SKU given. Ask a PIM Editor or a PIM Manager."
			),
			frappe.PermissionError,
		)
	if is_manager() or company == owner_of(sku):
		return
	frappe.throw(
		_(
			"Only a PIM Manager can add a company other than the one that owns the goods. Ask a PIM Manager to add {0}."
		).format(company),
		frappe.PermissionError,
	)


# ---------------------------------------------------------------- reading and giving


def company_sku(sku, company, make=False):
	"""The code ``company`` sells the item ``sku`` (the name of a PIM SKU) under, or None.

	With ``make`` the code is given when the company has none for the item yet, under the signed-in
	person's own rights: whoever may add items to a product for the company that owns the goods, a
	PIM Manager for any other company. Each pack of the item then has its code for the company too. A code that was switched off is given back as it is; whether
	the company still sells the item is in `company_skus`.
	"""
	if not sku or not company:
		return None
	had = frappe.db.get_value(DOCTYPE, {"sku": sku, "company": company}, ["code", "enabled"], as_dict=True)
	if had:
		if make and cint(had.enabled):
			# A pack from before packs had these codes gets its own now.
			company_packs.of_a_company(sku, company)
		return had.code
	if not make:
		return None
	return frappe.get_doc({"doctype": DOCTYPE, "sku": sku, "company": company}).insert().code


def company_skus(item_code=None, sku=None, pack=None):
	"""``{company: code}`` for one item: the company SKU of each company that sells it now.

	The item is named by ``item_code``, its ERPNext Item code, or by ``sku``, the name of its PIM SKU
	or its PIM code (``PIM-000123``). Empty when the item is not known or no company has a code for
	it. A company SKU that was switched off is left out. For the store app, which labels the sellers
	of a product at a shop with these.

	``pack``, the code or the name of a pack (a PIM Sellable Offer of several units), asks for the codes
	of that pack instead: each company that sells the item has one for each of its packs.
	"""
	if pack:
		return company_packs.codes_of(pack)
	version = _version(item_code, sku)
	if not version:
		return {}
	return {
		row.company: row.code
		for row in frappe.get_all(
			DOCTYPE,
			filters={"sku": version, "enabled": 1},
			fields=["company", "code"],
			order_by="creation asc, name asc",
		)
	}


def _version(item_code=None, sku=None):
	"""The PIM SKU meant by an Item code, a PIM SKU's name or a PIM code. The one in use comes first."""
	if sku:
		if frappe.db.exists(VERSION, sku):
			return sku
		return frappe.db.get_value(VERSION, {"sku_code": sku}, "name")
	if not item_code:
		return None
	found = frappe.get_all(
		VERSION,
		filters={"erp_item": item_code},
		pluck="name",
		order_by="enabled desc, creation desc",
		limit=1,
	)
	return found[0] if found else None


def company_sku_owner(code, packs=False):
	"""Whose a company SKU is: ``{"sku_code", "item_code", "company", "enabled"}``, or None.

	``sku_code`` is the item's PIM code, ``item_code`` its ERPNext Item code, ``company`` the company
	that sells it under ``code``, and ``enabled`` whether it still does. None for anything that is
	not a company SKU, an item's own PIM code and a pack's code among them. For the store app, which
	matches an order line that carries a company SKU to its item and its seller with this.

	With ``packs`` the code may also be a company's SKU for a pack. The answer then has ``pack`` (the
	pack's own code) and ``quantity`` (the units in it) as well. Without it such a code is answered with
	None, so that nobody who does not ask for packs takes a box of 50 for one piece.
	"""
	if not code:
		return None
	row = frappe.db.get_value(DOCTYPE, {"code": code}, ["sku", "company", "enabled"], as_dict=True)
	if not row:
		return company_packs.owner_of(code) if packs else None
	version = frappe.db.get_value(VERSION, row.sku, ["sku_code", "erp_item"], as_dict=True)
	if not version:
		return None
	return {
		"sku_code": version.sku_code,
		"item_code": version.erp_item,
		"company": row.company,
		"enabled": bool(cint(row.enabled)),
	}


# ---------------------------------------------------------------- on the product's page


def for_page(versions, owners):
	"""The company SKUs of each version, for the product's page: ``{PIM SKU: [{"company", "code", "owner",
	"packs"}]}``, ``packs`` being ``[{"label", "code"}]``, the same company's codes for its packs.

	``versions`` is what `simple._versions` gave and ``owners`` what `owners_of` gave for them. A
	version that no company sells is not in the answer, and a code that was switched off is left out.
	"""
	names = [version["sku"] for version in versions]
	if not names or not frappe.has_permission(DOCTYPE, "read"):
		return {}
	found, packs = {}, company_packs.for_page(versions)
	for row in frappe.get_all(
		DOCTYPE,
		filters={"sku": ["in", names], "enabled": 1},
		fields=["sku", "company", "code"],
		order_by="creation asc, name asc",
	):
		found.setdefault(row.sku, []).append(
			{
				"company": row.company,
				"code": row.code,
				"owner": row.company == owners.get(row.sku),
				"packs": packs.get(row.sku, {}).get(row.company, []),
			}
		)
	return found


def have_a_code(versions, owners):
	"""The versions whose owner has a company SKU for them, switched off or not."""
	names = [version["sku"] for version in versions]
	return {
		row.sku
		for row in frappe.get_all(DOCTYPE, filters={"sku": ["in", names or [""]]}, fields=["sku", "company"])
		if row.company == owners.get(row.sku)
	}


def companies():
	"""The names of the companies that this login may choose, for the list of sellers and of owners.

	ERPNext can limit a login to some companies (User Permission). Frappe then refuses each record that
	names another one, a company SKU and a product with its owner too, so the list leaves those out.
	"""
	names = frappe.get_all("Company", pluck="name", order_by="name asc", limit=200)
	for allowed in _limits():
		names = [name for name in names if name in allowed]
	return names


def _limits():
	"""The companies this login is limited to, for each record that names the chosen one. Empty: no limit."""
	rules = get_user_permissions(frappe.session.user).get("Company") or []
	found = [get_allowed_docs_for_doctype(rules, doctype) for doctype in (DOCTYPE, PRODUCT)]
	return [allowed for allowed in found if allowed]


def are_limited():
	"""Whether the list of `companies` leaves some out for this login."""
	return bool(_limits())


@frappe.whitelist(methods=["POST"])
def add_company(product, sku, company):
	"""A PIM Manager adds a company that sells a product: each version named gets a company SKU for it.

	``sku`` is one version, or a list of them: a company sells all of a product, or only some of its
	versions. Nothing else changes, and asking again gives the codes that are there.
	"""
	from cetech_pim.services import simple

	doc = simple._readable(product)
	if isinstance(sku, str) and sku.startswith("["):
		sku = frappe.parse_json(sku)
	names = list(dict.fromkeys(sku if isinstance(sku, list) else [sku]))
	for name in names:
		if (
			not isinstance(name, str)
			or frappe.db.get_value(VERSION, name or None, "product_model") != doc.name
		):
			frappe.throw(_("This version is not there any more. Reload the page."), frappe.DoesNotExistError)
	if not is_manager():
		frappe.throw(
			_("Only a PIM Manager can add a company that sells a product. Ask a PIM Manager."),
			frappe.PermissionError,
		)
	if not names:
		frappe.throw(_("Choose at least one version that the company sells."), frappe.ValidationError)
	if not isinstance(company, str) or not frappe.db.exists("Company", company):
		frappe.throw(_("Choose the company from the list."), frappe.ValidationError)
	if company not in companies():
		frappe.throw(
			_(
				"Your login is limited to other companies, so it cannot add {0}. Nothing was changed. Ask a System Manager."
			).format(company),
			frappe.PermissionError,
		)
	codes = [_sells_again(name, company) or company_sku(name, company, make=True) for name in names]
	return {"code": codes[0], "codes": codes, "product": simple.product(doc.name)}


def _sells_again(sku, company):
	"""A company that sells the item again has its old code back."""
	had = frappe.db.get_value(DOCTYPE, {"sku": sku, "company": company}, ["name", "enabled"], as_dict=True)
	if not had or cint(had.enabled):
		return None
	again = frappe.get_doc(DOCTYPE, had.name)
	again.enabled = 1
	again.save()
	return again.code
