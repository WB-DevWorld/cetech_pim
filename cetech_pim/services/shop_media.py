# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Which pictures, videos and documents of a product each shop shows (D42).

Frank, 23 Dec 2026: "it should be switch on and off per product per shop. some shops may need some
or all product images and video to use the same or to be different."

A product has one **shared set**: everything placed on it, without what is ticked **Only in Shops
That Choose It**. For each product and shop there are two choices, one for the pictures and one for
the videos and documents:

- **Shared**: the shared set.
- **Own Choice**: only what was chosen for this shop, in this shop's order. The first picture is
  its main one.
- **Kept in the Shop**: nothing is sent, and what the shop's own staff put there stays.

A product without a choice of its own follows the shop's usual, on PIM Sales Surface, which is
Shared until a PIM Manager changes it. A file is never copied: every shop points at the same one.

The choice is applied where the sealed copy of a listing is made (``publication/contract.py``), so
every shop follows it without a rule of its own. It is not part of an approval: the pictures were
approved with the product, and this only says which of them a shop shows. The sealed copy is out of
date after a change, and is prepared again as after any other.

The till and the internal catalogue have no choice: they show an ERPNext Item, which holds one picture.
"""

import hashlib

import frappe
from frappe import _
from frappe.utils import cint

from cetech_pim.services.media import OTHER_PICTURE_ROLE, PRIMARY_IMAGE_ROLE, product_is_open
from cetech_pim.services.version_pictures import shared_order
from cetech_pim.services.where_sold import IN_PERSON_KINDS

DOCTYPE = "PIM Shop Media"
CHOICE_ROW = "PIM Shop Media Choice"
PLACEMENT = "PIM Product Media"
PRODUCT = "PIM Product Model"
SURFACE = "PIM Sales Surface"

USUAL = "Shop's Usual"
SHARED = "Shared"
OWN = "Own Choice"
KEPT = "Kept in the Shop"
MODES = (USUAL, SHARED, OWN, KEPT)

# The two choices, and the usual each one falls back to.
PICTURES = "pictures"
OTHERS = "videos_and_documents"
USUAL_FIELD = {PICTURES: "usual_pictures", OTHERS: "usual_videos_and_documents"}

# How other apps read a choice (the sealed copy's ``media_choice`` and ``api.media_for_shop``).
WORDS = {SHARED: "shared", OWN: "own", KEPT: "kept"}

MANAGERS = frozenset({"PIM Manager", "System Manager"})
# A store app that leaves a shop's own pictures alone says so with this hook. One that does not
# would take an empty list to the shop and wipe what is there.
KEEPS_HOOK = "pim_shops_may_keep_media"
# Google shows only what the file gives it: there is nothing there to keep.
NOTHING_TO_KEEP = ("Product Feed",)
MOST_PRODUCTS = 500


def group_of(asset_kind):
	return PICTURES if asset_kind == "Image" else OTHERS


# ---------------------------------------------------------------- reading a choice


def choice_for(product_model, sales_surface):
	"""What this shop shows of this product: ``pictures`` and ``videos_and_documents`` as Shared,
	Own Choice or Kept in the Shop, and ``chosen``, the placements chosen for it in its order."""
	return _choice(
		_record(product_model, sales_surface),
		frappe.db.get_value(SURFACE, sales_surface, list(USUAL_FIELD.values()), as_dict=True),
	)


def _record(product_model, sales_surface):
	return frappe.db.get_value(
		DOCTYPE,
		{"product_model": product_model, "sales_surface": sales_surface},
		["name", PICTURES, OTHERS],
		as_dict=True,
	)


def _choice(record, usual):
	found = frappe._dict(chosen=[])
	for group, field in USUAL_FIELD.items():
		mode = (record or {}).get(group) or USUAL
		found[group] = ((usual or {}).get(field) or SHARED) if mode == USUAL else mode
	if record and OWN in (found[PICTURES], found[OTHERS]):
		found.chosen = frappe.get_all(
			CHOICE_ROW,
			filters={"parent": record.name, "parenttype": DOCTYPE},
			pluck="product_media",
			order_by="idx asc",
		)
	return found


def for_shop(placed, choice):
	"""The entries of a sealed copy this shop shows, and the words for its choice.

	``placed`` is ``[(placement, only_where_chosen, entry)]`` in the shared order. The words are None
	while everything is shared, so that a copy sealed before this choice came stays current.
	"""
	shown = []
	for group in (PICTURES, OTHERS):
		rows = [row for row in placed if group_of(row[2]["asset_kind"]) == group]
		if choice[group] == SHARED:
			shown += [
				entry
				for _name, only_where_chosen, entry in rows
				if not only_where_chosen or entry["media_role"] == PRIMARY_IMAGE_ROLE
			]
		elif choice[group] == OWN:
			by_name = {name: entry for name, _only, entry in rows}
			chosen = [by_name[name] for name in choice.chosen if name in by_name]
			for index, entry in enumerate(chosen):
				role = entry["media_role"]
				if group == PICTURES and index == 0:
					role = PRIMARY_IMAGE_ROLE
				elif role == PRIMARY_IMAGE_ROLE:
					role = OTHER_PICTURE_ROLE
				shown.append({**entry, "media_role": role, "sort_order": (index + 1) * 10})
	if choice[PICTURES] == SHARED and choice[OTHERS] == SHARED:
		return shown, None
	return shown, {group: WORDS[choice[group]] for group in (PICTURES, OTHERS)}


def media_for_shop(product_model, sales_surface):
	"""What one shop shows of an approved product, for other apps (``cetech_pim.api``).

	``{"pictures": "shared" | "own" | "kept", "videos_and_documents": the same, "media": [...]}``;
	``media`` has the entries of a sealed copy's ``media``. For a storefront that has no listing of
	its own. None while the product is not approved as it stands, or when the two do not exist.
	"""
	from cetech_pim.publication.contract import product_media

	if not frappe.db.get_value(PRODUCT, product_model, "approval_current"):
		return None
	if not frappe.db.exists(SURFACE, sales_surface):
		return None
	media, words = product_media(product_model, sales_surface)
	words = words or {group: WORDS[SHARED] for group in (PICTURES, OTHERS)}
	return {**words, "media": media}


def choice_problem(product_model, sales_surface):
	"""Why the listing cannot go to this shop as its pictures were chosen; None when it can."""
	choice = choice_for(product_model, sales_surface)
	if choice[PICTURES] != OWN or _usable_pictures(choice.chosen):
		return None
	return _(
		"The pictures chosen for {0} are no longer on the product. Choose others under Pictures in each shop, or use the shared ones."
	).format(frappe.db.get_value(SURFACE, sales_surface, "surface_name") or sales_surface)


def _usable_pictures(names):
	placed = frappe.get_all(
		PLACEMENT, filters={"name": ["in", names or [""]], "enabled": 1}, pluck="media_asset"
	)
	return bool(
		placed
		and frappe.db.exists("PIM Media Asset", {"name": ["in", placed], "asset_kind": "Image", "enabled": 1})
	)


# ---------------------------------------------------------------- the rules of the records


def choice_name(product_model, sales_surface):
	"""One record for each product and shop: the name says which, and there cannot be two."""
	name = f"{product_model}--{sales_surface}"
	if len(name) <= 140:
		return name
	return f"{name[:120]}-{hashlib.sha256(name.encode()).hexdigest()[:16]}"


def may_choose(product_model):
	"""A PIM Manager chooses at any stage; a PIM Editor while the product is open for work."""
	if frappe.session.user == "Administrator":
		return True
	roles = set(frappe.get_roles())
	return bool(roles & MANAGERS) or ("PIM Editor" in roles and product_is_open(product_model))


def check_may_choose(product_model):
	if may_choose(product_model):
		return
	if "PIM Editor" in frappe.get_roles():
		frappe.throw(
			_(
				"This product is no longer a draft, so only a PIM Manager can change which pictures a shop shows."
			),
			frappe.PermissionError,
		)
	frappe.throw(
		_("Your login may not change which pictures a shop shows. Ask a PIM Editor or a PIM Manager."),
		frappe.PermissionError,
	)


def may_keep(surface_kind):
	"""True when the installed store app leaves alone what a shop of this kind has."""
	return surface_kind not in NOTHING_TO_KEEP and bool(frappe.get_hooks(KEEPS_HOOK))


def _check_may_keep(surface_name, surface_kind):
	if surface_kind in NOTHING_TO_KEEP:
		frappe.throw(
			_("{0} shows only what it is given, so it has no pictures of its own to keep.").format(
				surface_name
			),
			frappe.ValidationError,
		)
	if not may_keep(surface_kind):
		frappe.throw(
			_(
				"Kept in the Shop cannot be chosen yet: the store app on this site would take away the pictures the shop has. It needs a newer version."
			),
			frappe.ValidationError,
		)


def validate_usual(doc):
	"""PIM Sales Surface: what its products follow when they have no choice of their own."""
	for field in USUAL_FIELD.values():
		doc.set(field, doc.get(field) or SHARED)
		if doc.get(field) not in (SHARED, KEPT):
			frappe.throw(_("Choose Shared or Kept in the Shop."), frappe.ValidationError)
		if doc.get(field) == KEPT and (doc.is_new() or doc.has_value_changed(field)):
			_check_may_keep(doc.surface_name, doc.surface_kind)


def validate_choice(doc):
	"""PIM Shop Media: known choices, only this product's own files, and a picture to show."""
	surface = frappe.db.get_value(SURFACE, doc.sales_surface, ["surface_name", "surface_kind"], as_dict=True)
	if not surface or not frappe.db.exists(PRODUCT, doc.product_model):
		frappe.throw(_("The product or the shop no longer exists."), frappe.ValidationError)
	if surface.surface_kind in IN_PERSON_KINDS:
		frappe.throw(
			_("{0} shows each ERPNext Item's one picture, so there is nothing to choose for it.").format(
				surface.surface_name
			),
			frappe.ValidationError,
		)
	before = doc.get_doc_before_save()
	for group in USUAL_FIELD:
		doc.set(group, doc.get(group) or USUAL)
		if doc.get(group) not in MODES:
			frappe.throw(_("This is not one of the choices."), frappe.ValidationError)
		if doc.get(group) == KEPT and (not before or before.get(group) != KEPT):
			_check_may_keep(surface.surface_name, surface.surface_kind)
	placed = _placements(doc.product_model)
	kept_rows, seen = [], set()
	for row in doc.chosen or []:
		if row.product_media in seen:
			continue
		seen.add(row.product_media)
		found = placed.get(row.product_media)
		if not found:
			if frappe.db.get_value(PLACEMENT, row.product_media, "product_model") == doc.product_model:
				# Taken off the product since it was chosen: it is taken off here too.
				continue
			frappe.throw(
				_("Row {0} is a picture of another product. Choose from this product's own.").format(row.idx),
				frappe.ValidationError,
			)
		kept_rows.append(found)
	for group in USUAL_FIELD:
		mine = [row for row in kept_rows if row.group == group]
		if doc.get(group) != OWN or mine:
			continue
		if not before or before.get(group) != OWN:
			# A choice starts from what the shop shows now, and is changed from there.
			kept_rows += [row for row in placed.values() if row.group == group and row.shared]
			mine = [row for row in kept_rows if row.group == group]
		if group == PICTURES and not mine:
			frappe.throw(
				_(
					"Choose at least one picture for {0}. To leave the shop's own pictures alone, choose Kept in the Shop."
				).format(surface.surface_name)
				if any(row.group == PICTURES for row in placed.values())
				else _("This product has no pictures yet. Add one first."),
				frappe.ValidationError,
			)
	doc.set("chosen", [])
	for row in kept_rows:
		doc.append(
			"chosen",
			{"product_media": row.name, "label": row.label, "media_kind": KIND_WORDS[row.asset_kind]},
		)


KIND_WORDS = {"Image": "Picture", "Video": "Video", "Document": "Document"}


def _placements(product_model):
	"""``{placement: row}`` for everything placed on the product and switched on, in the shared order."""
	rows = frappe.get_all(
		PLACEMENT,
		filters={"product_model": product_model, "enabled": 1},
		fields=["name", "media_asset", "media_role", "sort_order", "only_where_chosen"],
		order_by="sort_order asc, creation asc",
	)
	assets = {
		row.name: row
		for row in frappe.get_all(
			"PIM Media Asset",
			filters={"name": ["in", [row.media_asset for row in rows] or [""]], "enabled": 1},
			fields=["name", "asset_code", "asset_name", "asset_kind"],
		)
	}
	rows = [
		row.update(asset_code=assets[row.media_asset].asset_code) for row in rows if row.media_asset in assets
	]
	found = {}
	for row in sorted(rows, key=shared_order):
		asset = assets[row.media_asset]
		row.update(
			asset_kind=asset.asset_kind,
			group=group_of(asset.asset_kind),
			label=asset.asset_name or asset.name,
			shared=row.media_role == PRIMARY_IMAGE_ROLE or not cint(row.only_where_chosen),
		)
		found[row.name] = row
	return found


def forget_placement(product_media):
	"""A placement is being deleted: take it out of every shop's choice, or the delete is refused."""
	frappe.db.delete(CHOICE_ROW, {"product_media": product_media})


def forget_product(product_model):
	"""A product is being deleted, with the choices its shops had."""
	for name in frappe.get_all(DOCTYPE, filters={"product_model": product_model}, pluck="name"):
		doc = frappe.get_doc(DOCTYPE, name)
		doc.flags.with_its_product = True
		doc.delete(ignore_permissions=True, force=True)


# ---------------------------------------------------------------- the product page


def shops(product_model, pictures, documents):
	"""For the product page: the shared set, and every shop with its choice and what it shows."""
	if not frappe.has_permission(DOCTYPE, "read") or not frappe.has_permission(SURFACE, "read"):
		return None
	placed = _placements(product_model)
	files = []
	for row in [*pictures, *documents]:
		found = placed.get(row["product_media"])
		if not found:
			continue
		files.append(
			{
				"id": found.name,
				"group": found.group,
				"label": row.get("alt_text") or row["label"],
				"kind": row.get("kind") or "",
				"url": row["url"],
				"is_main": found.media_role == PRIMARY_IMAGE_ROLE,
				"shared": found.shared,
			}
		)
	records = {
		row.sales_surface: row
		for row in frappe.get_all(
			DOCTYPE,
			filters={"product_model": product_model},
			fields=["name", "sales_surface", PICTURES, OTHERS],
		)
	}
	sold = set(
		frappe.get_all(
			"PIM Listing", filters={"product_model": product_model, "enabled": 1}, pluck="sales_surface"
		)
	)
	rows = []
	for surface in frappe.get_all(
		SURFACE,
		filters={"enabled": 1, "surface_kind": ["not in", IN_PERSON_KINDS]},
		fields=["name", "surface_name", "surface_kind", *USUAL_FIELD.values()],
		order_by="surface_name asc",
	):
		record = records.get(surface.name)
		choice = _choice(record, surface)
		shown = {}
		for group in USUAL_FIELD:
			mine = [file for file in files if file["group"] == group]
			if choice[group] == OWN:
				ids = {file["id"] for file in mine}
				shown[group] = [name for name in choice.chosen if name in ids]
			else:
				shown[group] = (
					[file["id"] for file in mine if file["shared"]] if choice[group] == SHARED else []
				)
		rows.append(
			{
				"surface": surface.name,
				"label": surface.surface_name,
				"sold": surface.name in sold,
				"may_keep": may_keep(surface.surface_kind),
				"picked": {group: (record or {}).get(group) or USUAL for group in USUAL_FIELD},
				"usual": {group: surface.get(field) or SHARED for group, field in USUAL_FIELD.items()},
				"now": {group: choice[group] for group in USUAL_FIELD},
				"shown": shown,
			}
		)
	# The places it is sold come first: those are the ones that matter today.
	rows.sort(key=lambda row: not row["sold"])
	return {
		"files": files,
		"rows": rows,
		"can_choose": may_choose(product_model) and bool(frappe.has_permission(DOCTYPE, "write")),
		"can_share": bool(frappe.has_permission(PLACEMENT, "write")) and product_is_open(product_model),
	}


def _record_for(product_model, sales_surface):
	name = frappe.db.get_value(
		DOCTYPE, {"product_model": product_model, "sales_surface": sales_surface}, "name"
	)
	if name:
		return frappe.get_doc(DOCTYPE, name, for_update=True)
	return frappe.get_doc(
		{"doctype": DOCTYPE, "product_model": product_model, "sales_surface": sales_surface}
	)


@frappe.whitelist(methods=["POST"])
def choose(name, surface, pictures=None, videos_and_documents=None, chosen=None):
	"""Change what one shop shows of one product, and give the page back as it now stands.

	``chosen`` is the whole list of placements for the shop, in its order; left out, it stays."""
	from cetech_pim.services.simple import product

	frappe.get_doc(PRODUCT, name).check_permission("read")
	doc = _record_for(name, surface)
	for group, mode in ((PICTURES, pictures), (OTHERS, videos_and_documents)):
		if mode:
			doc.set(group, mode)
	if chosen is not None:
		doc.set("chosen", [{"product_media": placement} for placement in frappe.parse_json(chosen) or []])
	doc.save()
	return product(name)


@frappe.whitelist(methods=["POST"])
def set_shared(product_media, shared):
	"""Put a picture, video or document in the shared set, or keep it for the shops that choose it."""
	from cetech_pim.services.media import hold_product
	from cetech_pim.services.simple import product

	doc = frappe.get_doc(PLACEMENT, product_media)
	doc.check_permission("write")
	hold_product(doc.product_model)
	doc.only_where_chosen = 0 if cint(shared) else 1
	doc.save()
	return product(doc.product_model)


@frappe.whitelist()
def shops_to_choose():
	"""The shops, for the product list's Actions menu."""
	frappe.has_permission(DOCTYPE, "read", throw=True)
	return [
		{"value": row.name, "label": row.surface_name, "may_keep": may_keep(row.surface_kind)}
		for row in frappe.get_all(
			SURFACE,
			filters={"enabled": 1, "surface_kind": ["not in", IN_PERSON_KINDS]},
			fields=["name", "surface_name", "surface_kind"],
			order_by="surface_name asc",
		)
	]


@frappe.whitelist(methods=["POST"])
def choose_for_products(products, surface, pictures=None, videos_and_documents=None):
	"""The same choice for one shop on many products. Returns how many changed, and what was refused."""
	names = list(dict.fromkeys(frappe.parse_json(products) or []))
	if not names or not (pictures or videos_and_documents):
		frappe.throw(_("Tick the products, and choose what the shop shows."), frappe.ValidationError)
	if len(names) > MOST_PRODUCTS:
		frappe.throw(
			_("That is {0} products. Choose at most {1} at a time.").format(len(names), MOST_PRODUCTS),
			frappe.ValidationError,
		)
	if OWN in (pictures, videos_and_documents):
		frappe.throw(
			_("An own choice is made on each product's page, with its pictures in view."),
			frappe.ValidationError,
		)
	changed, refused = 0, []
	for index, name in enumerate(names):
		point = f"pim_shop_media_{index}"
		frappe.db.savepoint(point)
		try:
			frappe.get_doc(PRODUCT, name).check_permission("read")
			doc = _record_for(name, surface)
			for group, mode in ((PICTURES, pictures), (OTHERS, videos_and_documents)):
				if mode:
					doc.set(group, mode)
			doc.save()
			changed += 1
		except (frappe.ValidationError, frappe.PermissionError, frappe.DoesNotExistError) as exc:
			frappe.db.rollback(save_point=point)
			frappe.clear_messages()
			refused.append(
				{
					"product": frappe.db.get_value(PRODUCT, name, "product_name") or name,
					"reason": " ".join(frappe.utils.strip_html(str(exc)).split()),
				}
			)
	return {"changed": changed, "refused": refused}
