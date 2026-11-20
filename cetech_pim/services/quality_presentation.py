# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Turn stored quality findings into a bounded, read-only correction list.

Nothing in this module reads or writes the database. The caller supplies the
open rows and only those related records the current user is allowed to see.
"""

from __future__ import annotations

import re

FINDING_LIMIT = 20
FETCH_LIMIT = 100
MAX_MESSAGE = 500

SEVERITY_RANK = {"Blocking": 0, "Error": 1, "Warning": 2, "Info": 3}

COPY_FIELDS = frozenset({"title", "short_description", "long_description", "seo_title", "meta_description"})

LINK_DOCTYPES = (
	"PIM Localized Content",
	"PIM Product Media",
	"PIM Media Asset",
	"PIM Media Role",
	"PIM SKU",
	"PIM Sellable Offer",
	"PIM Category",
	"PIM Application",
)

LOCALE_RE = re.compile(r"^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})?$")
ROLE_RE = re.compile(r"^[a-z0-9_]{1,64}$")
NAME_RE = re.compile(r"^[^\x00-\x1f<>\"'\\]{1,140}$")
SEVERITY_RE = re.compile(r"^[A-Za-z][A-Za-z ]{0,30}$")


def collect_references(rows):
	"""Name the related records a presentation pass may look up. No I/O."""
	refs = {
		"locales": set(),
		"needs_content": False,
		"needs_skus": False,
		"media_assets": set(),
		"media_roles": set(),
		"categories": set(),
		"applications": set(),
	}
	for row in rows or []:
		if not isinstance(row, dict):
			continue
		fieldname = row.get("fieldname") or ""
		key = row.get("finding_key") or ""
		if fieldname in COPY_FIELDS:
			refs["needs_content"] = True
			locale, sep, rest = str(key).partition(":")
			if sep and rest == fieldname and _locale(locale):
				refs["locales"].add(locale)
		elif fieldname == "media_asset":
			name = _name(key)
			if name:
				refs["media_assets"].add(name)
		elif fieldname == "media_role":
			name = _name(key)
			if name:
				refs["media_roles"].add(name)
		elif fieldname == "primary_category" and key != "primary_category":
			name = _name(key)
			if name:
				refs["categories"].add(name)
		elif fieldname == "applications":
			name = _name(key)
			if name:
				refs["applications"].add(name)
		elif key in ("active_sku", "sellable_offer") or fieldname == "variant_values":
			refs["needs_skus"] = True
	return refs


def present_findings(rows, context, fetch_capped=False):
	"""Return at most FINDING_LIMIT findings, most severe first."""
	context = context or {}
	prepared = []
	for row in rows or []:
		if not isinstance(row, dict):
			continue
		message = _message(row.get("message"))
		if not message:
			continue
		severity = _severity(row.get("severity"))
		prepared.append(
			{
				"severity": severity,
				"message": message,
				"blocks_readiness": 1 if _flag(row.get("blocks_readiness")) else 0,
				"destination": destination_for(row, context),
				"_rank": SEVERITY_RANK.get(severity, len(SEVERITY_RANK)),
			}
		)
	prepared.sort(key=lambda item: (item["_rank"], item["message"]))
	truncated = bool(fetch_capped or len(prepared) > FINDING_LIMIT)
	shown = []
	for item in prepared[:FINDING_LIMIT]:
		item.pop("_rank", None)
		shown.append(item)
	return {
		"product_model": _name(context.get("product_model")) or "",
		"findings": shown,
		"truncated": truncated,
	}


def destination_for(row, context):
	"""A constrained route, or a same-form instruction when the fix is on the product."""
	fieldname = row.get("fieldname") or ""
	key = row.get("finding_key") or ""
	if fieldname in COPY_FIELDS:
		return _copy_destination(fieldname, key, context)
	if fieldname == "media":
		return _media_destination(key, context)
	if fieldname == "media_asset":
		return _known_form(key, context, "media_assets", "PIM Media Asset", "Open the media asset")
	if fieldname == "media_role":
		return _known_form(key, context, "media_roles", "PIM Media Role", "Open the media role")
	if key == "active_sku":
		return _sku_destination(context, empty_label="Add a SKU", list_label="Open SKUs for this product")
	if key == "sellable_offer":
		return _offer_destination(context)
	if fieldname == "primary_category" and key == "primary_category":
		return _here("Set the primary category on this product")
	if fieldname == "primary_category":
		return _known_form(key, context, "categories", "PIM Category", "Open the category")
	if fieldname == "applications":
		return _known_form(key, context, "applications", "PIM Application", "Open the product use")
	if fieldname == "variant_values":
		return _sku_destination(context, empty_label="Add a SKU", list_label="Enter it on each SKU")
	if fieldname == "manufacturer_model":
		return _here("Enter the manufacturer model on this product, or tick Has No Manufacturer Model")
	if fieldname == "product_family":
		return _here("Ask a PIM Manager to add attributes to this family")
	if row.get("attribute"):
		return _here("Enter the specification on this product")
	return _here("Review this on the product")


def _copy_destination(fieldname, key, context):
	locale, sep, rest = str(key).partition(":")
	product = _name(context.get("product_model"))
	if not sep or rest != fieldname or not _locale(locale) or not product:
		return _here("Correct the copy for this product")
	existing = (context.get("content_by_locale") or {}).get(locale)
	if existing and _allowed(context, "readable", "PIM Localized Content"):
		return _form("PIM Localized Content", existing, "Open localized content")
	if _allowed(context, "creatable", "PIM Localized Content"):
		return _new(
			"PIM Localized Content",
			{"product_model": product, "locale": locale},
			"Add localized content",
		)
	if _allowed(context, "readable", "PIM Localized Content"):
		return _list(
			"PIM Localized Content",
			{"product_model": product},
			"Open localized content",
		)
	return _here("Correct the copy for this product")


def _media_destination(key, context):
	product = _name(context.get("product_model"))
	if not product:
		return _here("Add the required Product Media on this product")
	role = ""
	text = str(key or "")
	if text.startswith("media:"):
		candidate = text[len("media:") :]
		if ROLE_RE.fullmatch(candidate):
			role = candidate
	defaults = {"product_model": product}
	filters = {"product_model": product}
	if role:
		defaults["media_role"] = role
		filters["media_role"] = role
	if _allowed(context, "creatable", "PIM Product Media"):
		if _allowed(context, "creatable", "PIM Media Asset"):
			# The product page adds a picture, a document or a video in one step for someone
			# who may create both records. Everyone else, and a kind that takes both a picture
			# and a document, keeps the Product Media form.
			if role == "primary_image":
				return _here("Use Pictures, Add main picture, at the top of this product")
			if role and role in (context.get("document_roles") or ()):
				return _here("Use Documents and videos, Add a document, at the top of this product")
			if role and role in (context.get("video_roles") or ()):
				return _here("Use Documents and videos, Add a video, at the top of this product")
			if role == "alternate_image":
				return _here("Use Pictures, Add more pictures, at the top of this product")
			if role and role in (context.get("picture_roles") or ()):
				return _here("Use Pictures, Add pictures of another kind, at the top of this product")
		return _new("PIM Product Media", defaults, "Add Product Media")
	if _allowed(context, "readable", "PIM Product Media"):
		return _list("PIM Product Media", filters, "Open Product Media")
	return _here("Add the required Product Media on this product")


def _sku_destination(context, empty_label, list_label):
	product = _name(context.get("product_model"))
	names = [name for name in (context.get("sku_names") or []) if _name(name)]
	if names and _allowed(context, "readable", "PIM SKU"):
		return _list("PIM SKU", {"product_model": product}, list_label) if product else _here(list_label)
	if product and _allowed(context, "creatable", "PIM SKU"):
		return _new("PIM SKU", {"product_model": product}, empty_label)
	if product and _allowed(context, "readable", "PIM SKU"):
		return _list("PIM SKU", {"product_model": product}, list_label)
	return _here("Link an ERPNext Item from a SKU")


def _offer_destination(context):
	names = [name for name in (context.get("sku_names") or []) if _name(name)]
	product = _name(context.get("product_model"))
	if len(names) == 1 and _allowed(context, "readable", "PIM SKU"):
		return _form("PIM SKU", names[0], "Open the SKU")
	if len(names) > 1 and product and _allowed(context, "readable", "PIM SKU"):
		return _list("PIM SKU", {"product_model": product}, "Open SKUs for this product")
	return _here("Add a sellable offer from the SKU")


def _known_form(key, context, bucket, doctype, label):
	name = _name(key)
	known = context.get(bucket) or set()
	if name and name in known and _allowed(context, "readable", doctype):
		return _form(doctype, name, label)
	return _here("Review this on the product")


def _here(label):
	return {"kind": "here", "label": label}


def _form(doctype, name, label):
	safe = _name(name)
	if doctype not in LINK_DOCTYPES or not safe:
		return _here("Review this on the product")
	return {"kind": "form", "doctype": doctype, "name": safe, "label": label}


def _list(doctype, filters, label):
	if doctype not in LINK_DOCTYPES:
		return _here("Review this on the product")
	return {"kind": "list", "doctype": doctype, "filters": _clean(filters), "label": label}


def _new(doctype, defaults, label):
	if doctype not in LINK_DOCTYPES:
		return _here("Review this on the product")
	return {"kind": "new", "doctype": doctype, "defaults": _clean(defaults), "label": label}


def _clean(values):
	cleaned = {}
	for key, value in (values or {}).items():
		if key in ("locale",) and _locale(value):
			cleaned[key] = value
		elif key == "media_role" and isinstance(value, str) and ROLE_RE.fullmatch(value):
			cleaned[key] = value
		elif key in ("product_model", "sku", "name") and _name(value):
			cleaned[key] = _name(value)
	return cleaned


def _allowed(context, bucket, doctype):
	return doctype in (context.get(bucket) or ())


def _message(value):
	if not isinstance(value, str):
		return ""
	text = " ".join(value.split())
	if not text:
		return ""
	if len(text) > MAX_MESSAGE:
		return text[:MAX_MESSAGE].rstrip() + "…"
	return text


def _severity(value):
	if isinstance(value, str) and value in SEVERITY_RANK:
		return value
	if isinstance(value, str) and SEVERITY_RE.fullmatch(value.strip()):
		return value.strip()
	return "Info"


def _flag(value):
	return value in (1, True, "1")


def _locale(value):
	if isinstance(value, str) and LOCALE_RE.fullmatch(value):
		return value
	return None


def _name(value):
	if not isinstance(value, str):
		return None
	text = value.strip()
	if NAME_RE.fullmatch(text):
		return text
	return None
