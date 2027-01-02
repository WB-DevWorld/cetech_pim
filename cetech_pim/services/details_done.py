# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The press General details are done, on the product's page (D73).

Frank, in his description of the retail workflow (December 2026): the till "does not need the entire
AI content-refinement process", so "once the product has been completed and submitted from Stage 2
into Stage 3, the system should automatically generate and assign its SKU", and "this submission is
the trigger that tells POS that the product is ready for offline sales". Words, pictures and the
text for each shop can follow later; the shop counter does not wait for them.

So the press asks only for the general details: the name, the kind of product, the category where
the catalogue's rule demands one, the details the kind marks as needed that are the same for every
version, the business that owns the goods (D31), and at least one version with its stock item and
the unit it is counted in. What is missing is listed with the part of the page it is filled in on,
and then nothing at all is done.

When nothing is missing, one press does this, all of it or none of it:

1. versions the person has put in on the page and not saved yet are saved by `simple.add_versions`,
   exactly as its own button saves them. So a PIM code, and an ERPNext Item where PIM Settings lets
   the PIM make one, come into being as they always did, no earlier and no differently;
2. each version gets the company SKU of the business that owns its goods (`services/company_skus.py`);
3. a product that is still a new Draft takes the review's own first step, Begin Enrichment, where the
   person may take it. No new state is made;
4. the product keeps who pressed first and when. Nobody types these, and they are not sealed, so
   no approval becomes out of date.

Pressing again is harmless: it gives what is still missing, such as the company SKU of a version
added since, and says what it did. The general details can be changed afterwards as before.

The press makes no price and no stock. Whether the till can sell the product now is read from
ERPNext by `services/till.py`.

Goods that expire need batches on their stock item before the first goods come in, and the press is
the last quiet moment before that. So where PIM Settings has Batches for Goods That Expire ticked
(D70), the page tells whoever may press what is still to tick, and who can (`batches.advice`). That
is advice beside the list of what is missing: it is never in it, and the press goes through.
"""

import frappe
from frappe import _
from frappe.utils import cint, cstr, escape_html, format_datetime, get_fullname

from cetech_pim.services import batches, company_packs, company_skus
from cetech_pim.services.items import may_make_items, owner_for
from cetech_pim.services.items import settings as item_settings
from cetech_pim.services.same_moment import back_to, done_afresh
from cetech_pim.services.variants import product_variant_dimensions

PRODUCT = "PIM Product Model"
BY = "details_done_by"
ON = "details_done_on"
PRESS_ROLES = frozenset({"PIM Editor", "PIM Manager", "System Manager"})
# The page's own name for where the business that owns the goods is chosen.
OWNER_PART = "general"
PART_ORDER = ("words", "basics", "details", "versions", OWNER_PART)


def keep_details_done(doc):
	"""From the product's validate: who pressed and when is written by the press only, never entered."""
	before = None if doc.is_new() else doc.get_doc_before_save()
	doc.set(BY, before.get(BY) if before else None)
	doc.set(ON, before.get(ON) if before else None)


def may_press(user=None):
	"""Whoever may add versions to a product: a PIM Editor or a PIM Manager."""
	user = user or frappe.session.user
	if user != "Administrator" and not PRESS_ROLES.intersection(frappe.get_roles(user)):
		return False
	return bool(frappe.has_permission("PIM SKU", "create", user=user))


# ---------------------------------------------------------------- what is still missing


def general_left(doc, saved, pending=(), item_unit=None):
	"""The general details that are still missing, as the page's ``[{"part", "text"}]``.

	``saved`` are the product's versions (`simple._versions`), ``pending`` the versions the person
	has put in on the page and not saved yet, in the form `simple.add_versions` takes.
	"""
	from cetech_pim.services import simple
	from cetech_pim.services.health import assess_stored

	left = []

	def add(part, text):
		if not any(row["part"] == part and row["text"] == text for row in left):
			left.append({"part": part, "text": text})

	if not cstr(doc.product_name).strip():
		add("words", _("Write the name staff see"))
	if not doc.product_family or not frappe.db.exists("PIM Product Family", doc.product_family):
		add("basics", _("Choose what kind of product it is"))
	differs = {dimension.attribute for dimension in product_variant_dimensions(doc.name)}
	for finding in assess_stored(doc).findings:
		if not cint(finding.blocks_readiness):
			continue
		if finding.rule == "missing_primary_category":
			add("basics", _("Choose a category"))
		elif (
			finding.rule == "required_family_attribute_missing"
			and finding.attribute
			and finding.attribute not in differs
		):
			label = frappe.db.get_value("PIM Attribute", finding.attribute, "attribute_name")
			add("details", _("Fill in {0}").format(label or finding.attribute))
	if not saved and not pending:
		add("versions", _("Add the versions you sell") if differs else _("Choose its stock item"))
	making = [row for row in pending if not cstr(row.get("erp_item")).strip()]
	if making and not may_make_items():
		add(
			"versions",
			_(
				"Pick the stock item for each version. If it is not in ERPNext yet, ask a PIM Manager to add it"
			)
			if item_settings().enabled
			else _(
				"Pick the stock item for each version. The PIM does not make stock items on this site: whoever looks after stock adds it in ERPNext"
			),
		)
	elif making and not (cstr(item_unit).strip() or item_settings().stock_uom or simple._erpnext_unit()):
		add("versions", _("Choose what it is counted in"))
	if not _owner_known(doc.name, saved):
		add(OWNER_PART, _("Choose the business that owns the goods"))
	# In the order the parts stand on the page.
	return sorted(left, key=lambda row: PART_ORDER.index(row["part"]))


def _owner_known(name, saved):
	"""True when every version has an owner: the product's or PIM Settings', else each Item's own."""
	if owner_for(name):
		return True
	return bool(saved) and all(company_skus.owners_of(name, saved).values())


def _versions_left(name, versions):
	"""After the versions are saved: a version that lacks what every version must have."""
	from cetech_pim.services.health import assess_stored

	if not versions:
		return [{"part": "versions", "text": _("Add the versions you sell")}]
	differs = {dimension.attribute for dimension in product_variant_dimensions(name)}
	left = []
	for finding in assess_stored(name).findings:
		if (
			cint(finding.blocks_readiness)
			and finding.rule == "required_family_attribute_missing"
			and finding.attribute in differs
		):
			label = frappe.db.get_value("PIM Attribute", finding.attribute, "attribute_name")
			left.append({"part": "versions", "text": _("Give every version its {0}").format(label)})
	return left


def where(part, differs):
	"""The part of the product's page a missing thing is filled in on, by its title there."""
	return {
		"words": _("Name and description"),
		"basics": _("Category and brand"),
		"details": _("Details"),
		"versions": _("Sizes, colours and stock") if differs else _("Stock item"),
		OWNER_PART: _("General details"),
	}.get(part, "")


def _refuse(name, left):
	differs = bool(product_variant_dimensions(name))
	frappe.throw(
		_("Not done yet. Still needed:")
		+ "<ul>"
		+ "".join(
			"<li>{0}</li>".format(
				escape_html(
					_("{0}, under {1}").format(row["text"], where(row["part"], differs))
					if row["part"]
					else row["text"]
				)
			)
			for row in left
		)
		+ "</ul>",
		frappe.ValidationError,
		title=_("General details"),
	)


# ---------------------------------------------------------------- the press


@frappe.whitelist(methods=["POST"])
@done_afresh
def press(name, versions=None, sold_as=None, item_unit=None):
	"""General details are done. All of it, or nothing and the list of what is missing.

	``versions``, ``sold_as`` and ``item_unit`` are what `simple.add_versions` takes: the versions
	the person has put in on the page and not saved yet. Gives ``{"did": [sentences], "first": whether
	this was the first press, "product": the page}``.
	"""
	from cetech_pim.services import simple

	doc = simple._readable(name)
	if not may_press():
		frappe.throw(
			_(
				"Your login may not add versions to a product, so it cannot say that the general details are done. Ask a PIM Editor."
			),
			frappe.PermissionError,
		)
	rows = frappe.parse_json(versions) or []
	if rows and not simple._is_open(doc.editorial_state):
		frappe.throw(
			_(
				"This product is no longer a draft, so versions cannot be added. Reload the page to see where it is."
			),
			frappe.ValidationError,
		)
	left = general_left(doc, simple._versions(doc.name), rows, item_unit)
	if left:
		_refuse(doc.name, left)
	point = "pim_details_done"
	frappe.db.savepoint(point)
	try:
		did, first = _do(doc, rows, sold_as, item_unit)
	except Exception as exc:
		back_to(point, exc)
		raise
	return {"did": did, "first": first, "product": simple.product(doc.name)}


def _do(doc, rows, sold_as, item_unit):
	from cetech_pim.services import simple

	did = []
	if rows:
		answer = simple.add_versions(doc.name, rows, sold_as, item_unit)
		if answer["failed"]:
			# One version that cannot be saved stops the press: the others go back with it.
			_refuse(
				doc.name,
				[
					# A whole sentence of its own: it says what to do, so no part is named after it.
					{"part": None, "text": "{0}: {1}".format(row["label"], row["message"])}
					for row in answer["failed"]
				],
			)
		did.append(
			_("1 version was saved.")
			if answer["added"] == 1
			else _("{0} versions were saved.").format(answer["added"])
		)
	versions = simple._versions(doc.name)
	left = _versions_left(doc.name, versions)
	if left:
		_refuse(doc.name, left)
	did += _give_company_skus(doc.name, versions)
	doc = frappe.get_doc(PRODUCT, doc.name)
	if (doc.editorial_state or "Draft") == "Draft":
		doc = simple._step_on(doc, ("Begin Enrichment",))
		if doc.editorial_state == "Enrichment":
			did.append(_("On the full form its state is now Enrichment."))
	first = not doc.get(ON)
	if first:
		# Not a change of what is checked or sealed: no new revision, and the form's date stays.
		frappe.db.set_value(
			PRODUCT,
			doc.name,
			{BY: frappe.session.user, ON: frappe.utils.now()},
			update_modified=False,
		)
		did.insert(0, _("The general details are marked as done."))
	if not did:
		did.append(_("Nothing was missing: every version has its company SKU already."))
	return did, first


def _give_company_skus(name, versions):
	"""Each version gets the company SKU of the business that owns its goods, where it has none."""
	given, packs = {}, 0
	last = None
	owners = company_skus.owners_of(name, versions)
	have = company_skus.have_a_code(versions, owners)
	for version in versions:
		owner = owners.get(version["sku"])
		if not owner:
			_refuse(name, [{"part": OWNER_PART, "text": _("Choose the business that owns the goods")}])
		if version["sku"] in have:
			packs += len(company_packs.of_a_company(version["sku"], owner))
			continue
		last = company_skus.company_sku(version["sku"], owner, make=True)
		given[owner] = given.get(owner, 0) + 1
	if len(versions) == 1 and last:
		return [_("{0} sells it under the company SKU {1}.").format(next(iter(given)), last)]
	# Packs from before 31 December 2026, or of a company that did not sell the item for a while.
	said = [
		_("1 pack got its company SKU.")
		if packs == 1
		else _("{0} packs got their company SKUs.").format(packs)
	]
	return (said if packs else []) + [
		_("{0} got its company SKU for 1 version.").format(owner)
		if many == 1
		else _("{0} got its company SKU for {1} versions.").format(owner, many)
		for owner, many in given.items()
	]


# ---------------------------------------------------------------- on the product's page


@frappe.whitelist()
def still_needed(name, versions=None, item_unit=None):
	"""What the press would still ask for, for the page to show with the part each is filled in on.

	Empty when the press would go through. Reads only.
	"""
	from cetech_pim.services import simple

	doc = simple._readable(name)
	rows = frappe.parse_json(versions) or []
	return general_left(doc, simple._versions(doc.name), rows, item_unit)


def for_page(doc, versions):
	"""What the product's page shows of the general details and the company SKUs."""
	from cetech_pim.services import simple

	can_press = may_press()
	done = None
	if doc.get(ON):
		done = {
			"by": get_fullname(doc.get(BY)) if doc.get(BY) else "",
			"on": format_datetime(doc.get(ON), "d MMM yyyy, HH:mm"),
		}
	owners = company_skus.owners_of(doc.name, versions)
	manager = company_skus.is_manager()
	# Asked for on the page only while the product can still be changed there.
	owner_needed = bool(
		can_press and simple._is_open(doc.editorial_state) and not _owner_known(doc.name, versions)
	)
	owner = (owner_for(doc.name) or "") if can_press else ""
	# Until the press gives the codes, an owner chosen by mistake is changed on the page.
	owner_open = bool(owner and not done and simple._is_open(doc.editorial_state))
	without = 0
	if can_press and done:
		without = len(versions) - len(company_skus.have_a_code(versions, owners))
	return {
		"done": done,
		"can_press": can_press,
		"owner_needed": owner_needed,
		# Whose company SKU the press gives, where an Item does not name another owner of its own.
		"owner": owner,
		"owner_open": owner_open,
		"company_skus": company_skus.for_page(versions, owners),
		"can_add_company": manager,
		"companies": company_skus.companies() if manager or owner_needed or owner_open else [],
		# ERPNext limits this login to some companies: the page says so where it offers the list.
		"companies_limited": company_skus.are_limited() if manager or owner_needed or owner_open else False,
		"without_code": without,
		# Goods that expire: advice for whoever presses, never one of the things the press asks
		# for. Only while PIM Settings has Batches for Goods That Expire ticked (D70).
		"batches": batches.advice(doc, versions) if can_press else [],
	}
