# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Help with kinds of product where the work is, not on another form (D62).

Two staff members tried the PIM on 24 Dec 2026. They stopped where a kind did not come in versions,
where a choice such as Yellow was missing, and where they had to guess which kind an item was. Here:

- `kinds_for_groups`: the kind an ERPNext item group points to, offered and never chosen silently.
- `plan_versions`, `set_up_versions`: a PIM Manager lets a kind come in the versions an ERPNext
  template has. The attribute and its choices are copied from ERPNext once; ERPNext is only read.
- `add_choices`: a PIM Manager adds choices to an attribute from where one was missing.
- `add_category`: a PIM Manager adds a category of our shops from where it was missing (D83).
- `ask_manager`: somebody who may add products and not set up kinds asks for a kind, a category or a
  choice from where it was missing. A note for each PIM Manager; nothing is set up by it.

Everything is written as ordinary records with the person's own rights and every rule of the forms.
"""

import re

import frappe
from frappe import _
from frappe.utils import cint, cstr, strip_html

from cetech_pim.services.attributes import SELECT_TYPES
from cetech_pim.services.same_moment import back_to
from cetech_pim.services.variants import family_variant_dimensions

FAMILY = "PIM Product Family"
CATEGORY = "PIM Category"
ATTRIBUTE = "PIM Attribute"
OPTION = "PIM Attribute Option"
SAVEPOINT = "pim_kind_setup"
MOST_CHOICES = 100
# Where an attribute copied from ERPNext stands until a Manager moves it.
GROUP = ("versions", "Versions")


def may_set_up():
	return bool(
		frappe.session.user == "Administrator"
		or {"PIM Manager", "System Manager"}.intersection(frappe.get_roles())
	)


def _require_manager():
	if not may_set_up():
		frappe.throw(
			_("Only a PIM Manager can change what a kind of product asks. Ask a PIM Manager."),
			frappe.PermissionError,
		)


# ---------------------------------------------------------------- which kind an item is


def kinds_for_groups(item_groups):
	"""``{item group: {"value", "label"}}`` where one kind, and only one, fits the group.

	First the kinds that name the group as theirs. Where none does, the kind of the approved
	products whose Items are in the group. Two that fit equally well give no answer.
	"""
	wanted = [group for group in dict.fromkeys(item_groups) if group]
	if not wanted:
		return {}
	named, used = {}, {}
	for row in frappe.get_list(
		FAMILY,
		filters={"enabled": 1, "erp_item_group": ["in", wanted]},
		fields=["name", "family_name", "erp_item_group"],
		limit=0,
	):
		named.setdefault(row.erp_item_group, {})[row.name] = row.family_name
	for row in frappe.db.sql(
		"""
		select distinct item.item_group, family.name, family.family_name
		from `tabPIM SKU` sku
		inner join `tabItem` item on item.name = sku.erp_item
		inner join `tabPIM Product Model` product on product.name = sku.product_model
		inner join `tabPIM Product Family` family on family.name = product.product_family
		where sku.enabled = 1 and family.enabled = 1 and product.editorial_state = 'Approved'
			and item.item_group in %(groups)s
		""",
		{"groups": wanted},
		as_dict=True,
	):
		used.setdefault(row.item_group, {})[row.name] = row.family_name
	found = {}
	for group in wanted:
		kinds = named.get(group) or used.get(group) or {}
		if len(kinds) == 1:
			[(name, label)] = kinds.items()
			found[group] = {"value": name, "label": label}
	return found


# ---------------------------------------------------------------- a kind that comes in versions


def key(text):
	"""A name as it is compared: Colour, colour and Color are one."""
	from cetech_pim.services.from_items import _key

	return _key(text)


def template_values(code):
	"""``{ERPNext attribute: [values]}`` that the versions of this template have, each once, in order."""
	items = frappe.get_all(
		"Item", filters={"variant_of": code, "disabled": 0}, pluck="name", order_by="name asc"
	)
	values = {}
	for row in frappe.get_all(
		"Item Variant Attribute",
		filters={"parent": ["in", items or [""]], "parenttype": "Item"},
		fields=["attribute", "attribute_value"],
		order_by="parent asc, idx asc",
	):
		value = " ".join(cstr(row.attribute_value).split())
		if value and value not in values.setdefault(row.attribute, []):
			values[row.attribute].append(value)
	return {attribute: found for attribute, found in values.items() if found}


def lacking(code, product_family):
	"""What this kind lacks before the template's versions fit it: ``[{"name", "attribute", "state", "choices"}]``.

	``state``: ``new`` (the PIM has no such attribute), ``add`` (it has, the kind does not ask it),
	``tick`` (the kind asks it, but not of each version), ``choices`` (only choices are missing),
	``blocked`` (it cannot be done from here).
	"""
	family = frappe.get_doc(FAMILY, product_family)
	on_family = {row.attribute: row for row in family.family_attributes or []}
	dimensions = {}
	for row in family_variant_dimensions(family.name):
		dimensions.setdefault(key(row.attribute_name), row.attribute)
		dimensions.setdefault(key(row.attribute), row.attribute)
	known = {}
	for row in frappe.get_all(
		ATTRIBUTE, filters={"enabled": 1}, fields=["name", "attribute_name", "data_type"], limit=0
	):
		known.setdefault(key(row.attribute_name), row)
		known.setdefault(key(row.name), row)
	by_name = {row.name: row for row in known.values()}
	plan = []
	for name, values in template_values(code).items():
		attribute = by_name.get(dimensions.get(key(name))) or known.get(key(name))
		if not attribute:
			plan.append(frappe._dict(name=name, attribute=None, state="new", choices=values))
			continue
		choices = _new_choices(attribute.name, values) if attribute.data_type in SELECT_TYPES else []
		row = on_family.get(attribute.name)
		if attribute.name in dimensions.values():
			state = "choices" if choices else None
		elif attribute.data_type not in ("Select", "Text", "Integer", "Decimal", "Measurement"):
			state = "blocked"
		elif row:
			# A value already typed on a product would have nowhere to go.
			state = "blocked" if _on_products(attribute.name, family.name) else "tick"
		else:
			state = "add"
		if state:
			plan.append(
				frappe._dict(
					name=attribute.attribute_name, attribute=attribute.name, state=state, choices=choices
				)
			)
	return plan


def _on_products(attribute, product_family):
	return bool(
		frappe.db.sql(
			"""
			select value.name from `tabPIM Product Attribute Value` value
			inner join `tabPIM Product Model` product on product.name = value.parent
			where value.parenttype = 'PIM Product Model' and value.attribute = %s and product.product_family = %s
			limit 1
			""",
			(attribute, product_family),
		)
	)


def _asked(code, product_family):
	_require_manager()
	if not cint(frappe.db.get_value("Item", cstr(code) or None, "has_variants")):
		frappe.throw(
			_("This stock item has no versions in ERPNext. Load the list again."), frappe.ValidationError
		)
	if not frappe.db.exists(FAMILY, cstr(product_family) or None):
		frappe.throw(_("Choose what kind of product it is."), frappe.ValidationError)
	return lacking(code, product_family)


@frappe.whitelist()
def plan_versions(code, product_family):
	"""What `set_up_versions` would change, one sentence each. Saves nothing."""
	plan = _asked(code, product_family)
	kind = frappe.db.get_value(FAMILY, product_family, "family_name")
	lines = []
	for row in plan:
		if row.state == "blocked":
			lines.append(
				_(
					"{0} cannot be set up from here: products of this kind already use it another way. Open the kind to change it."
				).format(row.name)
			)
			continue
		if row.state == "new":
			lines.append(_("{0} is new in the PIM. It is copied from ERPNext.").format(row.name))
		if row.state in ("new", "add", "tick"):
			lines.append(_("Products of the kind {0} can then differ by {1}.").format(kind, row.name))
		if row.choices:
			lines.append(_("New choices for {0}: {1}.").format(row.name, ", ".join(row.choices)))
	return {
		"kind": kind,
		"lines": lines,
		"possible": bool(plan) and all(row.state != "blocked" for row in plan),
	}


@frappe.whitelist(methods=["POST"])
def set_up_versions(code, product_family):
	"""Let this kind come in the versions the ERPNext template has. All of it, or nothing."""
	plan = _asked(code, product_family)
	if any(row.state == "blocked" for row in plan):
		frappe.throw(
			_("This kind cannot be set up from here. Open it in Product Families, or choose another kind."),
			frappe.ValidationError,
		)
	frappe.db.savepoint(SAVEPOINT)
	try:
		family = frappe.get_doc(FAMILY, product_family)
		for row in plan:
			attribute = row.attribute or _new_attribute(row.name)
			if row.choices:
				_add(attribute, row.choices)
			if row.state in ("new", "add"):
				last = max([cint(line.sort_order) for line in family.family_attributes or []] or [0])
				# Not a must-have: products of this kind that were made before have no such value.
				family.append(
					"family_attributes",
					{"attribute": attribute, "variant_dimension": 1, "required": 0, "sort_order": last + 10},
				)
			elif row.state == "tick":
				for line in family.family_attributes:
					if line.attribute == attribute:
						line.variant_dimension = 1
						line.required = 0
		if any(row.state != "choices" for row in plan):
			family.save()
	except Exception as exc:
		back_to(SAVEPOINT, exc)
		raise
	return {"kind": family.family_name, "changed": len(plan)}


def _new_attribute(name):
	group, title = GROUP
	if not frappe.db.exists("PIM Attribute Group", group):
		frappe.get_doc(
			{
				"doctype": "PIM Attribute Group",
				"group_code": group,
				"group_name": title,
				"sort_order": 5,
				"enabled": 1,
			}
		).insert()
	return (
		frappe.get_doc(
			{
				"doctype": ATTRIBUTE,
				"attribute_code": _free_code(ATTRIBUTE, _code(name, "attribute")),
				"attribute_name": name,
				"attribute_group": group,
				"data_type": "Select",
				"enabled": 1,
			}
		)
		.insert()
		.name
	)


def _code(text, before):
	code = re.sub(r"[^a-z0-9]+", "_", cstr(text).lower()).strip("_")[:60]
	return code if re.match(r"[a-z]", code) else f"{before}_{code}".strip("_")


def _free_code(doctype, code):
	found, number = code, 2
	while frappe.db.exists(doctype, found):
		found, number = f"{code}_{number}", number + 1
	return found


# ---------------------------------------------------------------- choices


def _new_choices(attribute, labels):
	held = {
		key(name)
		for row in frappe.get_all(
			OPTION, filters={"attribute": attribute, "enabled": 1}, fields=["option_label", "option_code"]
		)
		for name in (row.option_label, row.option_code)
	}
	new = []
	for label in labels:
		label = " ".join(cstr(label).split())[:140]
		if label and key(label) not in held:
			held.add(key(label))
			new.append(label)
	return new


def _add(attribute, labels):
	"""Switch on a choice that was switched off, or make it. Returns the records' names."""
	held = frappe.get_all(
		OPTION,
		filters={"attribute": attribute},
		fields=["name", "option_code", "option_label", "sort_order", "enabled"],
	)
	codes = {row.option_code for row in held}
	order = max([cint(row.sort_order) for row in held] or [0])
	names = []
	for label in labels:
		off = next(
			(row for row in held if not cint(row.enabled) and key(row.option_label) == key(label)), None
		)
		if off:
			doc = frappe.get_doc(OPTION, off.name)
			doc.enabled = 1
			names.append(doc.save().name)
			continue
		order += 10
		code = base = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")[:60] or "choice"
		number = 2
		while code in codes:
			code, number = f"{base}_{number}", number + 1
		codes.add(code)
		names.append(
			frappe.get_doc(
				{
					"doctype": OPTION,
					"attribute": attribute,
					"option_code": code,
					"option_label": label,
					"sort_order": order,
					"enabled": 1,
				}
			)
			.insert()
			.name
		)
	return names


@frappe.whitelist(methods=["POST"])
def add_choices(attribute, labels):
	"""Add choices to an attribute, one for each line. Those it has already are left as they are."""
	_require_manager()
	kind = frappe.db.get_value(
		ATTRIBUTE, cstr(attribute) or None, ["attribute_name", "data_type"], as_dict=True
	)
	if not kind or kind.data_type not in SELECT_TYPES:
		frappe.throw(_("Only a detail that is picked from a list has choices."), frappe.ValidationError)
	lines = [line for line in cstr(labels).splitlines() if line.strip()]
	if not lines:
		frappe.throw(_("Write at least one choice, each on its own line."), frappe.ValidationError)
	if len(lines) > MOST_CHOICES:
		frappe.throw(
			_("That is {0} choices. Add at most {1} at a time.").format(len(lines), MOST_CHOICES),
			frappe.ValidationError,
		)
	new = _new_choices(attribute, lines)
	names = _add(attribute, new)
	return {"added": new, "names": names, "there": len(lines) - len(new)}


@frappe.whitelist()
def read_choices(attribute):
	"""The choices of one attribute, for its form."""
	frappe.has_permission(ATTRIBUTE, "read", doc=attribute, throw=True)
	return frappe.get_all(
		OPTION,
		filters={"attribute": attribute},
		fields=["name", "option_label", "enabled"],
		order_by="sort_order asc, creation asc",
	)


@frappe.whitelist()
def category_groups():
	"""The groups a new category can stand in, by name."""
	_require_manager()
	return frappe.get_list(
		CATEGORY,
		filters={"is_group": 1, "enabled": 1},
		fields=["name as value", "category_name as label"],
		order_by="category_name asc",
		limit=0,
	)


@frappe.whitelist(methods=["POST"])
def add_category(category_name, group=None):
	"""Add a category of our shops, or give back the one of that name: ``{"value", "label", "added"}``.

	A category that a person switched off is not switched on by adding it again: it is said instead."""
	_require_manager()
	label = " ".join(strip_html(cstr(category_name)).split())
	if not label:
		frappe.throw(_("Write the name of the category first."), frappe.ValidationError)
	if len(label) > 140:
		frappe.throw(_("That name is too long. Use at most 140 letters."), frappe.ValidationError)
	rows = frappe.get_all(
		CATEGORY, filters={"is_group": 0}, fields=["name", "category_name", "enabled"], limit=0
	)
	same = sorted((row for row in rows if key(row.category_name) == key(label)), key=lambda row: -row.enabled)
	if same and not cint(same[0].enabled):
		frappe.throw(
			_("The category {0} is there and switched off. Tick Enabled on it if it is wanted again.").format(
				same[0].category_name
			),
			frappe.ValidationError,
		)
	if same:
		return {"value": same[0].name, "label": same[0].category_name, "added": False}
	doc = frappe.get_doc(
		{
			"doctype": CATEGORY,
			"category_code": _free_code(CATEGORY, _code(label, "category")),
			"category_name": label,
			"parent_pim_category": cstr(group) or None,
			"enabled": 1,
		}
	).insert()
	return {"value": doc.name, "label": doc.category_name, "added": True}


@frappe.whitelist(methods=["POST"])
def ask_manager(words, attribute=None, category=0):
	"""Ask the PIM Managers for a kind of product, a category or a choice of one detail that is missing.

	The page said "ask a PIM Manager" and left the person to find out who that is. The note goes under
	the bell of each of them, says in the person's words what is missing, and opens the place where it
	is added. Gives back whom it went to, so the page names them and claims nothing more."""
	from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification

	from cetech_pim.services.review_notices import MANAGER, users_with

	if not frappe.has_permission("PIM Product Model", "create"):
		frappe.throw(
			_("Your login may not add products. Ask a PIM Manager if it should."), frappe.PermissionError
		)
	words = " ".join(strip_html(cstr(words)).split())
	if not words:
		frappe.throw(_("Write what is missing. It is what the other person reads."), frappe.ValidationError)
	words = words[:140]
	me = frappe.utils.get_fullname()
	if attribute:
		label = frappe.db.get_value(ATTRIBUTE, cstr(attribute), "attribute_name")
		if not label:
			frappe.throw(_("This detail is not there any more. Reload the page."), frappe.ValidationError)
		subject = _("{0} asks for a choice of {1}: {2}").format(me, label, words)
		link = f"/desk/pim-attribute/{attribute}"
	elif cint(category):
		subject = _("{0} asks for a category in our shops: {1}").format(me, words)
		link = "/desk/pim-category"
	else:
		subject = _("{0} asks for a kind of product: {1}").format(me, words)
		link = "/desk/pim-product-family"
	users = [user for user in users_with(MANAGER) if user != frappe.session.user]
	if not users:
		frappe.throw(
			_("Nobody has the PIM Manager role yet. Ask a System Manager to give it to somebody."),
			frappe.ValidationError,
		)
	enqueue_create_notification(
		users,
		{"type": "Alert", "subject": subject, "from_user": frappe.session.user, "link": link},
	)
	return {"asked": [frappe.utils.get_fullname(user) for user in users]}
