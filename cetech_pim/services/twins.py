# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The same product twice: a look for likely twins before a product is made by hand (D73).

Frank, in his description of the retail workflow (December 2026): "find a way to ensure that the
same product is not added twice in the system". The catalogue's own rule refuses the very same name
within one kind of product (`services/products.py`). It does not see the same goods under another
spelling, in another kind, or under another name with the same barcode.

So before a product is made from a name a person typed, the PIM looks for what it already has that
is very likely the same goods, the surest first:

1. the same barcode: on a stock item in ERPNext, which is shown as its product where it belongs to
   one, or on the pack of a product that was started from photos;
2. the same brand with the same maker's model number;
3. the same name once capitals, spacing and punctuation are forgiven, in any kind of product.

What is found is shown to the person, who opens it or says that theirs is a different product. Only
then is the new one made (`simple.add_product`). With nothing found, nothing changes for anybody.

The softer look of the page Start from photos (`check_in.same_goods`: some of the same words, the
same model number of any brand) stays what it is, a list beside the form that holds nothing up. Its
look-up of a barcode among ERPNext's Items is the one used here.

A sheet of products is looked at in the same way when it is checked (`among`,
`services/product_import.py`): each new product of the sheet against the ones that are there and
against the products above it in the sheet, by brand and model number and by name. The sheet has no
barcode. There the list is for a person to read; the import is offered all the same.

A product is shown only to someone who may open it. Nothing is written.
"""

import re
import unicodedata

import frappe
from frappe import _
from frappe.utils import cstr

from cetech_pim.services import check_in_measures

PRODUCT = "PIM Product Model"
MOST = 5
# Shorter than this, a name or a model number says too little to call two products the same.
SHORTEST_NAME = 3
SHORTEST_MODEL = 2


def plain(text):
	"""What is left when capitals, spacing and punctuation are forgiven: letters and figures only.

	``Claw-Hammer 16 OZ`` and ``claw hammer, 16oz`` are both ``clawhammer16oz``.
	"""
	return "".join(sign for sign in unicodedata.normalize("NFKC", cstr(text)).casefold() if sign.isalnum())


def twins(product_name=None, brand=None, manufacturer_model=None, barcode=None):
	"""``[{"product", "item", "label", "why", "code", "kind"}]``: likely twins, the surest first, at most five.

	``product`` is the name of a product the PIM has, or ``item`` the code of a stock item ERPNext has
	and the PIM does not. ``code`` is the PIM code of the product's first version, where it has one,
	and ``kind`` the name of its kind of product. The caller has checked that the person may add
	products.
	"""
	found, seen = [], set()

	def add(product, item, label, why):
		key = product or item
		if key and key not in seen:
			seen.add(key)
			found.append({"product": product or "", "item": item or "", "label": label or key, "why": why})

	for row in _with_barcode(barcode):
		add(row["product"], row["item"], row["label"], _("Same barcode"))
	model = plain(manufacturer_model)
	if brand and len(model) >= SHORTEST_MODEL:
		for row in frappe.get_list(
			PRODUCT,
			filters={"brand": brand, "manufacturer_model": ["is", "set"]},
			fields=["name", "product_name", "manufacturer_model"],
			order_by="creation asc",
			limit=0,
		):
			if plain(row.manufacturer_model) == model:
				add(row.name, None, row.product_name, _("Same brand and model number"))
	key = plain(product_name)
	if len(key) >= SHORTEST_NAME:
		# Every name is read and compared here: the database cannot forgive spacing and punctuation
		# by itself, and a name is short. Asked once, when a person adds a product by hand.
		for name, other in frappe.get_list(
			PRODUCT, fields=["name", "product_name"], order_by="creation asc", limit=0, as_list=True
		):
			if plain(other) == key:
				add(name, None, other, _("Same name"))
	return _for_the_page(_may_open(found)[:MOST])


def among(rows):
	"""Likely twins of the new products of one sheet, all at once: ``{line: [twin, ...]}``.

	``rows`` are ``[{"line", "product_name", "brand", "manufacturer_model"}]``, the products the sheet
	would make, in its order, each named by its first line. A twin is a product that is there
	(``product``, with ``code`` and ``kind`` as `twins` gives them) or a product above it in the same
	sheet (``line``, its first line there). The surest first, at most five for one row, and a row
	without any is left out.

	Every name the PIM has is read once for the whole sheet, and only the products this person may
	open. The caller has checked that the person may import.
	"""
	by_model, by_name = {}, {}

	def keep(known, key, twin):
		if key:
			known.setdefault(key, []).append(twin)

	for product in frappe.get_list(
		PRODUCT,
		fields=["name", "product_name", "brand", "manufacturer_model"],
		order_by="creation asc",
		limit=0,
	):
		twin = {"product": product.name, "item": "", "line": None, "label": product.product_name}
		keep(by_model, _model_key(product.brand, product.manufacturer_model), twin)
		keep(by_name, _name_key(product.product_name), twin)
	found = {}
	for row in rows:
		model = _model_key(row.get("brand"), row.get("manufacturer_model"))
		name = _name_key(row.get("product_name"))
		likely, seen = [], set()
		for why, known, key in (
			(_("Same brand and model number"), by_model, model),
			(_("Same name"), by_name, name),
		):
			for twin in known.get(key, ()):
				mark = twin["product"] or twin["line"]
				if mark not in seen:
					seen.add(mark)
					likely.append({**twin, "why": why})
		if likely:
			found[row["line"]] = _for_the_page(likely[:MOST])
		# The rows below are compared with this one too.
		twin = {"product": "", "item": "", "line": row["line"], "label": cstr(row.get("product_name"))}
		keep(by_model, model, twin)
		keep(by_name, name, twin)
	return found


def _name_key(name):
	key = plain(name)
	return key if len(key) >= SHORTEST_NAME else None


def _model_key(brand, manufacturer_model):
	"""A brand is a record's name, which the database finds whatever its capitals."""
	brand, model = cstr(brand).strip().casefold(), plain(manufacturer_model)
	return (brand, model) if brand and len(model) >= SHORTEST_MODEL else None


def _with_barcode(barcode):
	"""Products and stock items that carry this barcode."""
	from cetech_pim.services.check_in import same_goods

	digits = re.sub(r"\D", "", cstr(barcode))
	if len(digits) < 8:
		return []
	# ERPNext's Items by their barcode, each as its product where it belongs to one.
	rows = [row for row in same_goods(barcode=digits) if row["product"] or row["item"]]
	# A product started from photos keeps the barcode of its pack with those photos.
	ways = check_in_measures.ways_to_write(digits)
	for column in ("pack_barcode", "read_barcode"):
		for product in frappe.get_all(
			"PIM Check In",
			filters={column: ["in", ways], "product_model": ["is", "set"]},
			pluck="product_model",
			order_by="creation asc",
			limit=MOST,
		):
			rows.append(
				{
					"product": product,
					"item": "",
					"label": frappe.db.get_value(PRODUCT, product, "product_name"),
				}
			)
	return rows


def _may_open(rows):
	"""Without the products this person may not open. A stock item is named by its code and name only."""
	products = [row["product"] for row in rows if row["product"]]
	allowed = set(frappe.get_list(PRODUCT, filters={"name": ["in", products or [""]]}, pluck="name", limit=0))
	return [row for row in rows if not row["product"] or row["product"] in allowed]


def _for_the_page(rows):
	"""Each product with the PIM code of its first version and the name of its kind."""
	for row in rows:
		row["code"], row["kind"] = "", ""
		if not row["product"]:
			continue
		codes = frappe.get_all(
			"PIM SKU",
			filters={"product_model": row["product"], "enabled": 1, "sku_code": ["is", "set"]},
			pluck="sku_code",
			order_by="creation asc",
			limit=1,
		)
		row["code"] = codes[0] if codes else ""
		family = frappe.db.get_value(PRODUCT, row["product"], "product_family")
		row["kind"] = frappe.db.get_value("PIM Product Family", family, "family_name") or "" if family else ""
	return rows
