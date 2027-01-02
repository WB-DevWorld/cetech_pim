# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""What the simple product pages ask for and do (page ``pim-home``; D36, Frank, 22 Dec 2026).

The PIM keeps a product as several records: the product, its text, its pictures, one record for
each item, one for each way an item is sold and one for each place it is listed. That is right for
the data and hard on the person, who thinks of one thing: the product. These functions let staff
work on that one thing. Each reads or writes the ordinary records, with the services the full forms
use, under the signed-in person's own permissions and with every rule those forms apply. Nothing
here decides who may do what, and nothing here lifts a check.

What one press does:

- `send_for_check`: Begin Enrichment and Submit for Review, on the product and then on its listings.
- `pass_product`: the steps forward the person may take (Mark Reviewed, Approve), product first.
  Approving also makes it ready for the shops, unless PIM Settings keeps that apart (D65).
- `send_back`: Request Changes on the product and on its listings, with one reason.
- `make_changes`: Reopen on the product, and on listings whose own approval is out of date.

Stop selling this and its undo are in `services/stop_selling.py` (D64).

Nothing here writes an ERPNext Item, a price or stock. An Item for a version is made, where PIM
Settings allows it, by `services/items.py`, as on the SKU form, and so is the row of units for a
pack (D77). Prices on the page are read and
saved by the pricing module, which this module does not import.
"""

import re
from html import unescape

import frappe
from frappe import _, _lt
from frappe.model.workflow import apply_workflow, get_transitions
from frappe.utils import cint, cstr, escape_html, sanitize_html, strip_html

from cetech_pim.services import (
	asked_for,
	batches,
	bulk_items,
	check_in,
	clashes,
	details_done,
	goes_with,
	google_chooser,
	kind_setup,
	local_text,
	not_taken,
	page_script,
	picture_copies,
	places,
	product_path,
	ready_for_shops,
	refined_pictures,
	review_notices,
	stop_selling,
	twins,
	unit_pictures,
	value_source,
)
from cetech_pim.services.attributes import (
	allowed_units,
	choice_named,
	format_measurement,
	format_number,
	never_answered,
)
from cetech_pim.services.check_in_measures import product_barcode
from cetech_pim.services.description_html import advice, as_paragraphs, limits, words_of
from cetech_pim.services.in_shops import in_shops
from cetech_pim.services.item_cost_centre import CHOICE as SHOP_CHOICE
from cetech_pim.services.item_cost_centre import why_not_a_shop
from cetech_pim.services.items import (
	create_sku_with_item,
	may_make_items,
	owner_for,
	read_item_making,
	tell_units,
)
from cetech_pim.services.items import for_page as item_units
from cetech_pim.services.items import settings as item_settings
from cetech_pim.services.locales import primary_locale
from cetech_pim.services.media import PRIMARY_IMAGE_ROLE, product_documents, product_pictures
from cetech_pim.services.number_reader import read_detail, read_number
from cetech_pim.services.offers import SOLD_TO
from cetech_pim.services.offers import sold_to as offer_sold_to
from cetech_pim.services.product_kinds import FURTHER_DETAILS, OTHER
from cetech_pim.services.read_once import one_reading
from cetech_pim.services.same_moment import done_afresh
from cetech_pim.services.shop_media import shops
from cetech_pim.services.variants import product_variant_dimensions
from cetech_pim.services.version_pictures import choices as picture_versions
from cetech_pim.services.version_pictures import marks_on

PRODUCT = "PIM Product Model"
LISTING = "PIM Listing"
CONTENT = "PIM Localized Content"
OTHER_PICTURE_ROLE = "alternate_image"
FORWARD = ("Mark Reviewed", "Approve")
ROWS_ON_HOME = 6
ROWS_IN_LIST = 24
# One group of My Work read in full. Nobody works through more in one go, and the count says the rest.
MOST_IN_GROUP = 480
# How many products that stood after the one just sent are looked at for the next one.
MOST_FOLLOWING = 40
CHOICES_SHOWN = 30
# Shops read before the goods' own are put first and those that would be refused are left out.
SHOPS_READ = 200
MAX_VERSIONS_SHOWN = 200
# The product's own boxes the page may change, one at a time, as they are left.
PRODUCT_BOXES = (
	"product_name",
	"product_family",
	"brand",
	"primary_category",
	"manufacturer_model",
	"no_manufacturer_model",
	"owning_business",
	"shop_cost_centre",
)
TEXT_BOXES = ("title", "short_description", "long_description", "seo_title", "meta_description")
# What the text editors send. The server tidies it (services/description_html.py).
FORMATTED_BOXES = {"short_html": "short_description_html", "long_html": "long_description"}
# Kinds of value the page has a box for. Any other kind is entered on the full form.
BOX_KINDS = (
	"Text",
	"Long Text",
	"Integer",
	"Decimal",
	"Boolean",
	"Date",
	"Select",
	"Multi Select",
	"Measurement",
	"URL",
)
# Tags a plain text box can hold without losing anything the shopper sees.
PLAIN_TAGS = frozenset({"p", "br", "div", "span"})
ROW_ERRORS = (
	frappe.ValidationError,
	frappe.DuplicateEntryError,
	frappe.DoesNotExistError,
	frappe.PermissionError,
)


# ---------------------------------------------------------------- the staff home


@frappe.whitelist()
def home():
	"""The person's own work, in the order to do it, and what they may start."""
	_require_reader()
	groups = [make(ROWS_ON_HOME) for make in _groups_of_mine().values()]
	counts = {
		"drafts": _how_many("Draft", "Enrichment"),
		"waiting": _how_many("Ready for Review", "Reviewed"),
		"approved": _how_many("Approved"),
	}
	return {
		# The mark of the page's script now: a browser that runs an older one loads it afresh.
		"page_mark": page_script.mark(),
		"first_name": frappe.db.get_value("User", frappe.session.user, "first_name") or "",
		"can_add": _can_add(),
		"photos": check_in.waiting(ROWS_ON_HOME),
		"photos_count": check_in.how_many_wait(),
		"checks": bool(_roles() & {"PIM Reviewer", "PIM Manager", "System Manager"}),
		"groups": [group for group in groups if group and group["count"]],
		"counts": counts,
	}


def _how_many(*states):
	"""The products in these states that this person's list shows: a login that is limited to some
	companies reads only their products, so the number beside a list is counted with the same limits."""
	found = frappe.get_list(
		PRODUCT,
		filters={"editorial_state": ["in", states]},
		fields=[{"COUNT": "*", "as": "found"}],
		limit=0,
	)
	return cint(found[0].found) if found else 0


@frappe.whitelist()
def group(key, most=0):
	"""One group of My Work with every row in reach: the first ``most``, and one page more to read on.

	My Work shows the first six of each. Without this the seventh product sent back to somebody was
	found only by looking through all products. A group that is empty by now, or is not this
	person's, answers with no rows, and the page says so.
	"""
	_require_reader()
	key = cstr(key)
	most = min(max(cint(most), ROWS_IN_LIST), MOST_IN_GROUP)
	if key == "photos":
		found = {
			"title": _("Photos waiting to become products"),
			"count": check_in.how_many_wait(),
			"rows": check_in.waiting(most),
		}
	else:
		make = _groups_of_mine().get(key)
		found = make and make(most)
	return {"key": key, "title": "", "count": 0, "rows": []} | (found or {}) | {"step": ROWS_IN_LIST}


def _groups_of_mine():
	"""The groups of My Work that this person may have, in the order to do them: key to a function
	that gives the group with its first ``most`` rows, or None."""
	user = frappe.session.user
	roles = _roles()
	edits = bool(roles & {"PIM Editor", "System Manager"}) and _can_add()
	checks = bool(roles & {"PIM Reviewer", "System Manager"})
	manages = bool(roles & {"PIM Manager", "System Manager"})
	broad = {"google_category_state": "Proposed", "google_category_fit": "Broader"}

	def of(title, filters, or_filters=None, order_by="modified desc"):
		return lambda most: _group(title, filters, or_filters, order_by, most)

	groups = {"given": lambda most: _given_to_me(user, most)}
	if edits:
		groups["sent_back"] = of(
			_("Sent back to you"),
			{"editorial_state": "Enrichment", "changes_requested_by": ["is", "set"]},
			or_filters={"owner": user, "submitted_by": user},
		)
	# What customers wait for comes before what was begun and nobody waits for (D81).
	if _can_add():
		groups["asked_for"] = asked_for.group
	if edits:
		groups["mine"] = of(
			_("Finish what you started"),
			{
				"editorial_state": ["in", ["Draft", "Enrichment"]],
				"changes_requested_by": ["is", "not set"],
				"owner": user,
			},
		)
	# Whoever has waited longest for somebody else stands first, as `_next_waiting` goes on.
	if checks:
		groups["check"] = of(
			_("Waiting for you to check"),
			{"editorial_state": "Ready for Review"},
			order_by="submitted_on asc",
		)
	if manages:
		groups["approve"] = of(
			_("Waiting for you to approve"), {"editorial_state": "Reviewed"}, order_by="submitted_on asc"
		)
		groups["not_taken"] = _not_taken_by_a_shop
		groups["changed"] = of(
			_("Changed after approval"), {"editorial_state": "Approved", "approval_current": 0}
		)
		# Only decided on in the list of its own, with the reasons.
		groups["google"] = lambda most: (
			_group(_("Google categories for you to decide"), broad, most=most) | {"opens": "google"}
		)
	if edits:
		groups["google_back"] = of(
			_("Choose another Google category"),
			{"google_category_state": "Sent back", "google_category_proposed_by": user},
		)
	# Pictures the AI refined for this person (D78): each opens at the product's pictures.
	groups["refined"] = lambda most: _group_at_part(
		"pictures", _("Refined pictures for you to look at"), refined_pictures.waiting_for_me(), most
	)
	groups["local"] = lambda most: _local_texts_group(most)
	groups["local_phrases"] = lambda most: _local_texts_group(
		most,
		_("Your words with fewer than {0} search phrases").format(local_text.FEWEST_PHRASES),
		local_text.few_phrases_for_me,
	)
	# Each opens at its words, where the shops are named.
	groups["local_shared"] = lambda most: _group_at_part(
		"words", _("Products in shops without words of their own"), local_text.products_sharing_words(), most
	)
	return {key: _with_key(key, make) for key, make in groups.items()}


def _with_key(key, make):
	def group(most):
		found = make(most)
		return found and {"key": key} | found

	return group


def _given_to_me(user, most):
	given = frappe.get_all(
		"ToDo",
		filters={"reference_type": PRODUCT, "allocated_to": user, "status": "Open"},
		pluck="reference_name",
	)
	if not given:
		return None
	return _group(
		_("Given to you"), {"name": ["in", given], "editorial_state": ["!=", "Approved"]}, most=most
	)


def _not_taken_by_a_shop(most):
	"""Approved, and a shop has not got it: customers there read what it had before."""
	stopped = not_taken.products()
	if not stopped:
		return None
	group = _group(
		_("These did not reach a shop, or may not have"), {"name": ["in", list(stopped)]}, most=most
	)
	return group | {"rows": [row | {"not_taken": stopped[row["name"]]} for row in group["rows"]]}


def _group_at_part(part, title, names, most):
	"""Products named one by one, whose rows open at one part of the product."""
	if not names:
		return None
	group = _group(title, {"name": ["in", names]}, most=most)
	return group | {"rows": [row | _opens_at(part, row) for row in group["rows"]]}


def _opens_at(part, row):
	"""A row that opens at one part of its product: in steps it names the step of that part."""
	return {"part": part, "step": row["step"] and product_path.for_key(part)}


def _group(title, filters, or_filters=None, order_by="modified desc", most=ROWS_ON_HOME):
	rows = frappe.get_list(
		PRODUCT,
		filters=filters,
		or_filters=or_filters,
		fields=ROW_FIELDS,
		order_by=order_by,
		limit=most + 1,
	)
	count = len(rows)
	if count > most:
		count = len(frappe.get_list(PRODUCT, filters=filters, or_filters=or_filters, pluck="name"))
	return {"title": title, "count": count, "rows": _product_rows(rows[:most])}


def _local_texts_group(most, title=None, found=None):
	"""Texts for a place or a shop that wait for this person (D37), each on its product's own page.

	``found`` gives other texts in the same way, such as the ones advice is given on (D74).
	"""
	rows, count = (found or local_text.waiting_for_me)(most)
	products = {
		row["name"]: row
		for row in _product_rows(
			frappe.get_list(
				PRODUCT,
				filters={"name": ["in", [row.product_model for row in rows] or [""]]},
				fields=ROW_FIELDS,
			)
		)
	}
	labels = {row.name: row.label for row in places.enabled_places()}
	shops = local_text._shops() if any(row.sales_surface for row in rows) else {}
	return {
		"title": title or _("Words for a place, waiting for you"),
		"count": count,
		"rows": [
			{
				**products[row.product_model],
				"brand": ", ".join(
					part
					for part in (labels.get(row.place, _("Everywhere")), shops.get(row.sales_surface))
					if part
				),
				"kind": places.language_name(row.locale),
				"stage": local_text._stage(row.check_state),
				"left": 0,
				# These words are written and checked in Step 3, wherever the product itself stands.
				"step": products[row.product_model]["step"] and product_path.for_key("words"),
				"words_for": {
					"place": row.place or "",
					"shop": row.sales_surface or "",
					"locale": row.locale,
				},
			}
			for row in rows
			if row.product_model in products
		],
	}


ROW_FIELDS = (
	"name",
	"product_name",
	"brand",
	"product_family",
	"editorial_state",
	"approval_current",
	"changes_requested_by",
	"approved_on",
	"submitted_on",
	"blocking_quality_issue_count",
	"modified",
	# The stage of the page a product has reached (D81).
	"path_step",
	"details_done_on",
	"submitted_by",
	# The step a product was sent back about, where that was said.
	"changes_requested_step",
)


def _product_rows(rows):
	"""Rows as the page shows them: a picture, the name, the stage in plain words, what is left."""
	names = [row.name for row in rows]
	pictures = _main_pictures(names)
	families = _titles("PIM Product Family", "family_name", {row.product_family for row in rows})
	staged = product_path.switched_on()
	photos = _wait_for_photos(rows, pictures) if staged else ()
	return [
		{
			"name": row.name,
			"product_name": row.product_name,
			"brand": row.brand or "",
			"kind": families.get(row.product_family, ""),
			"picture": pictures.get(row.name, ""),
			"stage": stage_of(row),
			"left": cint(row.blocking_quality_issue_count) if _is_open(row.editorial_state) else 0,
			# Which stage of its page it has reached; None while the old page is switched on.
			"step": (product_path.for_key("source") if row.name in photos else product_path.for_row(row))
			if staged
			else None,
			"reopened": product_path.reopened(row),
		}
		for row in rows
	]


def _wait_for_photos(rows, pictures):
	"""The open products whose goods have come for customers who asked, and that have no picture: the
	photos come first, whatever step was reached while the goods were on their way. The page itself
	opens there too (`askedForPhotos`); the address of a row names the step, so the row has to know."""
	names = [
		row.name
		for row in rows
		if _is_open(row.editorial_state) and row.name not in pictures and not product_path.about(row)
	]
	here = asked_for.goods_here(names)
	return here and here - _with_a_picture(here)


def _with_a_picture(names):
	"""Those of these products that have any picture, not only a main one."""
	placed = frappe.get_all(
		"PIM Product Media",
		filters={"product_model": ["in", sorted(names)], "enabled": 1},
		fields=["product_model", "media_asset"],
	)
	images = set(
		frappe.get_all(
			"PIM Media Asset",
			filters={"name": ["in", [row.media_asset for row in placed] or [""]], "asset_kind": "Image"},
			pluck="name",
		)
	)
	return {row.product_model for row in placed if row.media_asset in images}


def _main_pictures(names):
	if not names or not frappe.has_permission("PIM Product Media", "read"):
		return {}
	placed = frappe.get_all(
		"PIM Product Media",
		filters={"product_model": ["in", names], "media_role": PRIMARY_IMAGE_ROLE, "enabled": 1},
		fields=["product_model", "media_asset"],
	)
	assets = {
		row.name: row.file_url or row.external_url
		for row in frappe.get_all(
			"PIM Media Asset",
			filters={"name": ["in", [row.media_asset for row in placed] or [""]], "enabled": 1},
			fields=["name", "file_url", "external_url"],
		)
	}
	return {row.product_model: assets.get(row.media_asset) or "" for row in placed}


def _titles(doctype, field, names):
	names = [name for name in names if name]
	if not names:
		return {}
	return {
		row.name: row.get(field) or row.name
		for row in frappe.get_all(doctype, filters={"name": ["in", names]}, fields=["name", field])
	}


def stage_of(row):
	"""Where a product stands, in the words the page uses. One word for one thing."""
	state = row.get("editorial_state") or "Draft"
	if state == "Enrichment" and row.get("changes_requested_by"):
		return {"key": "sent_back", "label": _("Sent back"), "tone": "orange"}
	if _is_open(state):
		return {"key": "draft", "label": _("Draft"), "tone": "gray"}
	if state == "Ready for Review":
		return {"key": "check", "label": _("Being checked"), "tone": "blue"}
	if state == "Reviewed":
		return {"key": "approve", "label": _("Waiting for approval"), "tone": "blue"}
	if not cint(row.get("approval_current")):
		return {"key": "changed", "label": _("Changed after approval"), "tone": "orange"}
	return {"key": "approved", "label": _("Approved"), "tone": "green"}


# The stages a person can filter the product list by.
STAGE_FILTERS = {
	"draft": {"editorial_state": ["in", ["Draft", "Enrichment"]]},
	"waiting": {"editorial_state": ["in", ["Ready for Review", "Reviewed"]]},
	"approved": {"editorial_state": "Approved"},
}


@frappe.whitelist()
def products(search=None, stage=None, start=0):
	"""The product list: found by name, brand, maker's model or an item's code."""
	_require_reader()
	text = cstr(search).strip()[:140]
	filters = dict(STAGE_FILTERS.get(cstr(stage), {}))
	or_filters = None
	if text:
		like = f"%{text}%"
		or_filters = [
			[PRODUCT, "product_name", "like", like],
			[PRODUCT, "brand", "like", like],
			[PRODUCT, "manufacturer_model", "like", like],
		]
		by_code = frappe.get_list(
			"PIM SKU",
			or_filters=[["sku_code", "like", like], ["erp_item", "like", like]],
			pluck="product_model",
			limit=50,
		)
		if by_code:
			or_filters.append([PRODUCT, "name", "in", by_code])
	rows = frappe.get_list(
		PRODUCT,
		filters=filters,
		or_filters=or_filters,
		fields=ROW_FIELDS,
		order_by="modified desc",
		start=max(cint(start), 0),
		limit=ROWS_IN_LIST + 1,
	)
	return {"rows": _product_rows(rows[:ROWS_IN_LIST]), "more": len(rows) > ROWS_IN_LIST}


# ---------------------------------------------------------------- choices for the boxes


@frappe.whitelist()
def choices(kind, search=None, attribute=None, product=None, version=None):
	"""What a pick box offers, as ``[{"value", "label", "hint"}]``. Read with the person's own rights.

	``product`` is the product the box is on: its shops come first in the list of shops, and the
	stock items that carry its name come first in the list of stock items, those that name the
	``version`` in front of them all.
	"""
	_require_reader()
	text = cstr(search).strip()[:140]
	like = f"%{text}%"
	if kind == "family":
		rows = frappe.get_list(
			"PIM Product Family",
			filters={"enabled": 1, **({"family_name": ["like", like]} if text else {})},
			fields=["name", "family_name", "description"],
			order_by="family_name asc",
			limit=200,
		)
		return [_choice(row.name, row.family_name, row.description) for row in rows]
	if kind == "category":
		rows = frappe.get_list(
			"PIM Category",
			filters={"enabled": 1, "is_group": 0, **({"category_name": ["like", like]} if text else {})},
			fields=["name", "category_name", "parent_pim_category"],
			order_by="category_name asc",
			limit=CHOICES_SHOWN,
		)
		parents = _titles("PIM Category", "category_name", {row.parent_pim_category for row in rows})
		return [_choice(row.name, row.category_name, parents.get(row.parent_pim_category)) for row in rows]
	if kind == "brand":
		return [
			_choice(name, name)
			for name in frappe.get_list(
				"Brand",
				filters={"name": ["like", like]} if text else {},
				pluck="name",
				order_by="name asc",
				limit=CHOICES_SHOWN,
			)
		]
	if kind == "item":
		from cetech_pim.services.sku import item_link_query

		free, taken = [], []
		# Most items end up in a product, so the free ones may lie well down the list.
		for start in range(0, 2000, 200):
			rows = item_link_query("Item", text, "name", start, 200, {})
			codes = [row[0] for row in rows] or [""]
			used = set(
				frappe.get_all("PIM SKU", filters={"erp_item": ["in", codes], "enabled": 1}, pluck="erp_item")
			)
			for code, name in rows:
				(taken if code in used else free).append((code, name))
			if len(rows) < 200 or len(free) >= CHOICES_SHOWN:
				break
		if not text:
			likely = _items_of_its_name(product, version)
			free = likely + [row for row in free if row not in likely]
		choices = [_choice(code, name or code, code) | {"disabled": False} for code, name in free]
		if text:
			# Someone looking for one item is told why it cannot be chosen.
			note = _("Already used by another product")
			choices += [_choice(code, name or code, note) | {"disabled": True} for code, name in taken]
		return choices[:CHOICES_SHOWN]
	if kind == "shop":
		return _shop_choices(like if text else None, product)
	if kind == "unit":
		from cetech_pim.services.attributes import unit_query

		rows = unit_query("UOM", text, "name", 0, CHOICES_SHOWN, {"attribute": attribute})
		return [_choice(row[0], row[0]) for row in rows]
	if kind == "product":
		rows = frappe.get_list(
			PRODUCT,
			filters={"enabled": 1, "lifecycle_status": ["not in", goes_with.RETIRED]},
			or_filters=[["product_name", "like", like], ["brand", "like", like]] if text else None,
			fields=["name", "product_name", "brand"],
			order_by="product_name asc",
			limit=CHOICES_SHOWN,
		)
		return [_choice(row.name, row.product_name, row.brand) for row in rows]
	frappe.throw(_("There is nothing to choose from here. Reload the page."), frappe.ValidationError)


def _items_of_its_name(product, version=None):
	"""The free stock items whose name holds every word of the product's name, as (code, name).

	ERPNext holds thousands of Items; whoever opens the list for a product looks for these. They
	are only shown first: a person still chooses.
	"""
	from cetech_pim.services.search_phrases import words_of as words_to_compare

	if not product or not frappe.has_permission(PRODUCT, "read", product):
		return []
	words = sorted(words_to_compare(frappe.db.get_value(PRODUCT, product, "product_name")))[:10]
	if not words:
		return []
	Item, Sku = frappe.qb.DocType("Item"), frappe.qb.DocType("PIM SKU")
	query = (
		frappe.qb.from_(Item)
		.left_join(Sku)
		.on((Sku.erp_item == Item.name) & (Sku.enabled == 1))
		.select(Item.name, Item.item_name)
		.where((Item.has_variants == 0) & Sku.name.isnull())
		.orderby(Item.item_name, Item.name)
		.limit(CHOICES_SHOWN)
	)
	for word in words:
		query = query.where(Item.item_name.like(f"%{word}%"))
	asked = words_to_compare(version)
	return sorted(
		((code, name) for code, name in query.run()), key=lambda row: -len(asked & words_to_compare(row[1]))
	)


def _shop_choices(like, product=None):
	"""The shops and businesses an Item can go under, each with its business; the goods' own first.

	Two businesses may each have a shop of the same name, so the business is always said. A cost
	centre that would be refused on the save (`item_cost_centre.why_not_a_shop`) is not offered.
	"""
	rows = frappe.get_list(
		"Cost Center",
		filters={"is_group": 0, "disabled": 0, **({"cost_center_name": ["like", like]} if like else {})},
		fields=["name", "cost_center_name"],
		order_by="cost_center_name asc",
		limit=SHOPS_READ,
	)
	company = dict(
		frappe.get_all(
			"Cost Center",
			filters={"name": ["in", [row.name for row in rows] or [""]]},
			fields=["name", "company"],
			as_list=True,
		)
	)
	owner = None
	if product:
		frappe.get_doc(PRODUCT, product).check_permission("read")
		owner = owner_for(product)
	rows = [row for row in rows if not why_not_a_shop(row.name)]
	rows.sort(key=lambda row: company.get(row.name) != owner)
	return [_choice(row.name, row.cost_center_name, company.get(row.name)) for row in rows[:CHOICES_SHOWN]]


def _chosen_shop(doc):
	"""The shop the product names for its new Items, and the goods' owner where that is another business."""
	centre = doc.get(SHOP_CHOICE)
	found = centre and frappe.db.get_value(
		"Cost Center", centre, ["cost_center_name", "company"], as_dict=True
	)
	if not found:
		return None
	owner = owner_for(doc.name)
	return {
		"value": centre,
		"label": f"{found.cost_center_name} ({found.company})",
		"business": found.company,
		"goods_of": owner if owner and owner != found.company else "",
	}


def _choice(value, label, hint=None):
	return {"value": value, "label": label or value, "hint": strip_html(cstr(hint))[:120]}


# ---------------------------------------------------------------- adding a product


@frappe.whitelist(methods=["POST"])
@done_afresh
def add_product(
	product_name,
	product_family,
	different=None,
	brand=None,
	manufacturer_model=None,
	barcode=None,
	asked=None,
):
	"""Start a product from the two things that cannot be guessed. Everything else can wait.

	The shop title starts as the name. The page then offers a category (`category_idea`).

	Before it is made, the PIM looks for the same product under another spelling or in another kind
	(`services/twins.py`, D73). ``brand``, ``manufacturer_model`` and ``barcode`` are what a caller
	already knows of the goods: they widen the look, and the first two go on the new product. When
	something is found, nothing is made and the answer is ``{"name": None, "twins": [...]}``. The
	page shows them and sends ``different`` once the person has said that theirs is a different
	product. With nothing found, the answer is what it always was.

	``asked`` is the key of what customers asked for (`services/asked_for.py`): the store app is told
	which product it is. The goods are not here yet, so the product stands at Step 2, and the answer
	also has ``told`` (whether the store app took it) and ``route`` (where the page goes on).
	"""
	name = " ".join(cstr(product_name).split())
	if not name:
		frappe.throw(_("Write the product's name first."), frappe.ValidationError)
	if not product_family or not frappe.db.exists("PIM Product Family", product_family):
		frappe.throw(_("Choose what kind of product it is."), frappe.ValidationError)
	if not _can_add():
		frappe.throw(
			_("Your login may not add products. Ask a PIM Manager if it should."), frappe.PermissionError
		)
	if not cint(different):
		found = twins.twins(name, brand, manufacturer_model, barcode)
		if found:
			return {"name": None, "twins": found}
	boxes = {"brand": brand, "manufacturer_model": manufacturer_model}
	boxes = {box: cstr(value).strip() for box, value in boxes.items() if cstr(value).strip()}
	made = {"name": start_product(name, product_family, **boxes)}
	if cstr(asked).strip():
		product_path.at_least(made["name"], "general")
		made |= {"told": asked_for.started(made["name"], asked), "route": asked_for.way_to(made["name"])}
	return made


def start_product(name, product_family, **boxes):
	"""A draft product with its text begun. ``boxes`` are more of the product's own fields.

	The caller has checked the name, the kind and the person's right to add.
	"""
	doc = frappe.get_doc(
		{
			"doctype": PRODUCT,
			"product_name": name,
			"product_family": product_family,
			**boxes,
		}
	).insert()
	frappe.get_doc(
		{"doctype": CONTENT, "product_model": doc.name, "locale": primary_locale(), "title": name}
	).insert()
	return doc.name


def category_idea(doc):
	"""A category to offer while the product has none: ``{"value", "label", "why"}`` or None (D62).

	It used to be filled in without a word, so staff thought ERPNext's own category was changed, and
	one wrong product led the next astray. Now a person accepts it.
	"""
	if doc.primary_category:
		return None
	groups = frappe.db.sql(
		"""select distinct item.item_group from `tabPIM SKU` sku
		inner join `tabItem` item on item.name = sku.erp_item
		where sku.product_model = %s and sku.enabled = 1""",
		doc.name,
		pluck=True,
	)
	if len(groups) == 1:
		same = frappe.get_all(
			"PIM Category",
			filters={"category_name": groups[0], "enabled": 1, "is_group": 0},
			pluck="name",
			limit=2,
		)
		if len(same) == 1:
			return {
				"value": same[0],
				"label": groups[0],
				"why": _("ERPNext has it in the item group {0}.").format(groups[0]),
			}
	usual = usual_category(doc.product_family, doc.product_name)
	if not usual:
		return None
	return {
		"value": usual,
		"label": _title("PIM Category", "category_name", usual),
		"why": _("The product's name says so, and approved products of this kind are there."),
	}


def usual_category(product_family, product_name):
	"""The category most approved products of this family are in, of those whose own name shares a word
	with the product's name and that can still be given; else None.

	A kind holds many sorts of goods: "Pots, plates and kitchen tools" offered Stock Pots for a
	drinking bottle, on the step's main button.
	"""
	rows = frappe.get_all(
		PRODUCT,
		filters={
			"product_family": product_family,
			"primary_category": ["is", "set"],
			"editorial_state": "Approved",
		},
		fields=["primary_category"],
		order_by="modified desc",
		limit=200,
	)
	count = {}
	for row in rows:
		count[row.primary_category] = count.get(row.primary_category, 0) + 1
	names = {
		row.name: row.category_name
		for row in frappe.get_all(
			"PIM Category",
			filters={"name": ["in", list(count) or [""]], "enabled": 1, "is_group": 0},
			fields=["name", "category_name"],
		)
	}
	for category in sorted(names, key=count.get, reverse=True):
		if google_chooser.shares_a_word(product_name, names[category]):
			return category
	return None


# ---------------------------------------------------------------- one product


@frappe.whitelist()
def product(name):
	"""Everything the product page shows, from every record the product is kept in."""
	with one_reading():
		return _product_page(name)


def _product_page(name):
	doc = _readable(name)
	actions = _actions(doc)
	is_open = _is_open(doc.editorial_state)
	can_edit = is_open and bool(doc.has_permission("write")) and bool(_roles() & EDITING_ROLES)
	versions = _versions(doc.name)
	places = _places(doc)
	left, later = _still_needed(doc, versions, places)
	text = _text(doc.name)
	pictures = unit_pictures.marks_on(marks_on(product_pictures(doc.name)["pictures"]))
	documents = product_documents(doc.name)["documents"]
	at_shops = in_shops(doc.name)
	return {
		# As My Work carries it: a browser that runs an older script of the page loads it afresh.
		"page_mark": page_script.mark(),
		"name": doc.name,
		"product_name": doc.product_name,
		"product_family": doc.product_family,
		"family_name": _title("PIM Product Family", "family_name", doc.product_family),
		"primary_category": doc.primary_category or "",
		"google": google_chooser.shown(doc, can_edit),
		"category_name": _title("PIM Category", "category_name", doc.primary_category),
		"category_idea": category_idea(doc) if can_edit else None,
		"brand": doc.brand or "",
		"manufacturer_model": doc.manufacturer_model or "",
		"no_manufacturer_model": cint(doc.no_manufacturer_model),
		"stage": stage_of(doc),
		# The page in five stages, and how far this product has been taken (D81).
		"path": product_path.for_page(doc),
		"sent_back": _sent_back(doc),
		# Approved once and opened again to change it; `unchanged` until somebody has (D81 point 18).
		"reopened": {"unchanged": cint(doc.approved_revision) == cint(doc.editorial_revision)}
		if product_path.reopened(doc)
		else None,
		# Customers wait for it, as a store app says (D81 point 17).
		"asked_for": asked_for.of_product(doc.name),
		"text": text,
		"details": _details(doc),
		"pictures": pictures,
		"documents": documents,
		"shops": shops(doc.name, pictures, documents),
		"in_shops": at_shops,
		"selling": stop_selling.for_page(doc, at_shops),
		# Only while PIM Settings has Batches for Goods That Expire ticked (D70).
		"batches": batches.for_page(doc, versions),
		"goes_with": goes_with.for_page(doc),
		# General details are done, and the company SKUs of each version (D73).
		"general": details_done.for_page(doc, versions),
		# The words part: copying words, and advice on shops that share them (D74).
		"words": local_text.for_page(doc.name),
		"versions": versions,
		"differs_by": _dimensions(doc.name),
		"picture_versions": picture_versions(doc.name),
		# The ways it is sold that a picture can show, such as the carton (D77).
		"picture_units": unit_pictures.choices(doc.name),
		"places": places,
		"left": left,
		"later": later,
		"worth": _worth_doing(doc, text),
		"checkers": _checkers(doc),
		"approvers": _approvers(doc),
		"can_edit": can_edit,
		"can_add_choices": can_edit and kind_setup.may_set_up(),
		"can_add_items": can_edit and bool(frappe.has_permission("PIM SKU", "create")),
		"makes_items": may_make_items(),
		**_new_item_needs(doc),
		"can_send": is_open and bool(set(actions) & {"Begin Enrichment", "Submit for Review"}),
		"can_pass": bool(set(actions) & set(FORWARD)),
		"passes_to": "Approved" if _approves(actions) else "Reviewed",
		"approving_readies": not ready_for_shops.separate_step(),
		"can_send_back": "Request Changes" in actions,
		"can_reopen": "Reopen" in actions,
		"can_give": bool(_roles() & {"PIM Manager", "System Manager"}) and is_open,
		"given_to": _given_to(doc.name),
		"own_submission": _own_submission(doc),
		"shop_copies": _shop_copies(doc),
		# Only while PIM Settings has White Backgrounds for Pictures ticked (D46).
		**picture_copies.for_page(doc.name),
		# Only while pictures can be refined with AI, and for who may (D78).
		**(refined_pictures.for_page(doc.name) if can_edit else {}),
		# Only while PIM Settings has the PIM write the units of its Items (D77).
		**item_units(doc.name),
	}


EDITING_ROLES = frozenset({"PIM Editor", "PIM Manager", "System Manager"})


def _new_item_needs(doc):
	"""What the page asks before the PIM makes an Item: its shop or business, and its stock unit."""
	if not may_make_items():
		return {"shop_needed": False, "item_unit": ""}
	making = read_item_making(doc.name)
	needs = {
		"shop_needed": making["cost_centre_missing"],
		"shop_chosen": _chosen_shop(doc),
		"item_unit": making["stock_uom"] or _erpnext_unit(),
	}
	if item_settings().barcodes:
		# Only while PIM Settings has Barcode on New Items ticked (D57).
		needs["item_barcode"] = {"from_check_in": product_barcode(doc.name)}
	return needs


def _approves(actions):
	return "Approve" in actions or bool(_roles() & {"PIM Manager", "System Manager"})


def _actions(doc):
	"""The review steps the person may take on this record now, as Frappe's own menu offers them."""
	return [row.action for row in get_transitions(doc)]


def _erpnext_unit():
	"""ERPNext's own default unit: Frappe puts it on a new SKU where PIM Settings names none."""
	return cstr(frappe.db.get_default("stock_uom"))


def _own_submission(doc):
	from cetech_pim.services.review import submitted_by_current_user

	return doc.editorial_state in ("Ready for Review", "Reviewed") and submitted_by_current_user(doc)


def _sent_back(doc):
	if doc.editorial_state != "Enrichment" or not doc.get("changes_requested_by"):
		return None
	return {
		"by": frappe.utils.get_fullname(doc.changes_requested_by),
		"reason": doc.get("changes_requested_reason") or "",
		# The step the reason is about, where whoever sent it back said which; None otherwise.
		"step": product_path.about(doc),
		# Nothing on the product has been changed since. A product that was sent back before this
		# was kept has no revision here, and nothing is said about it.
		"unchanged": bool(cint(doc.get("changes_requested_revision")))
		and cint(doc.changes_requested_revision) == cint(doc.editorial_revision),
	}


def _given_to(name):
	users = frappe.get_all(
		"ToDo",
		filters={"reference_type": PRODUCT, "reference_name": name, "status": "Open"},
		pluck="allocated_to",
	)
	return [frappe.utils.get_fullname(user) for user in dict.fromkeys(users) if user]


def _text(name):
	row = (
		frappe.db.get_value(
			CONTENT,
			{"product_model": name, "locale": primary_locale()},
			[
				"name",
				"title",
				"short_description",
				"short_description_html",
				"long_description",
				"seo_title",
				"meta_description",
			],
			as_dict=True,
		)
		or frappe._dict()
	)
	html = row.long_description or ""
	features = key_features(row.name)
	return {
		"title": row.title or "",
		"short_description": row.short_description or "",
		"long_description": to_plain(html),
		# Drawn as it is on the page, so it is cleaned here and not only when it was saved.
		"long_html": sanitize_html(html, always_sanitize=True) if html else "",
		# Lists, headings and bold would be lost in a plain box, so the page opens a text editor.
		"formatted": is_formatted(html),
		"short_html": short_html(row),
		"features": features,
		"seo_title": row.seo_title or "",
		"meta_description": row.meta_description or "",
		"limits": limits(),
		"advice": advice(row, features),
	}


def short_html(row):
	"""The short description as its text editor opens it."""
	html = row.get("short_description_html") or as_paragraphs(row.get("short_description"))
	return sanitize_html(html, always_sanitize=True) if html else ""


def key_features(content):
	if not content:
		return []
	return frappe.get_all(
		"PIM Content Benefit",
		filters={"parent": content, "parenttype": CONTENT, "parentfield": "benefits"},
		order_by="sort_order asc, idx asc",
		pluck="benefit_text",
	)


def is_formatted(html):
	return bool({tag.lower() for tag in re.findall(r"<\s*([a-zA-Z0-9]+)", cstr(html))} - PLAIN_TAGS)


def to_plain(html):
	text = re.sub(r"<\s*br\s*/?>", "\n", cstr(html), flags=re.IGNORECASE)
	text = re.sub(r"</\s*(p|div)\s*>", "\n", text, flags=re.IGNORECASE)
	return unescape(strip_html(text)).strip()


def to_html(text):
	"""Typed text as the description is kept: one paragraph for each line."""
	return as_paragraphs(text)


def _details(doc):
	"""The specifications of this kind of product that are the same for every version."""
	family = frappe.get_cached_doc("PIM Product Family", doc.product_family)
	rows = sorted(family.family_attributes or [], key=lambda row: (cint(row.sort_order), cint(row.idx)))
	names = [row.attribute for row in rows if row.attribute]
	attributes = {
		row.name: row
		for row in frappe.get_all(
			"PIM Attribute",
			filters={"name": ["in", names or [""]]},
			fields=["name", "attribute_name", "data_type", "enabled", "description"],
		)
	}
	held = {}
	for value in doc.attribute_values or []:
		held.setdefault(value.attribute, []).append(value)
	details = []
	for row in rows:
		attribute = attributes.get(row.attribute)
		if not attribute or not cint(attribute.enabled) or cint(row.variant_dimension):
			continue
		# A number saved before D62 without anybody typing it is shown as empty, not as 0.
		values = [value for value in held.get(row.attribute, []) if not never_answered(value)]
		detail = {
			"attribute": attribute.name,
			"label": attribute.attribute_name,
			"help": strip_html(cstr(attribute.description)),
			"kind": attribute.data_type,
			"required": cint(row.required),
			"has_box": attribute.data_type in BOX_KINDS,
			"value": _held(attribute.data_type, values),
			"shown": ", ".join(value.display_value or "" for value in values),
			"said_by": value_source.in_words(values),
		}
		if attribute.data_type in ("Select", "Multi Select"):
			detail["options"] = _options(attribute.name)
		if attribute.data_type == "Measurement":
			detail["units"] = allowed_units(attribute.name)
			detail["unit"] = (values[0].measurement_uom if values else "") or ""
		details.append(detail)
	return details


def _held(kind, values):
	if kind == "Multi Select":
		return [value.value_option for value in values if value.value_option]
	if not values:
		return None
	field = VALUE_FIELD.get(kind)
	return values[0].get(field) if field else None


VALUE_FIELD = {
	"Text": "value_text",
	"Long Text": "value_long_text",
	"Integer": "value_integer",
	"Decimal": "value_decimal",
	"Boolean": "value_boolean",
	"Date": "value_date",
	"Select": "value_option",
	"Measurement": "measurement_value",
	"URL": "value_url",
}


def _options(attribute):
	return [
		{"value": row.name, "label": row.option_label}
		for row in frappe.get_all(
			"PIM Attribute Option",
			filters={"attribute": attribute, "enabled": 1},
			fields=["name", "option_label"],
			order_by="sort_order asc, creation asc",
		)
	]


def _dimensions(name):
	"""What the versions of this kind of product differ by, such as Size and Colour."""
	dimensions = []
	for dimension in product_variant_dimensions(name):
		if not dimension.enabled:
			continue
		dimensions.append(
			{
				"attribute": dimension.attribute,
				"label": dimension.attribute_name,
				"kind": dimension.data_type,
				"required": dimension.required,
				"has_box": dimension.data_type in bulk_items.TABLE_TYPES,
				"options": _options(dimension.attribute) if dimension.data_type == "Select" else [],
				"units": allowed_units(dimension.attribute) if dimension.data_type == "Measurement" else [],
			}
		)
	return dimensions


def _versions(name):
	"""Each item of the product with the ways it is sold."""
	if not frappe.has_permission("PIM SKU", "read"):
		return []
	skus = frappe.get_all(
		"PIM SKU",
		filters={"product_model": name, "enabled": 1},
		fields=["name", "sku_code", "variant_label", "erp_item", "item_name", "item_made_by_pim"],
		order_by="creation asc",
		limit=MAX_VERSIONS_SHOWN,
	)
	sold = {}
	for offer in frappe.get_all(
		"PIM Sellable Offer",
		filters={"sku": ["in", [sku.name for sku in skus] or [""]], "enabled": 1},
		fields=["name", "sku", "display_label", "quantity", "pack_unit", "sold_to"],
		order_by="quantity asc, creation asc",
	):
		sold.setdefault(offer.sku, []).append(
			# Who it is for (D77): empty while it is for everyone.
			{"offer": offer.name, "label": offer.display_label, "sold_to": _(offer_sold_to(offer) or "")}
		)
	return [
		{
			"sku": sku.name,
			"code": sku.sku_code,
			"label": sku.variant_label or "",
			"item": sku.erp_item,
			"item_name": sku.item_name or "",
			"made_here": cint(sku.item_made_by_pim),
			"sold_as": sold.get(sku.name, []),
		}
		for sku in skus
	]


def _places(doc):
	"""Every place goods are sold, and whether this product is offered there."""
	from cetech_pim.services.where_sold import IN_PERSON_KINDS, sale_bar

	if not frappe.has_permission("PIM Sales Surface", "read"):
		return []
	locale = primary_locale()
	listed = {}
	for row in frappe.get_all(
		LISTING,
		filters={"product_model": doc.name, "locale": locale, "enabled": 1},
		fields=["sales_surface", "editorial_state"],
	):
		listed.setdefault(row.sales_surface, []).append(row.editorial_state)
	places = []
	for surface in frappe.get_all(
		"PIM Sales Surface",
		filters={"enabled": 1},
		fields=["name", "surface_name", "surface_kind"],
		order_by="surface_name asc",
	):
		states = listed.get(surface.name, [])
		places.append(
			{
				"surface": surface.name,
				"label": surface.surface_name,
				"hint": "",
				"on": bool(states),
				# Someone has passed it on, so it is not taken off from here.
				"fixed": any(not _is_open(state) for state in states),
				"not_here": sale_bar(doc.name, surface.name) or "",
				# A till or a counter: no store app sends it anything, so none is missed.
				"in_person": surface.surface_kind in IN_PERSON_KINDS,
			}
		)
	return places


# ---------------------------------------------------------------- what is still needed

# Which part of the page answers each quality rule, and the words for it.
NEEDS = {
	"missing_primary_category": ("basics", _lt("Choose a category")),
	"missing_localized_title": ("words", _lt("Write the shop title")),
	"missing_short_description": ("words", _lt("Write a short description")),
	"missing_long_description": ("words", _lt("Write the full description")),
}


def _still_needed(doc, versions, places):
	"""What stops the product from being sent, and what stops it from being sold, in plain words.

	The first list is exactly what the review step itself refuses (`services/readiness.py`), so
	the page never says "ready" where the step says no. The second does not hold the product up.
	"""
	from cetech_pim.services.health import assess_stored

	assessment = assess_stored(doc)
	left, seen = [], set()

	def add(rows, part, text):
		if (part, text) not in seen:
			seen.add((part, text))
			rows.append({"part": part, "text": text})

	differs = {dimension.attribute for dimension in product_variant_dimensions(doc.name)}
	for finding in assessment.findings:
		if not cint(finding.blocks_readiness):
			continue
		if finding.rule in NEEDS:
			part, text = NEEDS[finding.rule]
			add(left, part, str(text))
		elif finding.rule == "missing_required_media":
			add(
				left,
				"pictures",
				_("Add a main picture") if not _has_main(doc.name) else strip_html(finding.message),
			)
		elif finding.rule == "required_family_attribute_missing" and finding.attribute:
			label = frappe.db.get_value("PIM Attribute", finding.attribute, "attribute_name")
			if finding.attribute in differs:
				text = (
					_("Give every version its {0}") if versions else _("Add the versions you sell, with {0}")
				)
				add(left, "versions", text.format(label))
			else:
				add(left, "details", _("Fill in {0}").format(label))
		else:
			add(left, "more", strip_html(finding.message))
	if not assessment.readiness.ready and not left:
		for reason in assessment.readiness.reasons:
			add(left, "more", strip_html(reason))

	later = []
	if not versions and not any(row["part"] == "versions" for row in left):
		# With a choice such as its colour nobody can link anything before the choice is made.
		add(
			later,
			"versions",
			_("Choose which ones you sell, each with its stock item")
			if differs
			else _("Link it to a stock item"),
		)
	elif versions and any(not version["sold_as"] for version in versions):
		add(later, "versions", _("Say how each version is sold"))
	if places and not any(place["on"] for place in places):
		add(later, "places", _("Choose where it is sold"))
	if doc.get("google_category_state") == "Sent back":
		add(later, "basics", _("Choose another Google category"))
	return left, later


def _worth_doing(doc, text):
	"""What holds nothing up, but is easier now than after the check, when the product is closed.

	The person who approves reads the same list (D65).
	"""
	if doc.editorial_state == "Approved":
		return []
	rows = []
	if not doc.brand:
		rows.append({"part": "basics", "text": _("Choose the brand, if it has one")})
	if not cstr(text["seo_title"]).strip():
		rows.append({"part": "words", "text": _("Write the title in Google")})
	if not (doc.get("google_category") or doc.get("google_category_state")) and frappe.db.exists(
		"PIM Google Category", {}
	):
		rows.append({"part": "basics", "text": _("Choose Google's category")})
	rows += _other_not_said(doc)
	# A pack sold online with no picture of its own (D77).
	if packs := unit_pictures.advice(doc.name):
		rows.append({"part": "pictures", "text": packs})
	return rows


def _other_not_said(doc):
	"""The details where Other was chosen and Further Details does not say what it is (D69)."""
	chosen = {row.value_option: row.attribute for row in doc.attribute_values or [] if row.value_option}
	other = frappe.get_all(
		"PIM Attribute Option",
		filters={"name": ["in", list(chosen) or [""]], "option_code": OTHER},
		pluck="name",
	)
	if not other or any(row.attribute == FURTHER_DETAILS for row in doc.attribute_values):
		return []
	box = frappe.db.get_value("PIM Attribute", {"name": FURTHER_DETAILS, "enabled": 1}, "attribute_name")
	if not box or not frappe.db.exists(
		"PIM Family Attribute", {"parent": doc.product_family, "attribute": FURTHER_DETAILS}
	):
		return []
	labels = _titles("PIM Attribute", "attribute_name", {chosen[name] for name in other})
	return [
		{
			"part": "details",
			"text": _("Other is chosen for {0}. Write what it is under {1}").format(
				", ".join(sorted(labels.values())), box
			),
		}
	]


def _checkers(doc):
	"""Who can take the product's next step after its sender: at most three names, for the page to say."""
	if doc.editorial_state == "Approved":
		return []
	return _named("PIM Manager" if doc.editorial_state == "Reviewed" else "PIM Reviewer", doc)


def _approvers(doc):
	"""Who approves once a reviewer has passed the product on. Said to that reviewer before the
	press, where `_checkers` still names the people who check. Empty where approval is not the step
	after this one."""
	if doc.editorial_state != "Ready for Review":
		return []
	return _named("PIM Manager", doc)


def _named(role, doc):
	"""Who has this role, without whoever sent the product: at most three entries for the page to say.

	The people whose own work it is come first. A System Manager who holds the role too may press the
	same button and comes after them: named by the alphabet alone, the same few administrators stood
	for checking and for approving, and the reviewer was nowhere. Where there are more than three, the
	last entry says how many others there are, so nobody reads the names as the whole list."""
	sender = frappe.session.user if _is_open(doc.editorial_state) else doc.submitted_by
	held = {}
	for row in frappe.get_all(
		"Has Role",
		filters={"role": ["in", [role, "System Manager"]], "parenttype": "User"},
		fields=["parent", "role"],
	):
		held.setdefault(row.parent, set()).add(row.role)
	users = [user for user, roles in held.items() if role in roles and user not in (sender, "Administrator")]
	people = frappe.get_all(
		"User",
		filters={"name": ["in", users or [""]], "enabled": 1},
		fields=["name", "full_name"],
		order_by="full_name asc",
	)
	own = [row.full_name for row in people if "System Manager" not in held[row.name]]
	names = own + [row.full_name for row in people if "System Manager" in held[row.name]]
	if len(names) <= 3:
		return names
	shown = (own or names)[:2]
	return [*shown, _("{0} others").format(len(names) - len(shown))]


def _has_main(name):
	from cetech_pim.services.media import has_main_picture

	return has_main_picture(name)


# ---------------------------------------------------------------- saving, a box at a time


@frappe.whitelist(methods=["POST"])
@done_afresh
def save(name, changes, seen=None):
	"""Save the boxes the person changed, and give the whole page back as it now stands.

	``changes``: ``{"product": {box: value}, "text": {box: value}, "details": {attribute: value}}``.
	A detail's value is the choice for a Select, by its record's name, its code or its label, a list
	of them for a Multi Select (or one text with a semicolon between them),
	``{"value", "uom"}`` for a Measurement and the plain value otherwise; empty takes it away.
	``lose_details`` is given when the kind changes and the person has agreed to lose what
	`kind_change` named.

	``seen`` has the same shape and gives what those boxes held when the page was drawn. A box that
	somebody else has changed since is not saved: the answer's ``clashes`` give both values, who and
	when (`services/clashes.py`), and the other boxes are saved as usual.
	"""
	_readable(name)
	# Held until this save is done, so that two people who save at the same moment come one after the other.
	doc = frappe.get_doc(PRODUCT, name, for_update=True)
	changes = frappe.parse_json(changes) or {}
	if not _is_open(doc.editorial_state):
		frappe.throw(
			_(
				"This product is no longer a draft, so it cannot be changed. Reload the page to see where it is."
			),
			frappe.ValidationError,
		)
	clashing = _take_out_clashes(doc, changes, frappe.parse_json(seen) or {})
	boxes = changes.get("product") or {}
	details = changes.get("details") or {}
	if boxes or details:
		doc.check_permission("write")
		for box, value in boxes.items():
			if box not in PRODUCT_BOXES:
				frappe.throw(_("This box cannot be changed here. Use the full form."), frappe.ValidationError)
			doc.set(box, value.strip() if isinstance(value, str) else value)
		if cstr(boxes.get("manufacturer_model")).strip():
			doc.no_manufacturer_model = 0
		elif cint(boxes.get("no_manufacturer_model")):
			doc.manufacturer_model = ""
		if boxes.get("product_family") and doc.has_value_changed("product_family"):
			change = _kind_change(doc, doc.product_family)
			if change["refused"]:
				frappe.throw(change["refused"], frappe.ValidationError)
			if changes.get("lose_details"):
				_drop_details(doc, {row["attribute"] for row in change["lost"]})
		if details:
			_set_details(doc, details)
		doc.save()
	if changes.get("text"):
		_save_text(doc, changes["text"])
	answer = product(doc.name)
	return {**answer, "clashes": clashing} if clashing else answer


BOX_LABELS = {
	"product_name": _lt("Name staff see"),
	"product_family": _lt("Kind of product"),
	"brand": _lt("Brand"),
	"primary_category": _lt("Category"),
	"manufacturer_model": _lt("Maker's model number"),
	"no_manufacturer_model": _lt("No model number"),
	"owning_business": _lt("Business"),
	"shop_cost_centre": _lt("Shop"),
	"title": _lt("Title customers see"),
	"short_description": _lt("Short description"),
	"short_html": _lt("Short description"),
	"long_description": _lt("Full description"),
	"long_html": _lt("Full description"),
	"features": _lt("Key features"),
	"seo_title": _lt("Title in Google"),
	"meta_description": _lt("Description in Google"),
	"search_words": _lt("Search phrases customers type"),
}


def _take_out_clashes(doc, changes, seen):
	"""Take the boxes somebody else changed since ``seen`` out of ``changes``, and say what they hold."""
	found = []
	boxes = changes.get("product") or {}
	for box in [box for box in boxes if box in PRODUCT_BOXES and box in (seen.get("product") or {})]:
		now = doc.get(box) or ""
		who = clashes.clash(PRODUCT, doc.name, clashes.field(box), seen["product"][box], now, boxes[box])
		if who:
			found.append(
				{
					**who,
					"group": "product",
					"box": box,
					"label": str(BOX_LABELS[box]),
					"mine": _box_words(box, boxes.pop(box)),
					"theirs": _box_words(box, now),
					"now": now,
				}
			)
			if box == "product_family":
				changes.pop("lose_details", None)
	if seen.get("details"):
		found += _detail_clashes(doc, changes.get("details") or {}, seen["details"])
	if seen.get("text") and changes.get("text"):
		content = frappe.db.get_value(
			CONTENT, {"product_model": doc.name, "locale": primary_locale()}, "name", for_update=True
		)
		found += text_clashes(content, changes["text"], seen["text"], "text")
	return found


def _box_words(box, value):
	if box == "product_family":
		return _title("PIM Product Family", "family_name", value)
	if box == "primary_category":
		return _title("PIM Category", "category_name", value)
	if box == "no_manufacturer_model":
		return _("Yes") if cint(value) else _("No")
	return cstr(value)


def _detail_clashes(doc, details, seen):
	found = []
	info = {
		row.name: row
		for row in frappe.get_all(
			"PIM Attribute",
			filters={"name": ["in", list(details) or [""]]},
			fields=["name", "attribute_name", "data_type"],
		)
	}
	for attribute in list(details):
		if attribute not in seen or attribute not in info:
			continue
		kind = info[attribute].data_type
		held = [
			row
			for row in doc.attribute_values or []
			if row.attribute == attribute and not never_answered(row)
		]
		names = {row.name for row in held}
		now = _detail_value(kind, held)
		if clashes.as_read(now) == clashes.as_read(seen[attribute]):
			continue
		mine = _detail_rows(attribute, kind, details[attribute])
		who = clashes.clash(
			PRODUCT,
			doc.name,
			clashes.rows(
				"attribute_values",
				lambda row, attribute=attribute, names=names: (
					row.get("attribute") == attribute if isinstance(row, dict) else row in names
				),
			),
			seen[attribute],
			now,
			_detail_value(kind, [frappe._dict(row) for row in mine]),
		)
		if who:
			del details[attribute]
			found.append(
				{
					**who,
					"group": "details",
					"box": attribute,
					"label": info[attribute].attribute_name,
					"mine": _detail_words(kind, [frappe._dict(row) for row in mine]),
					"theirs": _detail_words(kind, held),
					"now": now,
				}
			)
	return found


def _detail_value(kind, held):
	"""A detail as the page sends it."""
	value = _held(kind, held)
	if kind == "Measurement":
		return {"value": value, "uom": held[0].measurement_uom} if held else ""
	return "" if value is None else value


def _detail_words(kind, held):
	value = _held(kind, held)
	if value in (None, "", []):
		return ""
	if kind in ("Select", "Multi Select"):
		names = value if isinstance(value, list) else [value]
		labels = _titles("PIM Attribute Option", "option_label", set(names))
		return ", ".join(labels.get(name, name) for name in names)
	if kind == "Boolean":
		return _("Yes") if cint(value) else _("No")
	if kind == "Measurement":
		return format_measurement(value, held[0].measurement_uom)
	return format_number(value) if kind in ("Integer", "Decimal") else cstr(value)


def text_clashes(content, texts, seen, group, doctype=CONTENT):
	"""The same for boxes with words. Used for another language and for a place or shop too."""
	doc = frappe.get_doc(doctype, content) if content else frappe._dict()
	html = doc.get("long_description") or ""
	now = {
		**{box: doc.get(box) or "" for box in (*TEXT_BOXES, "search_words")},
		"long_description": to_plain(html),
		"long_html": sanitize_html(html, always_sanitize=True) if html else "",
		"short_html": short_html(doc),
		"features": key_features(content) if doctype == CONTENT else [],
	}
	found = []
	for box in [box for box in texts if box in seen and box in now]:
		if box == "features":
			touched = clashes.rows("benefits", lambda row: True)
		elif box in ("short_description", "short_html"):
			touched = clashes.field("short_description", "short_description_html")
		else:
			touched = clashes.field(FORMATTED_BOXES.get(box, box))
		wanted = texts[box]
		if box == "features" and isinstance(wanted, str):
			wanted = [line.strip() for line in wanted.splitlines() if line.strip()]
		who = content and clashes.clash(doctype, content, touched, seen[box], now[box], wanted)
		if who:
			del texts[box]
			found.append(
				{
					**who,
					"group": group,
					"box": box,
					"label": str(BOX_LABELS[box]),
					"mine": _text_words(box, wanted),
					"theirs": _text_words(box, now[box]),
					"now": now[box],
				}
			)
	return found


def _text_words(box, value):
	if box == "features":
		return "\n".join(value or [])
	return to_plain(value) if box in FORMATTED_BOXES else cstr(value)


@frappe.whitelist()
def kind_change(name, product_family):
	"""What another kind of product would cost: the filled-in details it does not ask for (D62).

	``{"lost": [{"attribute", "label", "value"}], "refused": why it cannot be changed, or ""}``.
	"""
	return _kind_change(_readable(name), product_family)


def _kind_change(doc, product_family):
	if not frappe.db.exists("PIM Product Family", cstr(product_family) or None):
		frappe.throw(_("Choose what kind of product it is."), frappe.ValidationError)
	family = frappe.get_doc("PIM Product Family", product_family)
	asked = {row.attribute for row in family.family_attributes or []}
	lost = {}
	for row in doc.attribute_values or []:
		if row.attribute not in asked:
			lost.setdefault(row.attribute, []).append(row.display_value or "")
	labels = _titles("PIM Attribute", "attribute_name", set(lost))
	differs = {row.attribute for row in family.family_attributes or [] if cint(row.variant_dimension)}
	held = frappe.get_all(
		"PIM Product Attribute Value",
		filters={
			"parenttype": "PIM SKU",
			"parent": [
				"in",
				frappe.get_all("PIM SKU", filters={"product_model": doc.name, "enabled": 1}, pluck="name")
				or [""],
			],
		},
		pluck="attribute",
		distinct=True,
	)
	homeless = _titles("PIM Attribute", "attribute_name", set(held) - differs)
	refused = ""
	if homeless:
		refused = _(
			"The versions of this product differ by {0}, and products of the kind {1} do not. Remove the versions first, or choose another kind."
		).format(", ".join(sorted(homeless.values())), family.family_name)
	return {
		"lost": [
			{"attribute": attribute, "label": labels.get(attribute, attribute), "value": ", ".join(values)}
			for attribute, values in lost.items()
		],
		"refused": refused,
	}


def _drop_details(doc, attributes):
	for row in [row for row in doc.attribute_values or [] if row.attribute in attributes]:
		doc.remove(row)


def _set_details(doc, details):
	kinds = {
		row.name: row.data_type
		for row in frappe.get_all(
			"PIM Attribute", filters={"name": ["in", list(details)]}, fields=["name", "data_type"]
		)
	}
	for attribute, value in details.items():
		kind = kinds.get(attribute)
		if kind not in BOX_KINDS:
			frappe.throw(_("This detail cannot be changed here. Use the full form."), frappe.ValidationError)
		rows = _detail_rows(attribute, kind, value)
		for row in [row for row in doc.attribute_values or [] if row.attribute == attribute]:
			doc.remove(row)
		for row in rows:
			doc.append("attribute_values", row)


def _detail_rows(attribute, kind, value):
	if kind == "Multi Select":
		given = value.split(";") if isinstance(value, str) else value or []
		chosen = dict.fromkeys(choice_named(attribute, option) for option in given if cstr(option).strip())
		return [{"attribute": attribute, "value_option": option} for option in chosen]
	if kind == "Measurement":
		value = value if isinstance(value, dict) else {"value": value}
		if value.get("value") in (None, ""):
			return []
		return [
			{
				"attribute": attribute,
				"measurement_value": read_detail(attribute, value.get("value"), value.get("uom")),
				"measurement_uom": value.get("uom"),
			}
		]
	if value in (None, ""):
		return []
	if kind == "Integer":
		number = read_detail(attribute, value)
		if number != int(number):
			frappe.throw(_("Write a whole number, without a point."), frappe.ValidationError)
		value = int(number)
	elif kind == "Decimal":
		value = read_detail(attribute, value)
	elif kind == "Boolean":
		value = cint(value)
	elif kind == "Select":
		value = choice_named(attribute, value)
	elif isinstance(value, str):
		value = value.strip()
		if not value:
			return []
	return [{"attribute": attribute, VALUE_FIELD[kind]: value}]


def _save_text(doc, boxes):
	for box in boxes:
		if box not in (*TEXT_BOXES, *FORMATTED_BOXES, "features"):
			frappe.throw(_("This box cannot be changed here. Use the full form."), frappe.ValidationError)
	values = {box: cstr(boxes[box]).strip() for box in TEXT_BOXES if box in boxes}
	if "long_description" in values:
		values["long_description"] = to_html(values["long_description"])
	values.update(formatted_values(boxes))
	if "features" in boxes:
		lines = boxes["features"] or []
		lines = [words_of(line) for line in (lines.splitlines() if isinstance(lines, str) else lines)]
		values["benefits"] = [
			{"benefit_text": line, "sort_order": place}
			for place, line in enumerate(dict.fromkeys(line for line in lines if line))
		]
	key = {"product_model": doc.name, "locale": primary_locale()}
	existing = frappe.db.get_value(CONTENT, key, "name")
	if existing:
		text = frappe.get_doc(CONTENT, existing)
		text.update(values)
		text.save()
	else:
		frappe.get_doc({"doctype": CONTENT, **key, "title": doc.product_name, **values}).insert()


def formatted_values(boxes):
	"""What the text editors sent, by the field that keeps it. An emptied editor empties the text."""
	values = {field: cstr(boxes[box]) for box, field in FORMATTED_BOXES.items() if box in boxes}
	long = values.get("long_description")
	if long and not words_of(long) and "<img" not in long:
		values["long_description"] = ""
	if "short_description_html" in values and not words_of(values["short_description_html"]):
		values.update(short_description_html="", short_description="")
	return values


@frappe.whitelist(methods=["POST"])
def make_main_picture(product_media):
	"""Make another picture of the product its main one. The old main picture stays, beside the others."""
	chosen = frappe.get_doc("PIM Product Media", product_media)
	doc = _readable(chosen.product_model)
	if not _is_open(doc.editorial_state):
		frappe.throw(
			_("This product is no longer a draft, so its pictures cannot be changed."), frappe.ValidationError
		)
	if chosen.media_role != PRIMARY_IMAGE_ROLE:
		for name in frappe.get_all(
			"PIM Product Media",
			filters={"product_model": doc.name, "media_role": PRIMARY_IMAGE_ROLE, "enabled": 1},
			pluck="name",
		):
			old = frappe.get_doc("PIM Product Media", name)
			old.media_role = OTHER_PICTURE_ROLE
			old.save()
		chosen.media_role = PRIMARY_IMAGE_ROLE
		chosen.save()
	return product(doc.name)


# ---------------------------------------------------------------- versions and places


@frappe.whitelist(methods=["POST"])
@done_afresh
def add_versions(name, versions, sold_as=None, item_unit=None):
	"""Add the versions of a product, each sold by the one, and offer them where the product already is.

	``versions``: ``[{"values": {attribute: value}, "erp_item": code or ""}]``. A version without a
	stock item is one the PIM makes the Item for, where PIM Settings lets it and only for someone it
	does that for; ``item_unit`` is the unit those Items are counted in, PIM Settings' unit when left
	out. A version that breaks a rule is not saved and comes back with the reason.
	"""
	doc = _readable(name)
	rows = frappe.parse_json(versions) or []
	label = cstr(sold_as).strip() or _("1 piece")
	places = [place["surface"] for place in _places(doc) if place["on"]]
	failed = []
	linked = [row for row in rows if cstr(row.get("erp_item")).strip()]
	unlinked = [row for row in rows if not cstr(row.get("erp_item")).strip()]
	if not rows:
		frappe.throw(_("Choose at least one version to add."), frappe.ValidationError)
	if len(rows) > bulk_items.MAX_ROWS:
		frappe.throw(
			_("That is {0} versions. Add at most {1} at a time.").format(len(rows), bulk_items.MAX_ROWS),
			frappe.ValidationError,
		)
	if unlinked and not may_make_items():
		frappe.throw(
			_(
				"Pick the stock item for each version. If it is not in ERPNext yet, ask a PIM Manager to add it."
			),
			frappe.ValidationError,
		)
	added = 0
	if linked:
		result = bulk_items.create_items(doc.name, linked, label)
		added += result["created"]
		failed += [
			{"label": row["label"], "message": row["message"]} for row in result["rows"] if not row["ok"]
		]
	for index, row in enumerate(unlinked, start=1):
		point = f"pim_simple_version_{index}"
		frappe.db.savepoint(point)
		try:
			made = create_sku_with_item(
				doc.name,
				row.get("values") or {},
				stock_uom=cstr(item_unit).strip() or None,
				barcode=row.get("barcode"),
			)
			frappe.get_doc(
				{
					"doctype": "PIM Sellable Offer",
					"display_label": label,
					"sku": made["sku"],
					"quantity": 1,
					"enabled": 1,
				}
			).insert()
			added += 1
		except ROW_ERRORS as exc:
			frappe.db.rollback(save_point=point)
			frappe.clear_messages()
			failed.append(
				{"label": row.get("label") or _("Version {0}").format(index), "message": _plain(exc)}
			)
	if places and added:
		bulk_items.create_listings(doc.name, sales_surfaces=places)
	return {"added": added, "failed": failed, "product": product(doc.name)}


@frappe.whitelist(methods=["POST"])
@done_afresh
def change_item(name, sku, erp_item):
	"""Put another stock item behind a version that was linked to the wrong one (D62)."""
	_doc, version = _open_version(name, sku)
	if cint(version.item_made_by_pim):
		frappe.throw(
			_(
				"The PIM made this stock item for this version. To use another one, remove the version and add it again."
			),
			frappe.ValidationError,
		)
	if not cstr(erp_item).strip():
		frappe.throw(_("Choose the stock item first."), frappe.ValidationError)
	version.erp_item = erp_item
	version.save()
	return product(name)


@frappe.whitelist(methods=["POST"])
def remove_version(name, sku):
	"""Take a version off a product that is still a draft (D62).

	Its records are switched off and not deleted. Its stock item stays in ERPNext as it is, and can
	be chosen for another product.
	"""
	_doc, version = _open_version(name, sku)
	offers = frappe.get_all("PIM Sellable Offer", filters={"sku": version.name}, pluck="name")
	for listing in frappe.get_all(
		LISTING, filters={"sellable_offer": ["in", offers or [""]], "enabled": 1}, pluck="name"
	):
		_switch_listing(listing, 0)
	for offer in offers:
		offer = frappe.get_doc("PIM Sellable Offer", offer)
		if cint(offer.enabled):
			offer.enabled = 0
			offer.save()
	version.enabled = 0
	version.save()
	return product(name)


def _open_version(name, sku):
	"""The product and one of its versions, where neither has been passed on yet."""
	doc = _readable(name)
	if not _is_open(doc.editorial_state):
		frappe.throw(
			_("This product is no longer a draft, so its versions cannot be changed."), frappe.ValidationError
		)
	if frappe.db.get_value("PIM SKU", cstr(sku) or None, "product_model") != doc.name:
		frappe.throw(_("This version is not there any more. Reload the page."), frappe.DoesNotExistError)
	version = frappe.get_doc("PIM SKU", sku)
	version.check_permission("write")
	passed_on = frappe.get_all(
		LISTING,
		filters={
			"sellable_offer": [
				"in",
				frappe.get_all("PIM Sellable Offer", filters={"sku": version.name}, pluck="name") or [""],
			],
			"enabled": 1,
			"editorial_state": ["not in", ["Draft", "Enrichment"]],
		},
		limit=1,
	)
	if passed_on:
		frappe.throw(
			_(
				"This version was already sent for checking or approved in a shop, so it cannot be changed here. Ask a PIM Manager."
			),
			frappe.ValidationError,
		)
	return doc, version


@frappe.whitelist(methods=["POST"])
def tell_item_units(name):
	"""Have the PIM write the packs of this product that ERPNext does not know yet (D77).

	Only while PIM Settings has it switched on, for an Item the PIM made, and for a person who may
	have the PIM make Items (`services/items.py`).
	"""
	doc = _readable(name)
	tell_units(doc.name)
	return product(doc.name)


@frappe.whitelist(methods=["POST"])
@done_afresh
def add_pack(name, label, quantity, pack_unit=None, sold_to=None):
	"""Also sell every version of the product in a pack, such as a Box of 12.

	``sold_to`` says who the pack is for (D77); left out, it is for everyone.
	"""
	doc = _readable(name)
	label = cstr(label).strip()
	many = read_number(quantity, _("How many in a pack"))
	if not label or many < 2 or many != int(many):
		frappe.throw(
			_("Say how many are in the pack, and what the pack is called, such as Box of 12."),
			frappe.ValidationError,
		)
	if cstr(sold_to).strip() not in ("", *SOLD_TO):
		frappe.throw(_("Choose who the pack is sold to from the list."), frappe.ValidationError)
	failed, added = [], 0
	for index, version in enumerate(_versions(doc.name), start=1):
		point = f"pim_simple_pack_{index}"
		frappe.db.savepoint(point)
		try:
			frappe.get_doc(
				{
					"doctype": "PIM Sellable Offer",
					"display_label": label,
					"sku": version["sku"],
					"quantity": int(many),
					"pack_unit": pack_unit or None,
					"sold_to": cstr(sold_to).strip() or None,
					"enabled": 1,
				}
			).insert()
			added += 1
		except ROW_ERRORS as exc:
			frappe.db.rollback(save_point=point)
			frappe.clear_messages()
			failed.append({"label": version["label"] or version["code"], "message": _plain(exc)})
	places = [place["surface"] for place in _places(doc) if place["on"]]
	if places and added:
		bulk_items.create_listings(doc.name, sales_surfaces=places)
	return {"added": added, "failed": failed, "product": product(doc.name)}


@frappe.whitelist(methods=["POST"])
@done_afresh
def set_place(name, surface, on):
	"""Offer the product in a place, or stop offering it there while it is still a draft there."""
	doc = _readable(name)
	filters = {"product_model": doc.name, "sales_surface": surface, "locale": primary_locale()}
	if cint(on):
		for listing in frappe.get_all(LISTING, filters={**filters, "enabled": 0}, pluck="name"):
			_switch_listing(listing, 1)
		result = bulk_items.create_listings(doc.name, sales_surfaces=[surface])
		problems = [row["message"] for row in result["rows"] if not row["ok"]]
		if problems:
			frappe.throw("<br>".join(escape_html(problem) for problem in problems), frappe.ValidationError)
	else:
		for listing in frappe.get_all(
			LISTING, filters={**filters, "enabled": 1}, fields=["name", "editorial_state"]
		):
			if not _is_open(listing.editorial_state):
				frappe.throw(
					_(
						"This was already sent for checking or approved there, so it cannot be taken off here. Ask a PIM Manager."
					),
					frappe.ValidationError,
				)
			_switch_listing(listing.name, 0)
	return product(doc.name)


def _switch_listing(name, enabled):
	listing = frappe.get_doc(LISTING, name)
	listing.enabled = enabled
	listing.save()


# ---------------------------------------------------------------- passing it on


@frappe.whitelist(methods=["POST"])
@done_afresh
def send_for_check(name, group=None, following=None):
	"""One press: the product and its listings go to the person who checks them.

	``group``: the list of My Work the product was opened from, and ``following`` the products that
	stood after it there: the next one of them is named (``next``).
	"""
	doc = _readable(name)
	left, _later = _still_needed(doc, _versions(doc.name), [])
	if left:
		frappe.throw(
			_("Not sent yet. Still needed:")
			+ "<ul>"
			+ "".join(f"<li>{escape_html(row['text'])}</li>" for row in left)
			+ "</ul>",
			frappe.ValidationError,
		)
	doc = _step_on(doc, ("Begin Enrichment", "Submit for Review"))
	if doc.editorial_state != "Ready for Review":
		frappe.throw(
			_("Your login may not send products for checking. Ask a PIM Editor to send it."),
			frappe.PermissionError,
		)
	problems = _listings_on(doc.name, ("Begin Enrichment", "Submit for Review"))
	_close_todos(doc.name)
	# Sent back or opened again, its page opens at the last stage, where what is left stands.
	product_path.at_least(doc.name, "publish")
	return {
		"problems": problems,
		"product": product(doc.name),
		"next": _next_to_prepare(doc.name, cstr(group), frappe.parse_json(following) or []),
	}


@frappe.whitelist(methods=["POST"])
@done_afresh
def pass_product(name):
	"""One press by the person who checks or approves: every step forward they may take, product first."""
	doc = _readable(name)
	before = doc.editorial_state
	# One press may take two steps: only where the product ends up is told (services/review_notices.py),
	# and its places are made ready here, after the last of them is approved.
	frappe.flags[review_notices.HOLD_FLAG] = doc.name
	frappe.flags[ready_for_shops.PAGE_FLAG] = True
	try:
		doc = _step_on(doc, FORWARD)
		problems = _listings_on(doc.name, FORWARD) if doc.editorial_state != before else []
	finally:
		frappe.flags[review_notices.HOLD_FLAG] = None
		frappe.flags[ready_for_shops.PAGE_FLAG] = None
	if doc.editorial_state == before:
		frappe.throw(
			_("You cannot pass this product on now. Reload the page to see where it is."),
			frappe.ValidationError,
		)
	if doc.editorial_state == "Approved":
		problems += ready_for_shops.seal_after_approval(_approved_listings(doc.name))
	else:
		review_notices.tell_next(doc)
	return {
		"problems": problems,
		"product": product(doc.name),
		"next": _next_waiting(doc.name) or local_text.next_words(doc.name),
	}


@frappe.whitelist(methods=["POST"])
@done_afresh
def send_back(name, reason, step=None):
	"""Send the product and its listings back, saying once what has to change.

	``step``: the step of the product's page the reason is about (``source``, ``general``, ``words``
	or ``pictures``), where the person said which. The product then opens at that step for whoever
	puts it right. Anything else means "not said", and every step is offered as before.
	"""
	from cetech_pim.services.review import note_change_reason

	doc = _readable(name)
	if "Request Changes" not in _actions(doc):
		frappe.throw(
			_("You cannot send this product back now. Reload the page to see where it is."),
			frappe.ValidationError,
		)
	about = product_path.stored(step) if step in product_path.STEPS[: product_path.NUMBERED] else None
	note_change_reason(PRODUCT, doc.name, reason, about)
	doc = apply_workflow(doc, "Request Changes")
	for listing in _listings(doc.name):
		if "Request Changes" in _actions(listing):
			note_change_reason(LISTING, listing.name, reason)
			apply_workflow(listing, "Request Changes")
	return {"product": product(doc.name), "next": _next_waiting(doc.name) or local_text.next_words(doc.name)}


@frappe.whitelist(methods=["POST"])
@done_afresh
def make_changes(name):
	"""Open an approved product for changes. It is checked and approved again afterwards."""
	doc = _readable(name)
	doc = _step_on(doc, ("Reopen",))
	for listing in _listings(doc.name):
		if listing.editorial_state == "Approved" and not cint(listing.approval_current):
			_step_on(listing, ("Reopen",))
	return product(doc.name)


@frappe.whitelist(methods=["POST"])
@done_afresh
def make_ready_for_shops(name):
	"""Seal the approved listings, which is what the store app takes. It sends nothing itself."""
	doc = _readable(name)
	approved = _approved_listings(doc.name)
	if not approved:
		frappe.throw(
			_("This product is not approved in any place yet. Approve it first."), frappe.ValidationError
		)
	return {"problems": ready_for_shops.seal(approved), "product": product(doc.name)}


def _approved_listings(name):
	return [listing.name for listing in _listings(name) if listing.editorial_state == "Approved"]


def _shop_copies(doc):
	"""How many approved listings there are, and how many of them the store app can take as they are."""
	from cetech_pim.publication.snapshots import latest_snapshot, snapshot_is_current
	from cetech_pim.services.where_sold import sale_bar

	if doc.editorial_state != "Approved" or not frappe.has_permission("PIM Publication Snapshot", "create"):
		return None
	approved = [row for row in _listings(doc.name) if row.editorial_state == "Approved"]
	barred = {place for place in {row.sales_surface for row in approved} if sale_bar(doc.name, place)}
	if approved and all(row.sales_surface in barred for row in approved):
		# Stopped (D64): there is nothing to make ready until it is sold again.
		return None
	approved = [row for row in approved if row.sales_surface not in barred]
	ready, why = 0, []
	for listing in approved:
		snapshot = latest_snapshot(listing.name)
		if snapshot and snapshot_is_current(snapshot):
			ready += 1
		else:
			why += ready_for_shops.why_not_ready(listing.name)
	return {"approved": len(approved), "ready": ready, "why": list(dict.fromkeys(why))}


def _listings(name):
	return [
		frappe.get_doc(LISTING, listing)
		for listing in frappe.get_list(
			LISTING,
			filters={"product_model": name, "enabled": 1},
			pluck="name",
			order_by="creation asc",
			limit=0,
		)
	]


def _listings_on(name, steps):
	"""Take each listing the same steps. One that is refused is left where it is, with the reason."""
	problems = []
	for index, listing in enumerate(_listings(name)):
		point = f"pim_simple_listing_{index}"
		frappe.db.savepoint(point)
		try:
			_step_on(listing, steps)
		except ROW_ERRORS as exc:
			frappe.db.rollback(save_point=point)
			frappe.clear_messages()
			problems.append(f"{listing.listing_title or listing.name}: {_plain(exc)}")
	return problems


def _step_on(doc, steps):
	"""Take the steps the person may take, in order, each through Frappe's own workflow."""
	for step in steps:
		if step in _actions(doc):
			apply_workflow(doc, step)
			doc = frappe.get_doc(doc.doctype, doc.name)
	return doc


def _next_waiting(done):
	"""The next product waiting for this person, so that checking goes from one to the next."""
	states = []
	if _roles() & {"PIM Reviewer", "System Manager"}:
		states.append("Ready for Review")
	if _roles() & {"PIM Manager", "System Manager"}:
		states.append("Reviewed")
	if not states:
		return None
	rows = frappe.get_list(
		PRODUCT,
		filters={"editorial_state": ["in", states], "name": ["!=", done]},
		fields=["name", "product_name"],
		order_by="submitted_on asc",
		limit=1,
	)
	return rows[0] if rows else None


def _next_to_prepare(done, group, following=()):
	"""The next product this person prepares, so that sending goes from one to the next: of the list
	they came from, else what was given or sent back to them, else what they began. With the title of
	that list and how many stand in it."""
	mine = ("given", "sent_back", "mine")
	makers = _groups_of_mine()
	for key in dict.fromkeys((group if group in mine else mine[0], *mine)):
		found = makers[key](ROWS_ON_HOME) if key in makers else None
		rows = [row for row in (found or {}).get("rows", []) if row["name"] != done]
		if rows:
			# From the middle of the list the person goes on downwards, as long as one is open there.
			row = (key == group and _first_open(following, done)) or rows[0]
			return row | {"list": found["title"], "count": found["count"]}
	return None


def _first_open(names, done):
	"""The first of these products that is still to prepare."""
	names = [cstr(name) for name in names if name != done][:MOST_FOLLOWING]
	found = frappe.get_list(
		PRODUCT,
		filters={"name": ["in", names or [""]], "editorial_state": ["in", ["Draft", "Enrichment"]]},
		pluck="name",
	)
	name = next((name for name in names if name in found), None)
	return name and _product_rows(frappe.get_list(PRODUCT, filters={"name": name}, fields=ROW_FIELDS))[0]


# ---------------------------------------------------------------- giving work to someone


@frappe.whitelist()
def people():
	"""Who a product can be given to: everyone who may enter products."""
	_require_manager()
	users = frappe.get_all(
		"Has Role", filters={"role": "PIM Editor", "parenttype": "User"}, pluck="parent", distinct=True
	)
	return [
		{"value": row.name, "label": row.full_name or row.name}
		for row in frappe.get_all(
			"User",
			filters={"name": ["in", users or [""]], "enabled": 1},
			fields=["name", "full_name"],
			order_by="full_name asc",
		)
	]


@frappe.whitelist(methods=["POST"])
def give_to(name, user, note=None):
	"""Give a product to someone. It then stands first on their page, and they are told."""
	from frappe.desk.form.assign_to import add

	_require_manager()
	doc = _readable(name)
	if user not in {row["value"] for row in people()}:
		frappe.throw(_("Choose someone from the list."), frappe.ValidationError)
	add(
		{
			"assign_to": [user],
			"doctype": PRODUCT,
			"name": doc.name,
			"description": cstr(note).strip() or _("Finish {0}").format(doc.product_name),
		}
	)
	return product(doc.name)


def _close_todos(name):
	"""The work is handed in, so the reminder that it was given out goes."""
	for todo in frappe.get_all(
		"ToDo",
		filters={
			"reference_type": PRODUCT,
			"reference_name": name,
			"status": "Open",
			"allocated_to": frappe.session.user,
		},
		pluck="name",
	):
		row = frappe.get_doc("ToDo", todo)
		row.status = "Closed"
		row.save(ignore_permissions=True)


# ---------------------------------------------------------------- small helpers


def _roles():
	roles = set(frappe.get_roles())
	if frappe.session.user == "Administrator":
		roles |= {"System Manager"}
	return roles


def _is_open(state):
	return (state or "Draft") in ("Draft", "Enrichment")


def _can_add():
	return bool(frappe.has_permission(PRODUCT, "create")) and bool(frappe.has_permission(CONTENT, "create"))


def _title(doctype, field, name):
	return (frappe.db.get_value(doctype, name, field) or name) if name else ""


def _plain(exc):
	words = " ".join(strip_html(str(exc)).split())
	if not words and isinstance(exc, frappe.PermissionError):
		# Frappe refuses a record with no words of its own, and a row of a list would say nothing.
		return _("Your login may not do this. Ask a PIM Manager if it should.")
	return words


def _require_reader():
	if not frappe.has_permission(PRODUCT, "read"):
		frappe.throw(
			_("Your login may not open the products. Ask a PIM Manager if it should."), frappe.PermissionError
		)


def _require_manager():
	if not _roles() & {"PIM Manager", "System Manager"}:
		frappe.throw(_("Only a PIM Manager can give a product to someone."), frappe.PermissionError)


def _readable(name):
	if not isinstance(name, str) or not name or not frappe.db.exists(PRODUCT, name):
		frappe.throw(
			_("This product does not exist any more. Go back to your products."), frappe.DoesNotExistError
		)
	doc = frappe.get_doc(PRODUCT, name)
	doc.check_permission("read")
	return doc
