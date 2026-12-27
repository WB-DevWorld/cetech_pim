# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Starting a product from photos (D37, Frank, 22 Dec 2026).

Whoever unpacks the goods takes the photos: the pack while it is still closed, then the product out
of it. That can be the whole job, and someone at a desk can do the rest. The photos wait under My
Work as a PIM Check In, a place to keep them until there is a product to put them on.

Where the AI is switched on it reads the photos and fills in the two questions that start a product
(its name and its kind), with the brand and the model number. A person confirms them. Where it is
off, the person types them; nothing else changes. Then an ordinary product is made: photos of the
product become its pictures, photos of the pack stay with it as evidence, and what was printed on
them is kept word for word as a note that later write-ups are checked against.

Before a product is made, the PIM looks for the same barcode, model number or name, so that goods
that came before are not entered twice.
"""

import json
import re

import frappe
from frappe import _, _lt
from frappe.utils import cint, cstr, get_fullname

from cetech_pim.services import check_in_measures, kind_setup, media, voice_notes
from cetech_pim.services import evidence as evidence_service
from cetech_pim.services.ai.prompts import READING_USE, prompts_for
from cetech_pim.services.ai.settings import load_settings, may_start_runs
from cetech_pim.services.bulk_items import create_items, offer_name
from cetech_pim.services.variants import family_variant_dimensions

DOCTYPE = "PIM Check In"
PRODUCT = "PIM Product Model"
OPEN = "Open"
MADE = "Product made"
KNOWN = "Already in the PIM"
PAGE_FLAG = "pim_check_in_page"
MOST_PHOTOS = 12
MOST_MATCHES = 5
MOST_WAITING = 50
# Open check-ins that have a photo: one without is only a page somebody opened.
_WAITING = f"""from `tab{DOCTYPE}` check_in
	where check_in.check_in_state = %s and exists (select 1 from `tabPIM Check In Photo` photo
		where photo.parent = check_in.name and photo.parenttype = %s)"""

# What to photograph, in the order it is done. The pack comes first, while it is still closed.
PACK = "pack"
ITEM = "item"
SLOTS = (
	("pack_front", PACK, _lt("Front of the pack")),
	("pack_back", PACK, _lt("Back of the pack")),
	("pack_label", PACK, _lt("Label or barcode, close up")),
	("carton", PACK, _lt("The carton it came in")),
	# Kept as evidence, as the carton is. A picture for customers of a pallet is added on the product's
	# page, where it can say that it shows the pallet (D77).
	("pallet", PACK, _lt("The pallet it came on")),
	("pack_more", PACK, _lt("Another side of the pack")),
	("item_front", ITEM, _lt("Front of the product")),
	("item_side", ITEM, _lt("Side or back")),
	("item_detail", ITEM, _lt("A detail, close up")),
	("item_measure", ITEM, _lt("Beside a ruler or tape")),
	("item_more", ITEM, _lt("Another photo of the product")),
)
SLOT_GROUP = {code: group for code, group, _label in SLOTS}
SLOT_LABEL = {code: label for code, _group, label in SLOTS}
SLOT_ORDER = {code: index for index, (code, _group, _label) in enumerate(SLOTS)}
# These may be taken more than once; every other one is replaced by a new photo.
MANY = ("pack_more", "item_more")
# A photo of a ruler is for reading the size, not for customers.
NOT_FOR_CUSTOMERS = ("item_measure",)


def slot_label(slot):
	return str(SLOT_LABEL.get(slot, slot))


def only_the_page_writes(doc):
	if not doc.flags.get(PAGE_FLAG):
		frappe.throw(_("Check-in photos are changed on the page Start from photos."), frappe.ValidationError)


# ---------------------------------------------------------------- taking the photos


@frappe.whitelist(methods=["POST"])
def start():
	"""A new, empty check-in. Made with the first photo, so that looking at the page makes nothing."""
	_require_may_add()
	doc = frappe.get_doc({"doctype": DOCTYPE})
	_save(doc)
	return state(doc.name)


@frappe.whitelist(methods=["POST"])
def add_photo(check_in, slot, file):
	"""Keep one uploaded photo. The page uploads it as an attachment of the check-in first."""
	doc = _open(check_in)
	if slot not in SLOT_GROUP:
		frappe.throw(_("Choose what the photo shows."), frappe.ValidationError)
	row = frappe.db.get_value(
		"File",
		file,
		["name", "file_name", "file_type", "file_url", "attached_to_doctype", "attached_to_name"],
		as_dict=True,
	)
	if not row or row.attached_to_doctype != DOCTYPE or row.attached_to_name != doc.name:
		frappe.throw(_("The photo was not uploaded. Take it again."), frappe.ValidationError)
	kind = (row.file_type or cstr(row.file_name).rpartition(".")[2]).lower()
	if kind not in media.PICTURE_FILE_TYPES:
		frappe.throw(_("Choose a picture file: JPG, PNG, WebP or GIF."), frappe.ValidationError)
	if slot not in MANY:
		for old in [photo for photo in doc.photos if photo.slot == slot]:
			doc.remove(old)
	if len(doc.photos) >= MOST_PHOTOS:
		frappe.throw(
			_("That is {0} photos already. Remove one first.").format(MOST_PHOTOS), frappe.ValidationError
		)
	doc.append("photos", {"slot": slot, "file": row.name, "file_url": row.file_url})
	_photos_changed(doc)
	_save(doc)
	return state(doc.name)


@frappe.whitelist(methods=["POST"])
def remove_photo(check_in, photo):
	doc = _open(check_in)
	for row in [row for row in doc.photos if row.name == photo]:
		doc.remove(row)
	_photos_changed(doc)
	_save(doc)
	return state(doc.name)


def _photos_changed(doc):
	doc.photos.sort(key=lambda row: SLOT_ORDER.get(row.slot, 99))
	for index, row in enumerate(doc.photos, start=1):
		row.idx = index
	if doc.read_state in ("Read", "Could not read"):
		doc.read_state = "Not read"


@frappe.whitelist(methods=["POST"])
def throw_away(check_in):
	"""Remove a check-in that is not wanted, with its photos."""
	doc = _open(check_in)
	if doc.owner != frappe.session.user and not _is_manager():
		frappe.throw(
			_("{0} took these photos. Ask them or a PIM Manager to remove them.").format(
				get_fullname(doc.owner)
			),
			frappe.PermissionError,
		)
	for run_row in frappe.get_all("PIM AI Run Product", filters={"check_in": doc.name}, pluck="name"):
		# The log keeps what the reading cost; the photos it was about are gone.
		frappe.db.set_value("PIM AI Run Product", run_row, "check_in", None, update_modified=False)
	frappe.delete_doc(DOCTYPE, doc.name, ignore_permissions=True)
	return {"removed": True}


# ---------------------------------------------------------------- what the page shows


@frappe.whitelist()
def state(check_in=None):
	"""The page: what to photograph, what has been, and what was read."""
	_require_may_add()
	reads = bool(load_settings().enabled) and may_start_runs()
	page = {
		"reads": reads,
		# The choice "How should it be done?" beside Read the photos (D72).
		"prompts": prompts_for(READING_USE) if reads else [],
		"slots": [{"slot": code, "group": group, "label": str(label)} for code, group, label in SLOTS],
		"many": list(MANY),
		"name": "",
		"photos": [],
		"read_state": "Not read",
	}
	if not check_in:
		if frappe.db.get_single_value("PIM Settings", "check_in_many"):
			page["many_at_once"] = True
		page.update(check_in_measures.for_page())
		return page
	doc = _readable(check_in)
	brand = _known_brand(doc.read_brand)
	page.update(
		{
			"name": doc.name,
			"stage": doc.check_in_state,
			"product": doc.product_model or "",
			"taken_by": "" if doc.owner == frappe.session.user else get_fullname(doc.owner),
			"photos": [
				{
					"photo": row.name,
					"slot": row.slot,
					"label": slot_label(row.slot),
					"url": row.file_url,
					"text": row.read_text or "",
					"take_again": row.take_again or "",
				}
				for row in doc.photos
			],
			"read_state": doc.read_state,
			"read_message": doc.read_message or "",
			"read": {
				"product_name": doc.read_name or "",
				"family": doc.read_family or "",
				"family_label": _title("PIM Product Family", "family_name", doc.read_family),
				"brand": brand,
				"brand_as_printed": "" if brand else doc.read_brand or "",
				"manufacturer_model": doc.read_model or "",
				"barcode": doc.read_barcode or "",
				"quantity": doc.read_quantity or "",
				"versions": [line for line in cstr(doc.read_versions).splitlines() if line],
			},
			"same": same_goods(doc.read_name, doc.read_model, check_in_measures.barcode_of(doc)),
			# Only while PIM Settings has Voice Notes with Photos ticked (D47).
			**voice_notes.for_page(doc),
			# Only while PIM Settings has Barcode and Size with Photos ticked (D57).
			**check_in_measures.for_page(doc),
		}
	)
	return page


def how_many_wait():
	"""How many `waiting` could name."""
	return frappe.db.sql(f"select count(*) {_WAITING}", (OPEN, DOCTYPE))[0][0] if _may_add() else 0


def waiting(most=MOST_WAITING):
	"""Check-ins with photos that are not products yet, for My Work: one's own first, then the oldest."""
	if not _may_add():
		return []
	rows = frappe.db.sql(
		f"""select check_in.name, check_in.owner, check_in.read_name {_WAITING}
		order by check_in.owner = %s desc, check_in.creation asc limit %s""",
		(OPEN, DOCTYPE, frappe.session.user, cint(most)),
		as_dict=True,
	)
	photos = {}
	for photo in frappe.get_all(
		"PIM Check In Photo",
		filters={"parenttype": DOCTYPE, "parent": ["in", [row.name for row in rows] or [""]]},
		fields=["parent", "file_url"],
		order_by="idx asc",
	):
		photos.setdefault(photo.parent, []).append(photo.file_url)
	return [
		{
			"name": row.name,
			"title": row.read_name or _("Photos without a name yet"),
			"picture": photos[row.name][0],
			"count": len(photos[row.name]),
			"by": get_fullname(row.owner),
		}
		for row in rows
		if photos.get(row.name)
	]


@frappe.whitelist()
def same(product_name=None, manufacturer_model=None, barcode=None):
	"""Goods the PIM or ERPNext already has that look like these, asked again as the person types."""
	_require_may_add()
	return same_goods(product_name, manufacturer_model, barcode)


def same_goods(product_name=None, manufacturer_model=None, barcode=None):
	"""``[{"product" or "item", "label", "why"}]``: the surest reasons first, at most five.

	An Item also says which ``kind`` of product its item group points to, where one does.

	Catalogue staff cannot list Items, so an Item is looked up by its two identifying columns and
	nothing else, as `sku.item_link_query` does. Whoever calls this has checked `_may_add`.
	"""
	found, seen = [], set()

	def add(product, item, label, why):
		key = product or item
		if key and key not in seen and len(found) < MOST_MATCHES:
			seen.add(key)
			found.append({"product": product or "", "item": item or "", "label": label or key, "why": why})

	def add_items(codes, why):
		for item in frappe.get_all(
			"Item", filters={"name": ["in", codes or [""]]}, fields=["name", "item_name"], limit=MOST_MATCHES
		):
			product = frappe.db.get_value("PIM SKU", {"erp_item": item.name, "enabled": 1}, "product_model")
			label = frappe.db.get_value(PRODUCT, product, "product_name") if product else item.item_name
			add(product, None if product else item.name, label, why)

	barcode = re.sub(r"\D", "", cstr(barcode))
	if len(barcode) >= 8:
		add_items(
			frappe.get_all(
				"Item Barcode",
				filters={"barcode": ["in", check_in_measures.ways_to_write(barcode)]},
				pluck="parent",
			),
			_("Same barcode"),
		)
	model = cstr(manufacturer_model).strip()
	if len(model) >= 3:
		for row in frappe.get_list(
			PRODUCT,
			filters={"manufacturer_model": model},
			fields=["name", "product_name"],
			limit=MOST_MATCHES,
		):
			add(row.name, None, row.product_name, _("Same model number"))
	words = [word for word in re.findall(r"\w+", cstr(product_name).lower()) if len(word) > 1]
	if len(words) >= 2:
		for doctype, field in ((PRODUCT, "product_name"), ("Item", "item_name")):
			look_up = frappe.get_list if doctype == PRODUCT else frappe.get_all
			rows = look_up(
				doctype,
				filters=[[doctype, field, "like", f"%{word}%"] for word in words[:8]],
				fields=["name", field],
				limit=MOST_MATCHES,
			)
			if doctype == PRODUCT:
				for row in rows:
					add(row.name, None, row.get(field), _("Same words in the name"))
			else:
				add_items([row.name for row in rows], _("Same words in the name"))
	groups = {
		row.name: row.item_group
		for row in frappe.get_all(
			"Item",
			filters={"name": ["in", [row["item"] for row in found if row["item"]] or [""]]},
			fields=["name", "item_group"],
		)
	}
	kinds = kind_setup.kinds_for_groups(groups.values())
	for row in found:
		row["kind"] = kinds.get(groups.get(row["item"]))
	return found


# ---------------------------------------------------------------- reading them


@frappe.whitelist(methods=["POST"])
def read(check_in, prompt=None, extra_instructions=None):
	"""Have the AI read the photos, in the background, within the limits in AI Settings.

	``prompt`` (a prompt of the library kept for reading) and ``extra_instructions`` (a sentence the
	person typed) are added after the fixed rules of the reading (D72).
	"""
	from cetech_pim.services.ai.photos import READING
	from cetech_pim.services.ai.proposals import staff_for, start_photo_reading

	doc = _open(check_in)
	if not doc.photos:
		frappe.throw(_("Take at least one photo first."), frappe.ValidationError)
	if doc.read_state != "Reading":
		# Refused before the photos are marked as being read.
		staff_for(READING, prompt, extra_instructions)
		doc.read_state = "Reading"
		doc.read_message = None
		_save(doc)
		start_photo_reading(doc.name, prompt, extra_instructions)
	return state(doc.name)


def keep_reading(check_in, run, data, labels):
	"""Keep what the AI read. Called by the run; makes no product."""
	doc = frappe.get_doc(DOCTYPE, check_in)
	photos = {row.name: row for row in doc.photos}
	for item in data.get("photos") or []:
		row = photos.get(labels.get(cstr(item.get("photo")).strip().strip("[]").upper()))
		if row:
			row.read_text = cstr(item.get("text")).strip()
			row.take_again = cstr(item.get("take_again")).strip()[:300]
	family = cstr(data.get("kind")).strip()
	barcode = re.sub(r"\s", "", cstr(data.get("barcode")))
	doc.update(
		{
			"run": run,
			"read_state": "Read",
			"read_message": None,
			"read_name": " ".join(cstr(data.get("name")).split())[:140],
			"read_family": family
			if frappe.db.get_value("PIM Product Family", family or None, "enabled")
			else None,
			"read_brand": cstr(data.get("brand")).strip()[:140],
			"read_model": cstr(data.get("model")).strip()[:140],
			# A barcode with a wrong digit would point at other goods, so its check digit is checked.
			"read_barcode": barcode if barcode_is_whole(barcode) else "",
			"read_quantity": cstr(data.get("quantity")).strip()[:140],
			"read_versions": "\n".join(
				cstr(line).strip()[:100] for line in (data.get("versions") or [])[:30] if cstr(line).strip()
			),
		}
	)
	_save(doc)


def reading_waits(check_in, message):
	"""The provider is busy: still reading, and the page says why it takes longer."""
	if frappe.db.exists(DOCTYPE, check_in):
		frappe.db.set_value(DOCTYPE, check_in, "read_message", message, update_modified=False)


def reading_failed(check_in, message):
	if not frappe.db.exists(DOCTYPE, check_in):
		return
	doc = frappe.get_doc(DOCTYPE, check_in)
	doc.read_state = "Could not read"
	doc.read_message = message
	_save(doc)


def barcode_is_whole(code):
	"""True for an EAN-8, UPC-A, EAN-13 or GTIN-14 whose last digit agrees with the others."""
	if not re.fullmatch(r"\d{8}|\d{12}|\d{13}|\d{14}", code or ""):
		return False
	digits = [int(digit) for digit in reversed(code)]
	return (digits[0] + sum(digit * (3 if at % 2 else 1) for at, digit in enumerate(digits[1:], 1))) % 10 == 0


# ---------------------------------------------------------------- making the product


@frappe.whitelist(methods=["POST"])
def make_product(check_in, product_name, product_family, brand=None, manufacturer_model=None, erp_item=None):
	"""Make the product the person confirmed, and put its photos where they belong.

	``erp_item`` is a stock item the page showed as the same goods. It becomes the product's item
	where the kind has no versions; else the answer's ``note`` says that it is chosen on the page.
	"""
	from cetech_pim.services import simple

	doc = _open(check_in, lock=True)
	if not doc.photos:
		frappe.throw(_("Take at least one photo first."), frappe.ValidationError)
	# This page shows goods that look the same beside its form (`same_goods`), and the person has
	# pressed on: the look for twins of the form "Only its name" is not made a second time here.
	name = simple.add_product(product_name, product_family, different=1)["name"]
	boxes = {"brand": brand, "manufacturer_model": manufacturer_model}
	boxes = {box: cstr(value).strip() for box, value in boxes.items() if cstr(value).strip()}
	if boxes:
		simple.save(name, {"product": boxes})
	_place_photos(doc, name)
	_keep_words(doc, name)
	voice_notes.keep_on_product(doc, name)
	# What the person gave, beside what was read: the report PIM AI Answers compares the two (D61).
	doc.made_with = json.dumps(
		{
			"product_name": " ".join(cstr(product_name).split()),
			"product_family": product_family,
			**boxes,
			"barcode": doc.pack_barcode or "",
		},
		ensure_ascii=False,
	)
	doc.check_in_state = MADE
	doc.product_model = name
	_save(doc)
	note = _with_stock_item(name, product_family, cstr(erp_item).strip()) if erp_item else ""
	return {"name": name, "suggesting": _suggest(name), "note": note}


def _with_stock_item(product, product_family, erp_item):
	"""Link the goods' stock item. A refusal does not undo the product: the page then asks for one."""
	if family_variant_dimensions(product_family):
		return _("This kind of product comes in versions. Choose the stock item beside its version.")
	unit = frappe.db.get_value("Item", erp_item, "stock_uom")
	if not unit:
		return _("The stock item is no longer in ERPNext. Choose another one under Sizes, colours and stock.")
	answer = create_items(product, [{"erp_item": erp_item, "values": {}}], offer_name([unit]))
	refused = [row["message"] for row in answer["rows"] if not row["ok"]]
	return refused[0] if refused else ""


@frappe.whitelist(methods=["POST"])
def use_known_product(check_in, product):
	"""The goods are a product the PIM has. The photos are put with it as evidence."""
	doc = _open(check_in, lock=True)
	model = frappe.get_doc(PRODUCT, product)
	model.check_permission("read")
	if media.product_is_open(model.name):
		_place_photos(doc, model.name, evidence_only=True)
		_keep_words(doc, model.name)
		voice_notes.keep_on_product(doc, model.name)
	doc.check_in_state = KNOWN
	doc.product_model = model.name
	_save(doc)
	return {"name": model.name}


def _place_photos(doc, product, evidence_only=False):
	"""Photos of the product become its pictures; every photo becomes evidence.

	Goods sold in their pack and never photographed out of it show the pack.
	"""
	for row in doc.photos:
		# The file moves from the check-in to the product, whose rules hold for it from here on.
		frappe.db.set_value("File", row.file, {"attached_to_doctype": PRODUCT, "attached_to_name": product})
	shown = [
		row for row in doc.photos if SLOT_GROUP[row.slot] == ITEM and row.slot not in NOT_FOR_CUSTOMERS
	] or [row for row in doc.photos if row.slot in ("pack_front", "pack_back")]
	if not evidence_only:
		for row in shown:
			role = media.OTHER_PICTURE_ROLE if media.has_main_picture(product) else media.PRIMARY_IMAGE_ROLE
			media.add_product_picture(product, row.file, role)
	for row in doc.photos:
		evidence_service.add_evidence(product, "picture", file_url=row.file_url, source=slot_label(row.slot))


def _keep_words(doc, product):
	"""What was printed on the goods, word for word, as one note."""
	lines = []
	for label, value in (
		(_("Barcode"), check_in_measures.barcode_of(doc)),
		(_("In the pack"), doc.read_quantity),
		(_("Brand as printed"), doc.read_brand),
		(_("Versions seen"), ", ".join(cstr(doc.read_versions).splitlines())),
	):
		if value:
			lines.append(f"{label}: {value}")
	for row in doc.photos:
		if row.read_text:
			lines.append(f"{slot_label(row.slot)}:\n{row.read_text}")
	if lines:
		evidence_service.add_evidence(product, "note", text="\n\n".join(lines), source=words_source())


def words_source():
	"""The source of that note, by which a value read from it is known (`value_source.of_proposal`)."""
	return _("Read from the check-in photos")


def _suggest(product):
	"""Start the write-up at once where the AI is on. The product stands without it."""
	from cetech_pim.services.ai.proposals import start_write_up

	if not (load_settings().enabled and may_start_runs()):
		return False
	start_write_up(product)
	return True


# ---------------------------------------------------------------- small helpers


def _save(doc):
	doc.flags[PAGE_FLAG] = True
	# Who may do this was checked on the way in; the background run has no person of its own.
	doc.save(ignore_permissions=True)


def _known_brand(brand):
	brand = cstr(brand).strip()
	return (frappe.db.get_value("Brand", {"name": brand}, "name") or "") if brand else ""


def _title(doctype, field, name):
	return (frappe.db.get_value(doctype, name, field) or name) if name else ""


def _is_manager():
	return bool({"PIM Manager", "System Manager"} & set(frappe.get_roles()))


def _may_add():
	from cetech_pim.services import simple

	return simple._can_add() and bool(frappe.has_permission(DOCTYPE, "create"))


def _require_may_add():
	if not _may_add():
		frappe.throw(
			_("Your login may not add products. Ask a PIM Manager if it should."), frappe.PermissionError
		)


def _readable(check_in):
	if not isinstance(check_in, str) or not frappe.db.exists(DOCTYPE, check_in):
		frappe.throw(_("These photos are no longer there. Start again."), frappe.DoesNotExistError)
	doc = frappe.get_doc(DOCTYPE, check_in)
	doc.check_permission("read")
	return doc


def _open(check_in, lock=False):
	_require_may_add()
	if lock:
		# Two presses, or two people, make one product.
		frappe.db.get_value(DOCTYPE, check_in, "name", for_update=True)
	doc = _readable(check_in)
	if doc.check_in_state != OPEN:
		frappe.throw(_("These photos already belong to a product. Reload the page."), frappe.ValidationError)
	return doc
