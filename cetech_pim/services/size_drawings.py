# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""A drawing with measurements, made from the sizes staff measured (D45).

Off until a PIM Manager ticks Drawings from Measured Sizes in PIM Settings. One press then draws a
box in the right proportions with its length, width and height in centimetres and inches, and puts
it on the product as an ordinary picture of the kind "drawing with measurements": it is checked and
sold with the product like any other, and can be taken off.

Only measured sizes are drawn, never one read off a box or estimated. The size of the product
itself is used where it was measured (PIM SKU Logistics), else that of its pack, which is drawn
with tape on it and described as the pack. Versions with different sizes get a drawing each, marked
with the versions it is for.

A drawing whose sizes were changed since is taken off, so that no customer is shown an old size.

There are no words in the drawing, only figures and units, so that it serves every language.
"""

import io
import math

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt

SWITCH = "draw_measured_sizes"
ROLE = "dimension_diagram"
PLACEMENT = "PIM Product Media"
ASSET = "PIM Media Asset"
MEASURED = "Measured"
MOST = 12  # drawings on one product
CENTIMETRES = {"Millimeter": 0.1, "Centimeter": 1, "Meter": 100, "Inch": 2.54, "Foot": 30.48}

SIDE = 1600
INK = (30, 41, 59)
FACES = ((241, 245, 249), (226, 232, 240), (203, 213, 225))  # top, left, right
TAPE = (214, 188, 140)
THINNEST = 0.1  # of the longest side: a pipe is drawn thicker than it is, or it would be a line


def switched_on():
	return bool(cint(frappe.db.get_single_value("PIM Settings", SWITCH)))


# ---------------------------------------------------------------- what to draw


def plan(product_model, without=None):
	"""The drawings this product should have: ``{key: {"kind", "sizes", "marks"}}``.

	``without`` is a size record that is being deleted.
	"""
	from cetech_pim.services.version_pictures import _values

	groups = {}
	skus = frappe.get_all(
		"PIM SKU", filters={"product_model": product_model, "enabled": 1}, pluck="name", order_by="name asc"
	)
	for sku in skus:
		size = _own_size(sku, without) or _pack_size(sku, without)
		if size:
			groups.setdefault(size, []).append(sku)
	values = _values(product_model)[1]
	found = {}
	for (kind, *sizes), members in groups.items():
		for marks in _marks_for(members, skus, values):
			words = ";".join(
				f"{attribute}={'|'.join(sorted(keys))}" for attribute, keys in sorted(marks.items())
			)
			key = f"{kind} {' x '.join(map(_figure, sizes))} cm {words}".strip()
			found[key] = {"kind": kind, "sizes": sizes, "marks": marks}
	return found


def _own_size(sku, without=None):
	if sku == without:
		return None
	row = frappe.db.get_value(
		"PIM SKU Logistics",
		sku,
		["length", "width", "height", "dimension_uom", "measurement_source"],
		as_dict=True,
	)
	return _size("product", row, ("length", "width", "height"))


def _pack_size(sku, without=None):
	"""The pack of one, or the smallest there is."""
	for offer in frappe.get_all(
		"PIM Sellable Offer",
		filters={"sku": sku, "enabled": 1},
		pluck="name",
		order_by="quantity asc, name asc",
	)[:1]:
		if offer == without:
			return None
		fields = ("package_length", "package_width", "package_height")
		row = frappe.db.get_value(
			"PIM Offer Logistics", offer, [*fields, "dimension_uom", "measurement_source"], as_dict=True
		)
		return _size("pack", row, fields)


def _size(kind, row, fields):
	if not row or row.measurement_source != MEASURED or row.dimension_uom not in CENTIMETRES:
		return None
	sizes = [round(flt(row[field]) * CENTIMETRES[row.dimension_uom], 2) for field in fields]
	return (kind, *sizes) if all(sizes) else None


def _marks_for(members, skus, values):
	"""The marks that say exactly these items: ``[{attribute: {value keys}}]``, one for each drawing.

	``[{}]`` where every item has this size. Where no marks fit the items together, each gets its own.
	"""
	if set(members) == set(skus):
		return [{}]
	attributes = sorted({attribute for sku in members for attribute in values.get(sku, {})})
	for chosen in [*([one] for one in attributes), attributes]:
		marks = {one: {values.get(sku, {}).get(one) for sku in members} for one in chosen}
		fits = {
			sku
			for sku in skus
			if marks and all(values.get(sku, {}).get(one) in keys for one, keys in marks.items())
		}
		if fits == set(members) and not any(None in keys for keys in marks.values()):
			return [marks]
	if len(members) == 1:
		return []  # nothing on the item tells it apart, so a drawing could not say whose size it is
	return [marks for sku in members for marks in _marks_for([sku], skus, values)]


# ---------------------------------------------------------------- the product page


def offer(product_model):
	"""For the packed size part of the page: nothing at all while the switch is off."""
	if not switched_on():
		return {}
	wanted, there = plan(product_model), _there(product_model)
	return {
		"drawings": {
			"possible": len(wanted),
			"missing": len(set(wanted) - set(there)),
			"may_add": bool(frappe.has_permission(PLACEMENT, "create")),
		}
	}


@frappe.whitelist(methods=["POST"])
def make(product):
	"""Draw what is missing, take off what is out of date, and give the page's product back."""
	from cetech_pim.services import media, simple

	if not switched_on():
		frappe.throw(
			_("Drawings are switched off. A PIM Manager switches them on in PIM Settings."),
			frappe.ValidationError,
		)
	doc = simple._readable(product)
	if not (frappe.has_permission(ASSET, "create") and frappe.has_permission(PLACEMENT, "create")):
		frappe.throw(
			_("Your login may not add pictures to products. Ask a PIM Manager if it should."),
			frappe.PermissionError,
		)
	media.hold_product(doc.name)
	wanted = plan(doc.name)
	if not wanted:
		frappe.throw(
			_(
				"There is no measured size to draw yet. Fill in length, width and height, and choose I measured it."
			),
			frappe.ValidationError,
		)
	if len(wanted) > MOST:
		frappe.throw(
			_("The versions of this product have {0} different sizes. At most {1} are drawn.").format(
				len(wanted), MOST
			),
			frappe.ValidationError,
		)
	there = _there(doc.name)
	_take_off(there, wanted)
	for key, drawing in wanted.items():
		if key not in there:
			_place(doc, key, drawing)
	return simple.product(doc.name)


def _there(product_model):
	"""``{drawn_from: placement}`` for the drawings the PIM made that are on the product now."""
	placed = frappe.get_all(
		PLACEMENT, filters={"product_model": product_model, "enabled": 1}, fields=["name", "media_asset"]
	)
	drawn = dict(
		frappe.get_all(
			ASSET,
			filters={
				"name": ["in", [row.media_asset for row in placed] or [""]],
				"drawn_from": ["is", "set"],
			},
			fields=["name", "drawn_from"],
			as_list=True,
		)
	)
	return {drawn[row.media_asset]: row.name for row in placed if row.media_asset in drawn}


def _take_off(there, wanted):
	for key, placement in there.items():
		if key not in wanted:
			doc = frappe.get_doc(PLACEMENT, placement)
			doc.enabled = 0
			# Whoever may change the size may do this: the drawing would show the old one.
			doc.save(ignore_permissions=True)


def _place(doc, key, drawing):
	from cetech_pim.services import media

	options = {
		name
		for name in drawing["marks"]
		if frappe.db.get_value("PIM Attribute", name, "data_type") == "Select"
	}
	file_doc = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"{doc.name}-sizes.png",
			"content": draw(drawing["sizes"], pack=drawing["kind"] == "pack"),
			"is_private": 1,
			"attached_to_doctype": media.PRODUCT,
			"attached_to_name": doc.name,
			"decode": False,
		}
	).insert(ignore_permissions=True)
	placed = media._place_picture(doc.name, file_doc, ROLE)
	asset = frappe.get_doc(ASSET, placed["media_asset"])
	asset.drawn_from = key
	asset.save()
	placement = frappe.get_doc(PLACEMENT, placed["product_media"])
	placement.alt_text = describe(drawing)
	for attribute, keys in drawing["marks"].items():
		for value in sorted(keys):
			placement.append(
				"shown_versions",
				{"attribute": attribute, ("value_option" if attribute in options else "value_key"): value},
			)
	placement.save()


def describe(drawing):
	size = _("{0} by {1} by {2} cm").format(*map(_figure, drawing["sizes"]))
	if drawing["kind"] == "pack":
		return _("Drawing of the pack with its length, width and height: {0}").format(size)
	return _("Drawing of the product with its length, width and height: {0}").format(size)


def sizes_changed(doc, deleted=False):
	"""PIM Offer Logistics and PIM SKU Logistics, after a save and before a delete.

	Does nothing on a product without a drawing made here, so nothing at all where the switch has
	never been on. A product that is approved is not touched: its page then offers a new drawing
	once it is opened again.
	"""
	from cetech_pim.services.media import product_is_open

	sku = doc.get("sku") or frappe.db.get_value("PIM Sellable Offer", doc.get("sellable_offer"), "sku")
	product = frappe.db.get_value("PIM SKU", sku, "product_model") if sku else None
	there = _there(product) if product else {}
	if there and product_is_open(product):
		_take_off(there, plan(product, without=doc.name if deleted else None))


# ---------------------------------------------------------------- the drawing itself


def _figure(number):
	return f"{flt(number):.2f}".rstrip("0").rstrip(".")


def _inches(centimetres):
	return f"{centimetres / 2.54:.1f}".removesuffix(".0")


def draw(sizes, pack=False):
	"""A box of these sizes (length, width, height, in cm) with its measurements, as PNG bytes."""
	from PIL import Image, ImageDraw

	longest = max(sizes)
	length, width, height = (max(size / longest, THINNEST) for size in sizes)
	across, down = math.cos(math.radians(30)), math.sin(math.radians(30))
	# The box in units of its longest side: length runs down to the left, width down to the right.
	room = SIDE * 0.62
	scale = room / max((length + width) * across, (length + width) * down + height)
	middle = ((width - length) * across / 2, ((length + width) * down + height) / 2)

	def at(along, wide, up):
		x = (wide - along) * across
		y = (along + wide) * down + (height - up)
		return (SIDE / 2 + (x - middle[0]) * scale, SIDE / 2 + (y - middle[1]) * scale)

	image = Image.new("RGB", (SIDE, SIDE), (255, 255, 255))
	pen = ImageDraw.Draw(image)
	top = [at(0, 0, height), at(0, width, height), at(length, width, height), at(length, 0, height)]
	left = [at(length, 0, height), at(length, width, height), at(length, width, 0), at(length, 0, 0)]
	right = [at(0, width, height), at(length, width, height), at(length, width, 0), at(0, width, 0)]
	for face, colour in zip((top, left, right), FACES, strict=True):
		pen.polygon(face, fill=colour)
	if pack:
		near, far = width * 0.42, width * 0.58
		pen.polygon(
			[at(0, near, height), at(0, far, height), at(length, far, height), at(length, near, height)],
			fill=TAPE,
		)
		end = height * 0.75
		pen.polygon(
			[at(length, near, height), at(length, far, height), at(length, far, end), at(length, near, end)],
			fill=TAPE,
		)
	for face in (top, left, right):
		pen.line([*face, face[0]], fill=INK, width=6, joint="curve")
	gap = 46
	_measure(pen, at(0, width, 0), at(length, width, 0), (across * gap, gap), sizes[0], "la")
	_measure(pen, at(length, 0, 0), at(length, width, 0), (-across * gap, gap), sizes[1], "ra")
	_measure(pen, at(length, 0, height), at(length, 0, 0), (-gap * 1.2, 0), sizes[2], "rm")
	buffer = io.BytesIO()
	image.save(buffer, format="PNG")
	return buffer.getvalue()


def _measure(pen, start, end, away, size, anchor):
	from PIL import ImageFont

	start, end = ((x + away[0], y + away[1]) for x, y in (start, end))
	pen.line([start, end], fill=INK, width=4)
	turn = math.atan2(end[1] - start[1], end[0] - start[0])
	for point, back in ((start, 0), (end, math.pi)):
		tips = [
			(point[0] + 30 * math.cos(turn + back + side), point[1] + 30 * math.sin(turn + back + side))
			for side in (0.35, -0.35)
		]
		pen.polygon([point, *tips], fill=INK)
	x = (start[0] + end[0]) / 2 + (22 if anchor[0] == "l" else -22)
	y = (start[1] + end[1]) / 2 + (0 if anchor[1] == "m" else 14)
	big, small = ImageFont.load_default(60), ImageFont.load_default(40)
	lines = ((f"{_figure(size)} cm", big, 0, INK), (f"{_inches(size)} in", small, 66, (71, 85, 105)))
	lift = -52 if anchor[1] == "m" else 0
	for words, font, lower, colour in lines:
		pen.text((x, y + lower + lift), words, font=font, fill=colour, anchor=f"{anchor[0]}a")
