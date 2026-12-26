# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Pictures refined by AI: asked for, compared with the photo, kept or not (D78, which amends D38).

Frank's description of the work (December 2026, stage 4): staff go back to the pictures of a
product, tick the ones to work on, choose a prompt from the prompt library and may add a sentence;
the AI returns refined pictures; staff look at them and choose which to keep; the kept ones are used
in all shops or in some; the work is not done again for another country or language; and one
picture can be done again by itself.

How it works here:

- **Tick and start.** On the product's page, under Pictures: tick up to ten pictures, choose under
  "How should it be done?" a prompt kept for refining pictures, add a sentence if wanted, and start.
  A file that is too large, is no picture, or is kept at a web address is refused by its name before
  anything is sent. Only while the product is in Draft or Enrichment, as its pictures are changed.
- **The AI's own rule comes first.** It may change the background, the light, the crop and small
  flaws of the photo, never the goods (`ai/refining.py`). What staff chose and typed is added after
  it and cannot change it, and the run keeps a copy of both.
- **A result is a suggestion.** Each one waits beside its photo, on the product's page and under My
  Work of whoever asked, as a PIM Picture Copy marked Made by AI. Until a person keeps it, it is
  not a picture of the product, it is in no shop, and its file is not among the product's files.
- **Keep it, or not, one by one.** Kept: it becomes a picture of the product of its own, placed
  straight after its photo. The photo stays where it was and is never replaced or switched off.
  Not kept: the result's file is deleted and nothing on the product changes.
- **Which shops show it** is the choice the product's pictures already have (D42,
  `shop_media.py`): a kept picture joins the shared ones, which every shop shows, or is kept for
  the shops that choose it (Only in Shops That Choose It). Each shop's own choice and order are
  made where they always were, under Pictures in each shop. There is no second way to assign it.
- **Not again for another country or language.** A picture belongs to the product, not to a place
  or a language, so a kept one is there for every shop, wherever it sells.
- **Do this one again.** One result can be asked for again by itself, with another prompt or
  another sentence. The result it replaces is not kept. A kept picture is a picture like any other
  and can be ticked again.
- **Made with AI stays said.** The result's file carries IPTC's word for a photo edited with AI,
  the picture's record is ticked Made with AI, and `cetech_pim.api.pictures_made_with_ai` tells
  another app which pictures of a product are, so that a shop and Google's file can say so.
- **Off to start with**, and nothing is shown or offered until Refine Pictures with AI is ticked in
  AI Settings, the AI is switched on, and its provider is one that edits pictures. Each picture is a
  call of a run like every other: with a permit, within the spending limits, logged with its cost.

Who may: a PIM Editor or a PIM Manager starts, keeps and refuses. A PIM Reviewer and a PIM Viewer see
the pictures of the product as before, and a kept one says that it was refined with AI.
"""

import frappe
from frappe import _
from frappe.utils import cint, cstr, get_fullname, now_datetime

from cetech_pim.pim.doctype.pim_ai_run.pim_ai_run import WRITER_FLAG
from cetech_pim.services import picture_copies
from cetech_pim.services.ai import prompts, refining, waiting
from cetech_pim.services.ai.settings import load_settings, may_decide, may_start_runs
from cetech_pim.services.media import (
	MADE_WITH_AI_FLAG,
	OTHER_PICTURE_ROLE,
	PRIMARY_IMAGE_ROLE,
	SOURCE_FRAPPE_FILE,
	hold_product,
)
from cetech_pim.services.review import EDITABLE_STATES

COPY = picture_copies.COPY
PLACEMENT = "PIM Product Media"
ASSET = "PIM Media Asset"
PRODUCT = "PIM Product Model"
RUN = "PIM AI Run"
RUN_LINE = "PIM AI Run Product"
# Pictures refined in one go: each is its own call, and somebody compares every result with its photo.
MOST_PICTURES = 10
EVERY_SHOP, CHOSEN_SHOPS = "every", "chosen"
OPEN_RUNS = ("Waiting", "Running", waiting.WAITING)
BUSY, HAS_RESULT, AT_WEB_ADDRESS = "busy", "result", "web"


# ---------------------------------------------------------------- the product's page


def for_page(product):
	"""What `simple.product` adds while pictures can be refined and the person may. Nothing otherwise."""
	if not may_decide() or not refining.can_refine():
		return {}
	return {"refine": _state(product)}


@frappe.whitelist()
def state(product):
	"""The part "Refine pictures with AI" of a product's page as it now stands; None while it is off.

	The page asks now and then while pictures are being refined.
	"""
	picture_copies._require_product(product)
	return for_page(product).get("refine")


def _state(product):
	may_start = may_start_runs()
	busy = _being_refined(product)
	results = _results(product)
	with_result = {row["product_media"] for row in results}
	return {
		"may_start": may_start,
		"most": MOST_PICTURES,
		# The choice "How should it be done?": only prompts kept for refining pictures.
		"prompts": prompts.prompts_for(prompts.PICTURES_USE) if may_start else [],
		"pictures": [
			{
				"product_media": placement.name,
				"state": BUSY
				if placement.name in busy
				else HAS_RESULT
				if placement.name in with_result
				else AT_WEB_ADDRESS
				if not _kept_in_the_pim(asset)
				else "",
			}
			for placement, asset in _pictures(product)
		],
		"working": len(busy),
		"waits": waiting.for_staff() if any(busy.values()) else "",
		"message": "" if busy else _last_message(product),
		"results": results,
	}


def _kept_in_the_pim(asset):
	return asset.source_type == SOURCE_FRAPPE_FILE and bool(asset.file)


def _pictures(product):
	"""The product's pictures that show the goods: ``[(placement, asset)]`` in the order of the page.

	A drawing the PIM made from measured sizes (D45) is left out: it shows no goods to refine.
	"""
	placements = frappe.get_all(
		PLACEMENT,
		filters={"product_model": product, "enabled": 1},
		fields=["name", "media_asset", "media_role", "sort_order", "alt_text", "only_where_chosen"],
		order_by="sort_order asc, creation asc",
	)
	assets = {
		row.name: row
		for row in frappe.get_all(
			ASSET,
			filters={
				"name": ["in", [row.media_asset for row in placements] or [""]],
				"asset_kind": "Image",
				"enabled": 1,
			},
			fields=["name", "asset_name", "source_type", "file", "file_url", "drawn_from"],
		)
	}
	return [
		(placement, assets[placement.media_asset])
		for placement in placements
		if placement.media_asset in assets and not assets[placement.media_asset].drawn_from
	]


def _being_refined(product):
	"""``{placement: True where its run waits for the provider}`` for the pictures being refined now."""
	rows = frappe.db.sql(
		"""
		select line.product_media, run.status from `tabPIM AI Run Product` line
		join `tabPIM AI Run` run on run.name = line.parent
		where line.product_model = %s and line.status = 'Waiting' and line.product_media is not null
			and run.prompt_name = %s and run.status in %s
		""",
		(product, refining.PICTURE_REFINING, OPEN_RUNS),
		as_dict=True,
	)
	return {row.product_media: row.status == waiting.WAITING for row in rows}


def _last_message(product):
	"""Why the last refining of this product's pictures left one out, for whoever waits for it."""
	run = frappe.db.sql(
		"""
		select run.name, run.message from `tabPIM AI Run` run
		join `tabPIM AI Run Product` line on line.parent = run.name
		where run.prompt_name = %s and line.product_model = %s
		order by run.creation desc, run.name desc limit 1
		""",
		(refining.PICTURE_REFINING, product),
		as_dict=True,
	)
	if not run:
		return ""
	results = frappe.get_all(RUN_LINE, filters={"parent": run[0].name}, pluck="status")
	return "" if all(status == refining.REFINED for status in results) else cstr(run[0].message)


def _results(product):
	"""The refined pictures that wait for a person, each with its photo, oldest first."""
	rows = frappe.get_all(
		COPY,
		filters={"product_model": product, "status": "Offered", "made_by_ai": 1},
		fields=["name", "product_media", "original_asset", "copy_url", "run", "asked_by"],
		order_by="creation asc",
	)
	found = []
	for row in rows:
		original = frappe.db.get_value(ASSET, row.original_asset, ["asset_name", "file_url"], as_dict=True)
		alt_text = frappe.db.get_value(PLACEMENT, row.product_media, "alt_text")
		run = frappe.db.get_value(RUN, row.run, ["prompt_title", "extra_instructions"], as_dict=True)
		found.append(
			{
				"name": row.name,
				"product_media": row.product_media,
				"label": alt_text or (original and original.asset_name) or "",
				"original_url": (original and original.file_url) or "",
				"copy_url": row.copy_url or "",
				# How it was asked for: the prompt's title then, and what the person added.
				"how": cstr(run and run.prompt_title),
				"added": cstr(run and run.extra_instructions),
				"asked_by": get_fullname(row.asked_by) if row.asked_by else "",
			}
		)
	return found


# ---------------------------------------------------------------- starting


@frappe.whitelist(methods=["POST"])
def start(product, pictures, prompt=None, extra_instructions=None):
	"""Have the AI refine the ticked pictures of a product, in the background.

	``pictures`` are their placements on the product, ``prompt`` and ``extra_instructions`` what the
	person chose and typed under "How should it be done?". Everything is checked before anything is
	sent, and a picture that cannot be sent is refused by its name.
	"""
	names = list(dict.fromkeys(cstr(name) for name in frappe.parse_json(pictures) or [] if name))
	_require_may_start(product)
	if not names:
		frappe.throw(_("Tick the pictures to refine."), frappe.ValidationError)
	if len(names) > MOST_PICTURES:
		frappe.throw(
			_(
				"Tick at most {0} pictures at a time. Somebody has to compare each result with its photo."
			).format(MOST_PICTURES),
			frappe.ValidationError,
		)
	_start(product, names, prompt, extra_instructions)
	return state(product)


def _require_may_start(product):
	from cetech_pim.services.ai.settings import require_may_start_runs

	picture_copies._require_product(product, write=True)
	require_may_start_runs()
	if not refining.can_refine():
		frappe.throw(refining.switched_off_message(), frappe.ValidationError)
	lock = picture_copies._lock(frappe.db.get_value(PRODUCT, product, "editorial_state"), product)
	if lock:
		frappe.throw(lock, frappe.ValidationError)


def _start(product, names, prompt, extra_instructions, in_place_of=None):
	"""Check each picture and start the run. ``in_place_of`` is a result that is being done again."""
	from cetech_pim.services.ai import proposals

	placed = {placement.name: (placement, asset) for placement, asset in _pictures(product)}
	if any(name not in placed for name in names):
		frappe.throw(
			_("One of the ticked pictures is no longer on the product. Reload the page and tick again."),
			frappe.ValidationError,
		)
	busy = _being_refined(product)
	waiting_results = {
		row.product_media: row.name
		for row in frappe.get_all(
			COPY,
			filters={"product_model": product, "status": "Offered", "made_by_ai": 1},
			fields=["name", "product_media"],
		)
	}
	for name in names:
		placement, asset = placed[name]
		label = placement.alt_text or asset.asset_name or asset.name
		if name in busy:
			frappe.throw(
				_("{0} is being refined already. Wait until that is done.").format(label),
				frappe.ValidationError,
			)
		if waiting_results.get(name, in_place_of) != in_place_of:
			frappe.throw(
				_(
					"{0} has a refined picture waiting. Keep it or not first, or press Do this one again on it."
				).format(label),
				frappe.ValidationError,
			)
		why_not = refining.why_not(asset)
		if why_not:
			frappe.throw(
				_("{0} cannot be refined: {1} Untick it and start again.").format(label, why_not),
				frappe.ValidationError,
			)
	return proposals.start_picture_refining(product, names, prompt, extra_instructions)


# ---------------------------------------------------------------- the answer of the run


def keep_result(run, line, data):
	"""Keep the picture the AI returned for one line of a run, as a copy that waits beside its photo.

	Called by the run. False when the answer is no picture. Nothing on the product changes: the copy
	is not a picture of the product until a person keeps it, and its file is attached to the copy.
	"""
	try:
		content, size = refining.result_picture(data.get("picture"))
	except (refining.NotAPicture, refining.TooManyPixels):
		return False
	placed = refining.placed_picture(line.product_media)
	original = (placed and placed.asset) or frappe._dict()
	width = height = 0
	if original.get("file"):
		try:
			width, height = refining._opened(refining._content(original.file)).size
		except Exception:
			width = height = 0
	copy = frappe.get_doc(
		{
			"doctype": COPY,
			"product_model": line.product_model,
			"status": "Offered",
			"product_media": line.product_media,
			"original_asset": placed.media_asset if placed else None,
			"media_role": placed.media_role if placed else None,
			"copy_size": max(size),
			"original_width": width,
			"original_height": height,
			"background_removed": 0,
			"made_by_ai": 1,
			"run": run.name,
			"asked_by": run.started_by,
			"notes": _what_was_done(run),
		}
	)
	copy.flags[WRITER_FLAG] = True
	copy.insert(ignore_permissions=True)
	stem = cstr((placed and placed.asset.file_url) or copy.name).rsplit("/", 1)[-1].rsplit(".", 1)[0]
	file_doc = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"{stem}-refined-{copy.name}.jpg",
			"content": content,
			"is_private": 1,
			# Not on the product: a result nobody has kept is not one of its files.
			"attached_to_doctype": COPY,
			"attached_to_name": copy.name,
			"decode": False,
		}
	)
	file_doc.insert(ignore_permissions=True)
	copy.db_set({"copy_file": file_doc.name, "copy_url": file_doc.file_url}, update_modified=False)
	return True


def _what_was_done(run):
	"""What the record says of a refined picture, written when it came back."""
	lines = [
		_("Refined by AI ({0}, {1}).").format(run.provider, run.model),
		_("Asked for: {0}.").format(run.prompt_title or _("As usual")),
	]
	if run.extra_instructions:
		lines.append(_("Added: {0}").format(run.extra_instructions))
	lines.append(
		_(
			"The AI was told to change only the background, the light, the crop and small flaws of the photo, and never the goods. Compare it with the photo."
		)
	)
	return " ".join(lines)


# ---------------------------------------------------------------- keeping or not, one by one


def _open_result(copy):
	if not copy or not frappe.db.exists(COPY, {"name": copy, "made_by_ai": 1}):
		frappe.throw(_("This refined picture is no longer there. Reload the page."), frappe.ValidationError)
	frappe.db.get_value(COPY, copy, "name", for_update=True)
	doc = frappe.get_doc(COPY, copy)
	picture_copies._require_product(doc.product_model, write=True)
	if doc.status != "Offered":
		frappe.throw(
			_("Somebody has already decided on this refined picture. Reload the page."),
			frappe.ValidationError,
		)
	return doc


@frappe.whitelist(methods=["POST"])
def decide(copy, decision, shops=None):
	"""Keep one refined picture, or not. Gives the product's page back as it now stands.

	``decision`` is "keep" or "reject". With "keep", ``shops`` says who shows it: "every" (it joins
	the shared pictures, the default) or "chosen" (only the shops that choose it, D42).
	"""
	from cetech_pim.services import simple

	doc = _open_result(copy)
	decision = cstr(decision).strip().lower()
	if decision not in ("keep", "reject"):
		frappe.throw(_("Choose to keep the refined picture or not."), frappe.ValidationError)
	if decision == "keep":
		shops = cstr(shops).strip().lower() or EVERY_SHOP
		if shops not in (EVERY_SHOP, CHOSEN_SHOPS):
			frappe.throw(
				_("Choose who shows it: every shop, or only the shops that choose it."),
				frappe.ValidationError,
			)
		if not load_settings().refine_pictures:
			frappe.throw(refining.switched_off_message(), frappe.ValidationError)
		# Pictures change only in Draft or Enrichment; this also takes the product for this request.
		hold_product(doc.product_model)
		doc.new_asset = _place(doc, only_where_chosen=shops == CHOSEN_SHOPS)
		doc.status = "Accepted"
	else:
		_not_kept(doc)
	doc.decided_by = frappe.session.user
	doc.decided_on = now_datetime()
	doc.flags[WRITER_FLAG] = True
	doc.save(ignore_permissions=True)
	return simple.product(doc.product_model)


@frappe.whitelist(methods=["POST"])
def again(copy, prompt=None, extra_instructions=None):
	"""Do one picture again by itself, with another prompt or another sentence.

	The photo it was made from is sent again. Once that run is started, the result it replaces is
	not kept. Gives the part of the page back as it now stands.
	"""
	doc = _open_result(copy)
	_require_may_start(doc.product_model)
	_start(doc.product_model, [doc.product_media], prompt, extra_instructions, in_place_of=doc.name)
	_not_kept(doc, _("Done again."))
	doc.decided_by = frappe.session.user
	doc.decided_on = now_datetime()
	doc.flags[WRITER_FLAG] = True
	doc.save(ignore_permissions=True)
	return state(doc.product_model)


def _not_kept(doc, why=None):
	"""A result nobody keeps: its file goes, its record stays and says what was decided."""
	file = doc.copy_file
	doc.status = "Refused"
	doc.copy_file = None
	doc.copy_url = None
	if why:
		doc.notes = f"{cstr(doc.notes)} {why}".strip()
	if file and frappe.db.exists("File", file):
		frappe.db.set_value(COPY, doc.name, "copy_file", None, update_modified=False)
		frappe.delete_doc("File", file, ignore_permissions=True, force=True)


def _place(doc, only_where_chosen=False):
	"""Make the kept result a picture of the product, straight after its photo. The photo stays.

	Returns the new picture's record (PIM Media Asset). Under the person's own rights, as every
	picture is placed.
	"""
	from cetech_pim.services.media import _after_the_others, _next_asset_code

	product = doc.product_model
	original = frappe.db.get_value(
		PLACEMENT,
		doc.product_media,
		["name", "media_role", "alt_text", "enabled", "product_model"],
		as_dict=True,
	)
	role = _role_beside(product, original.media_role if original else doc.media_role)
	# From here on it is one of the product's own files, like every picture of it.
	frappe.db.set_value(
		"File",
		doc.copy_file,
		{"attached_to_doctype": PRODUCT, "attached_to_name": product},
		update_modified=False,
	)
	product_name = frappe.db.get_value(PRODUCT, product, "product_name") or product
	kind = picture_copies.picture_kind(role)
	asset = frappe.get_doc(
		{
			"doctype": ASSET,
			"asset_code": _next_asset_code(product, "refined"),
			"asset_name": _("{0}, {1} (refined with AI)").format(product_name, kind)[:140],
			"asset_kind": "Image",
			"source_type": SOURCE_FRAPPE_FILE,
			"file": doc.copy_file,
			"enabled": 1,
			"description": doc.notes,
			"made_with_ai": 1,
		}
	)
	asset.flags[MADE_WITH_AI_FLAG] = True
	asset.insert()
	marks = []
	if original:
		from cetech_pim.services.version_pictures import _values

		# Which version the photo shows is as true of its refined copy, where a version still has it.
		still = _values(product)[2]
		marks = [
			mark
			for mark in frappe.get_all(
				"PIM Product Media Version",
				filters={"parent": original.name, "parenttype": PLACEMENT},
				fields=["attribute", "value_label", "value_option", "value_key"],
				order_by="idx asc",
			)
			if (mark.attribute, mark.value_option or mark.value_key) in still
		]
	new = frappe.get_doc(
		{
			"doctype": PLACEMENT,
			"product_model": product,
			"media_asset": asset.name,
			"media_role": role,
			"sort_order": _after_the_others(product),
			"enabled": 1,
			# Which shops show it is the choice every picture has (D42).
			"only_where_chosen": 1 if only_where_chosen else 0,
			# What people said of the photo is as true of the same goods on another background.
			"alt_text": original.alt_text if original else None,
			"shown_versions": [dict(mark) for mark in marks],
		}
	).insert()
	if original and cint(original.enabled):
		_put_after(product, new.name, original.name)
	return asset.name


def _role_beside(product, role):
	"""The kind the kept picture is placed as: the photo's own, or another picture where that kind
	takes no more (a product has one main picture, and the photo keeps that place)."""
	if not role or role == PRIMARY_IMAGE_ROLE:
		return OTHER_PICTURE_ROLE
	held = frappe.db.get_value(
		"PIM Media Role", role, ["enabled", "allows_image", "maximum_per_product"], as_dict=True
	)
	if not held or not cint(held.enabled) or not cint(held.allows_image):
		return OTHER_PICTURE_ROLE
	most = cint(held.maximum_per_product)
	if (
		most
		and frappe.db.count(PLACEMENT, {"product_model": product, "media_role": role, "enabled": 1}) >= most
	):
		return OTHER_PICTURE_ROLE
	return role


def _put_after(product, new, original):
	"""Give the product's pictures their order again with the new one straight after its photo."""
	from cetech_pim.services.media import product_pictures

	order = [row["product_media"] for row in product_pictures(product)["pictures"]]
	if new not in order or original not in order:
		return
	order.remove(new)
	order.insert(order.index(original) + 1, new)
	rows = [frappe.get_doc(PLACEMENT, name) for name in order]
	rows.sort(key=lambda row: row.media_role != PRIMARY_IMAGE_ROLE)
	for index, row in enumerate(rows):
		if row.sort_order != (index + 1) * 10:
			row.sort_order = (index + 1) * 10
			row.save()


# ---------------------------------------------------------------- My Work, and other apps


def waiting_for_me():
	"""The products with refined pictures this person asked for that still wait for them (My Work)."""
	if not may_decide() or not refining.can_refine():
		return []
	asked = frappe.get_all(
		COPY,
		filters={"status": "Offered", "made_by_ai": 1, "asked_by": frappe.session.user},
		pluck="product_model",
		order_by="creation asc",
		limit=500,
	)
	# A picture is kept only while the product is in Draft or Enrichment; one that is being checked
	# is not this person's next step, and its results are there again when it comes back.
	return frappe.get_all(
		PRODUCT,
		filters={
			"name": ["in", list(dict.fromkeys(asked)) or [""]],
			"editorial_state": ["in", EDITABLE_STATES],
		},
		pluck="name",
	)


def pictures_made_with_ai(product_model):
	"""The asset codes of the product's pictures that the PIM's AI refined, for other apps (`cetech_pim.api`).

	``["drill_refined", ...]``, in no order, of the pictures placed on the product and switched on.
	For a shop that says beside a picture that it was made with AI, and for Google's file. The
	picture's own file says so too (IPTC's DigitalSourceType), and stays the proof: a picture made
	with AI elsewhere and uploaded says it only there.
	"""
	placed = frappe.get_all(
		PLACEMENT, filters={"product_model": product_model, "enabled": 1}, pluck="media_asset"
	)
	return frappe.get_all(
		ASSET,
		filters={"name": ["in", placed or [""]], "asset_kind": "Image", "enabled": 1, "made_with_ai": 1},
		pluck="asset_code",
	)
