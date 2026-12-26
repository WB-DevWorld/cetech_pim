# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Cleaned copies of a product's pictures, offered beside the originals.

A copy is made on the site with Pillow, with no outside call: the picture is turned upright, a
plain border around the product is trimmed, the rest is set on a white square with a margin, and
the square is resized (PIM AI Settings, Size of Cleaned Pictures, 1200 pixels unless changed,
at least 800). The background itself is not removed: where the photo was taken on a table or a
shelf, that stays, and the screen says so. Nothing is added: no logo, no text (the review of
8 Nov 2026: no retailer logo on a main picture). Every copy is marked Background Removed: no and
Made by AI: no.

A copy is used only when a person accepts it. Then it becomes a picture of its own (a Media
Asset), placed where the original was, and the original's placement is switched off: the
original picture and its file are kept. Refusing a copy changes nothing on the product.

While White Backgrounds for Pictures is ticked in PIM Settings (off to start, D46), the background
of a photo taken on a plain surface is made white as well (`cut_out.py`), and the simple product
page offers the copies too. Such a copy is marked Background Removed: yes, Made by AI: no.

Copies are made and accepted only while the product is in Draft or Enrichment, as its pictures
are changed (the media lock of 0.18.3).

A copy can be made of one picture by itself, as well as of every picture of the product (D78).

The same record also holds a picture refined by AI (D78), marked Made by AI: yes. Such a copy is not
made, listed or decided here but in `refined_pictures.py`, because its rules differ: it never takes
its photo's place, it is placed beside it.
"""

import io
import re

import frappe
from frappe import _
from frappe.utils import cint, cstr, now_datetime

from cetech_pim.pim.doctype.pim_ai_run.pim_ai_run import WRITER_FLAG
from cetech_pim.services import cut_out
from cetech_pim.services.ai.settings import load_settings, may_decide
from cetech_pim.services.review import EDITABLE_STATES
from cetech_pim.services.unit_pictures import still_sold

COPY = "PIM Picture Copy"
MARGIN = 0.06  # of the square, on each side
TRIM_TOLERANCE = 18  # how far from the border's colour a pixel may be and still be border
WHITE_ENOUGH = 235
QUALITY = 90
LONGEST_XMP = 65000  # more does not fit in one part of a JPEG
AI_MARK = re.compile(
	rb"cv\.iptc\.org/newscodes/digitalsourcetype/"
	rb"(?:trainedAlgorithmicMedia|compositeWithTrainedAlgorithmicMedia|compositeSynthetic|algorithmicMedia)"
)
AI_XMP = (
	b'<x:xmpmeta xmlns:x="adobe:ns:meta/"><rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#">'
	b'<rdf:Description rdf:about="" xmlns:Iptc4xmpExt="http://iptc.org/std/Iptc4xmpExt/2008-02-29/">'
	b"<Iptc4xmpExt:DigitalSourceType>http://%s</Iptc4xmpExt:DigitalSourceType>"
	b"</rdf:Description></rdf:RDF></x:xmpmeta>"
)
SWITCH = "clean_backgrounds"


def clears_backgrounds():
	return bool(cint(frappe.db.get_single_value("PIM Settings", SWITCH)))


def clean_picture(content, size, clear=False):
	"""The cleaned copy of one picture, as JPEG bytes, and what was found on the way.

	With ``clear``, the background is made white where it can be told from the product.
	"""
	from PIL import Image, ImageChops, ImageOps

	image = Image.open(io.BytesIO(content))
	image.seek(0)
	image = ImageOps.exif_transpose(image)
	original = image.size
	said = _what_it_says(image, content)
	if image.mode in ("RGBA", "LA") or (image.mode == "P" and "transparency" in image.info):
		image = image.convert("RGBA")
		white = Image.new("RGBA", image.size, (255, 255, 255, 255))
		image = Image.alpha_composite(white, image)
	image = image.convert("RGB")
	mask = not_cleared = None
	if clear and min(_border_colour(image)) < WHITE_ENOUGH:
		mask, not_cleared = cut_out.find(image)
	if mask:
		image = Image.composite(image, Image.new("RGB", image.size, (255, 255, 255)), mask)
	border = _border_colour(image)
	difference = ImageChops.difference(image, Image.new("RGB", image.size, border)).convert("L")
	box = difference.point(lambda value: 255 if value > TRIM_TOLERANCE else 0).getbbox()
	trimmed = bool(box) and box != (0, 0, image.width, image.height)
	if mask:
		box = mask.getbbox()
	if box:
		image = image.crop(box)
	side = max(image.size)
	square = round(side / (1 - 2 * MARGIN))
	canvas = Image.new("RGB", (square, square), (255, 255, 255))
	canvas.paste(image, ((square - image.width) // 2, (square - image.height) // 2))
	canvas = canvas.resize((size, size), Image.LANCZOS)
	buffer = io.BytesIO()
	canvas.save(buffer, format="JPEG", quality=QUALITY, optimize=True, xmp=said)
	return buffer.getvalue(), {
		"original": original,
		"trimmed": trimmed,
		"white_background": min(border) >= WHITE_ENOUGH,
		"enlarged": max(original) < size,
		"cleared": bool(mask),
		"not_cleared": not_cleared,
	}


def _what_it_says(image, content):
	"""The XMP for the copy: the original's, so that a picture made with AI still says so. Google asks
	for that. A mark that stands only in signed Content Credentials (C2PA), which a copy cannot keep,
	is written as IPTC's own word."""
	said = image.info.get("xmp") or image.info.get("XML:com.adobe.xmp") or b""
	said = said.encode() if isinstance(said, str) else said
	mark = AI_MARK.search(content)
	if mark and (len(said) > LONGEST_XMP or not AI_MARK.search(said)):
		return AI_XMP % mark.group(0)
	return said if len(said) <= LONGEST_XMP else b""


def _border_colour(image):
	"""The colour of the picture's edge: the middle value of its four corners, channel by channel."""
	width, height = image.size
	corners = [image.getpixel((0, 0)), image.getpixel((width - 1, 0)), image.getpixel((0, height - 1))]
	corners.append(image.getpixel((width - 1, height - 1)))
	return tuple(sorted(corner[channel] for corner in corners)[1] for channel in range(3))


def _notes(found, size):
	width, height = found["original"]
	lines = []
	if found["cleared"]:
		lines.append(
			_(
				"The background was made white and the picture was resized to {0} by {0} pixels. Nothing on the product was drawn or changed. Compare its edges with the original."
			).format(size)
		)
	else:
		lines.append(_trimmed_note(found, size))
		if found["not_cleared"]:
			lines.append(why_not_cleared(found["not_cleared"]))
	if not found["white_background"] and not found["cleared"]:
		lines.append(
			_(
				"The photo's own background is not white and was kept; only the space added around it is white."
			)
		)
	if found["enlarged"]:
		lines.append(
			_(
				"The original is {0} by {1} pixels, smaller than the copy, so the copy is enlarged and may look soft."
			).format(width, height)
		)
	return " ".join(lines)


def why_not_cleared(reason):
	if reason == cut_out.TOO_ALIKE:
		return _(
			"The background could not be made white: the product and its background have nearly the same colour. Take the photo on a sheet of another colour."
		)
	return _(
		"The background could not be made white, because it is not plain. Take the photo on one plain sheet, such as a large piece of paper."
	)


def _trimmed_note(found, size):
	if found["trimmed"]:
		return _(
			"The background was not removed. The picture was trimmed, set on a white square and resized to {0} by {0} pixels."
		).format(size)
	return _(
		"The background was not removed. The picture was set on a white square and resized to {0} by {0} pixels."
	).format(size)


# ---------------------------------------------------------------- the product page


def _require_product(product, write=False):
	if not product or not frappe.db.exists("PIM Product Model", product):
		frappe.throw(_("This product does not exist any more. Reload the page."), frappe.ValidationError)
	if not frappe.has_permission("PIM Product Model", "read", doc=product):
		frappe.throw(
			_("Your login may not open this product. Ask a PIM Manager if it should."), frappe.PermissionError
		)
	if write and not may_decide():
		frappe.throw(
			_("Your login may not change this product's pictures. A PIM Editor or a PIM Manager does."),
			frappe.PermissionError,
		)


def _pictures(product):
	placements = frappe.get_all(
		"PIM Product Media",
		filters={"product_model": product, "enabled": 1},
		fields=["name", "media_asset", "media_role", "sort_order"],
		order_by="sort_order asc, creation asc",
	)
	result = []
	for placement in placements:
		asset = frappe.db.get_value(
			"PIM Media Asset",
			placement.media_asset,
			["name", "asset_name", "asset_kind", "source_type", "file", "file_url", "enabled", "drawn_from"],
			as_dict=True,
		)
		if not asset or asset.asset_kind != "Image" or not int(asset.enabled or 0):
			continue
		if asset.source_type != "Frappe File" or not asset.file or asset.drawn_from:
			continue
		result.append((placement, asset))
	return result


@frappe.whitelist()
def make_picture_copies(product, product_media=None):
	"""Make a cleaned copy of each picture on the product that has none waiting.

	With ``product_media``, the placement of one picture on the product, only of that one.

	Only while the product is in Draft or Enrichment, as accepting a copy (W52, checker,
	4 Dec 2026). Each copy is a new file attached to the product, so a copy made while the
	product waited for review appeared in its list of attachments, although its pictures could
	not be changed then and the copy could not be accepted.
	"""
	return _make_copies(product, clear=clears_backgrounds(), only=product_media)


def _make_copies(product, clear=False, only_cleared=False, only=None):
	_require_product(product, write=True)
	lock = _lock(frappe.db.get_value("PIM Product Model", product, "editorial_state"), product)
	if lock:
		frappe.throw(lock, frappe.ValidationError)
	size = load_settings().picture_size
	made = already = unreadable = 0
	not_cleared = []
	pictures = _pictures(product)
	if only:
		pictures = [(placement, asset) for placement, asset in pictures if placement.name == cstr(only)]
		if not pictures:
			frappe.throw(
				_("This picture is no longer on the product, or no copy can be made of it. Reload the page."),
				frappe.ValidationError,
			)
	for placement, asset in pictures:
		if frappe.db.exists(COPY, {"product_media": placement.name, "status": "Offered", "made_by_ai": 0}):
			already += 1
			continue
		if frappe.db.exists(COPY, {"new_asset": asset.name, "status": "Accepted"}):
			already += 1  # this picture is itself an accepted copy
			continue
		try:
			content = frappe.get_doc("File", asset.file).get_content()
			if isinstance(content, str):
				content = content.encode("latin-1")
			data, found = clean_picture(content, size, clear)
		except Exception:
			unreadable += 1
			continue
		if only_cleared and not found["cleared"]:
			if found["not_cleared"]:
				not_cleared.append(found["not_cleared"])
			else:
				already += 1  # its background is white as it is
			continue
		stem = cstr(frappe.db.get_value("File", asset.file, "file_name") or asset.name).rsplit(".", 1)[0]
		file_doc = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": f"{stem}-cleaned-{size}.jpg",
				"content": data,
				"is_private": 1,
				"attached_to_doctype": "PIM Product Model",
				"attached_to_name": product,
				"decode": False,
			}
		)
		file_doc.insert(ignore_permissions=True)
		copy = frappe.get_doc(
			{
				"doctype": COPY,
				"product_model": product,
				"status": "Offered",
				"product_media": placement.name,
				"original_asset": asset.name,
				"media_role": placement.media_role,
				"copy_file": file_doc.name,
				"copy_url": file_doc.file_url,
				"copy_size": size,
				"original_width": found["original"][0],
				"original_height": found["original"][1],
				"background_removed": int(found["cleared"]),
				"made_by_ai": 0,
				"notes": _notes(found, size),
			}
		)
		copy.flags[WRITER_FLAG] = True
		copy.insert(ignore_permissions=True)
		made += 1
	answer = {"made": made, "already": already, "unreadable": unreadable}
	if only_cleared:
		answer["not_cleared"] = [
			{"count": not_cleared.count(reason), "why": why_not_cleared(reason)}
			for reason in dict.fromkeys(not_cleared)
		]
	return answer


# ---------------------------------------------------------------- the simple product page (D46)


def for_page(product):
	"""What `simple.product` adds while the switch is on: the copies that wait. Nothing while it is off."""
	if not clears_backgrounds():
		return {}
	waiting = frappe.get_all(
		COPY,
		filters={"product_model": product, "status": "Offered", "background_removed": 1, "made_by_ai": 0},
		fields=["name", "original_asset", "copy_url"],
		order_by="creation asc",
	)
	for row in waiting:
		row.original_url = frappe.db.get_value("PIM Media Asset", row.pop("original_asset"), "file_url") or ""
	return {"white_backgrounds": {"may": may_decide(), "copies": waiting}}


@frappe.whitelist(methods=["POST"])
def make_white_backgrounds(product, product_media=None):
	"""The button on the simple page. Offers only copies whose background could be made white.

	With ``product_media``, only of that one picture.
	"""
	from cetech_pim.services import simple

	if not clears_backgrounds():
		frappe.throw(
			_("White backgrounds are switched off. A PIM Manager switches them on in PIM Settings."),
			frappe.ValidationError,
		)
	answer = _make_copies(product, clear=True, only_cleared=True, only=product_media)
	return {**answer, "product": simple.product(product)}


@frappe.whitelist(methods=["POST"])
def choose_white_background(copy, decision):
	from cetech_pim.services import simple

	decide_picture_copy(copy, decision)
	return simple.product(frappe.db.get_value(COPY, copy, "product_model"))


@frappe.whitelist()
def picture_copies(product):
	"""The copies waiting beside their originals, for the window on the product page."""
	_require_product(product)
	rows = frappe.get_all(
		COPY,
		filters={"product_model": product, "status": "Offered", "made_by_ai": 0},
		fields=["name", "product_media", "original_asset", "media_role", "copy_url", "copy_size", "notes"],
		order_by="creation asc",
	)
	for row in rows:
		row.original_url = frappe.db.get_value("PIM Media Asset", row.original_asset, "file_url") or ""
		row.original_name = frappe.db.get_value("PIM Media Asset", row.original_asset, "asset_name") or ""
		row.kind = picture_kind(row.media_role)
	state = frappe.db.get_value("PIM Product Model", product, "editorial_state") or "Draft"
	return {"copies": rows, "may_decide": may_decide(), "lock": _lock(state, product)}


def picture_kind(media_role):
	"""The picture's place in the words of the product page: "Main picture", or its kind."""
	from cetech_pim.services.media import PRIMARY_IMAGE_ROLE

	if media_role == PRIMARY_IMAGE_ROLE:
		return _("Main picture")
	return cstr(frappe.db.get_value("PIM Media Role", media_role, "role_name") or media_role)


def _lock(state, product=None):
	"""The same rule as the media lock of 0.18.3: pictures change only in Draft or Enrichment.

	In the same words, for the person reading (W53): the product, when given, goes with them.
	"""
	from cetech_pim.services.media import closed_product_message

	state = state or "Draft"
	if state in EDITABLE_STATES:
		return ""
	return closed_product_message(state, product)


@frappe.whitelist()
def decide_picture_copy(copy, decision):
	"""Accept or refuse one cleaned copy."""
	if not copy or not frappe.db.exists(COPY, copy):
		frappe.throw(_("This copy is no longer there. Reload the page."), frappe.ValidationError)
	frappe.db.get_value(COPY, copy, "name", for_update=True)
	doc = frappe.get_doc(COPY, copy)
	_require_product(doc.product_model, write=True)
	if cint(doc.made_by_ai):
		# It would take its photo's place here, which a picture refined by AI never does (D78).
		frappe.throw(
			_(
				"This picture was refined by AI. Keep it or not under Pictures on the product's own page, where it stands beside its photo."
			),
			frappe.ValidationError,
		)
	if doc.status != "Offered":
		frappe.throw(_("This copy was already decided. Reload the page."), frappe.ValidationError)
	decision = cstr(decision).strip().lower()
	if decision not in ("accept", "refuse"):
		frappe.throw(_("Choose Accept or Refuse."), frappe.ValidationError)
	if decision == "accept":
		state = frappe.db.get_value("PIM Product Model", doc.product_model, "editorial_state") or "Draft"
		lock = _lock(state, doc.product_model)
		if lock:
			frappe.throw(lock, frappe.ValidationError)
		doc.new_asset = _use_copy(doc)
		doc.status = "Accepted"
	else:
		doc.status = "Refused"
	doc.decided_by = frappe.session.user
	doc.decided_on = now_datetime()
	doc.flags[WRITER_FLAG] = True
	doc.save(ignore_permissions=True)
	return {"copy": doc.name, "status": doc.status, "media_asset": doc.new_asset}


def _use_copy(doc):
	"""Place the copy where the original was. The original's placement is switched off; its picture stays."""
	from cetech_pim.services.media import SOURCE_FRAPPE_FILE, _next_asset_code

	placement = frappe.get_doc("PIM Product Media", doc.product_media)
	if not int(placement.enabled or 0):
		frappe.throw(
			_(
				"The original picture is no longer on the product, so its copy cannot take its place. Refuse the copy, and make a new one from the pictures on the product now."
			),
			frappe.ValidationError,
		)
	product_name = (
		frappe.db.get_value("PIM Product Model", doc.product_model, "product_name") or doc.product_model
	)
	kind = picture_kind(placement.media_role)
	asset = frappe.get_doc(
		{
			"doctype": "PIM Media Asset",
			"asset_code": _next_asset_code(doc.product_model, "cleaned"),
			"asset_name": _("{0}, {1} (cleaned copy)").format(
				product_name, kind.lower() if kind == _("Main picture") else kind
			)[:140],
			"asset_kind": "Image",
			"source_type": SOURCE_FRAPPE_FILE,
			"file": doc.copy_file,
			"enabled": 1,
			"description": doc.notes,
		}
	).insert()
	sort_order = placement.sort_order
	placement.enabled = 0
	placement.save()
	new = frappe.get_doc(
		{
			"doctype": "PIM Product Media",
			"product_model": doc.product_model,
			"media_asset": asset.name,
			"media_role": placement.media_role,
			"sort_order": sort_order,
			"enabled": 1,
			# What people said of the picture is as true of its cleaned copy.
			"alt_text": placement.alt_text,
			"only_where_chosen": placement.only_where_chosen,
			"shown_versions": [
				{field: row.get(field) for field in ("attribute", "value_label", "value_option", "value_key")}
				for row in placement.shown_versions
			],
			"shown_units": still_sold(placement),
		}
	).insert()
	frappe.db.set_value(
		"PIM Shop Media Choice",
		{"product_media": placement.name},
		"product_media",
		new.name,
		update_modified=False,
	)
	return asset.name
