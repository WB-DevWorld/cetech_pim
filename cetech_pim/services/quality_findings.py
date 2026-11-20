# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Read open quality findings for one saved product.

Called when the product form opens. This does not evaluate rules, save the
product, advance a revision, or change a quality issue.
"""

import frappe
from frappe import _

from cetech_pim.services.quality_presentation import (
	FETCH_LIMIT,
	LINK_DOCTYPES,
	collect_references,
	present_findings,
)

PRODUCT = "PIM Product Model"
ISSUE = "PIM Quality Issue"


@frappe.whitelist()
def get_open_product_findings(product_model: str):
	product_model = (product_model or "").strip()
	if not product_model:
		frappe.throw(_("A product is required."), frappe.ValidationError)
	if not frappe.has_permission(PRODUCT, "read"):
		frappe.throw(
			_("Your login may not open this product. Ask a PIM Manager if it should."), frappe.PermissionError
		)
	if not frappe.db.exists(PRODUCT, product_model):
		frappe.throw(_("Product {0} was not found.").format(product_model), frappe.DoesNotExistError)
	if not frappe.has_permission(PRODUCT, "read", doc=product_model):
		frappe.throw(
			_("Your login may not open this product. Ask a PIM Manager if it should."), frappe.PermissionError
		)
	if not frappe.has_permission(ISSUE, "read"):
		frappe.throw(_("Not permitted to read quality findings."), frappe.PermissionError)

	rows = frappe.get_list(
		ISSUE,
		filters={
			"entity_doctype": PRODUCT,
			"entity_name": product_model,
			"status": "Open",
		},
		fields=[
			"severity",
			"message",
			"blocks_readiness",
			"fieldname",
			"attribute",
			"finding_key",
		],
		order_by="last_seen desc",
		limit_page_length=FETCH_LIMIT + 1,
	)
	plain = [dict(row) for row in rows]
	capped = len(plain) > FETCH_LIMIT
	if capped:
		plain = plain[:FETCH_LIMIT]
	return present_findings(plain, _context(product_model, plain), fetch_capped=capped)


def _context(product_model, rows):
	refs = collect_references(rows)
	readable = set()
	creatable = set()
	for doctype in LINK_DOCTYPES:
		if frappe.has_permission(doctype, "read"):
			readable.add(doctype)
		if frappe.has_permission(doctype, "create"):
			creatable.add(doctype)
	return {
		"product_model": product_model,
		"content_by_locale": _content(product_model, refs, readable),
		"sku_names": _skus(product_model, refs, readable),
		"media_assets": _known("PIM Media Asset", refs["media_assets"], readable),
		"media_roles": _known("PIM Media Role", refs["media_roles"], readable),
		"document_roles": _document_roles(),
		"picture_roles": _picture_roles(),
		"video_roles": _video_roles(),
		"categories": _known("PIM Category", refs["categories"], readable),
		"applications": _known("PIM Application", refs["applications"], readable),
		"readable": readable,
		"creatable": creatable,
	}


def _document_roles():
	"""The kinds of media that are a document and nothing else: a manual, a datasheet, a certificate.

	The product page adds one of these in one step (Documents and videos > Add a document), so a
	finding that one is missing points there.
	"""
	return set(
		frappe.get_all(
			"PIM Media Role",
			filters={"enabled": 1, "allows_document": 1, "allows_image": 0, "allows_video": 0},
			pluck="name",
		)
	)


def _picture_roles():
	"""The kinds of media that are a picture and nothing else, which the Pictures menu adds in one step."""
	from cetech_pim.services.media import picture_kinds

	return {kind.name for kind in picture_kinds()}


def _video_roles():
	"""The kinds of media that take a video, which Documents and videos > Add a video adds in one step."""
	from cetech_pim.services.media import video_kinds

	return {kind.name for kind in video_kinds()}


def _content(product_model, refs, readable):
	locales = sorted(refs["locales"])
	if not refs["needs_content"] or not locales or "PIM Localized Content" not in readable:
		return {}
	rows = frappe.get_list(
		"PIM Localized Content",
		filters={"product_model": product_model, "locale": ["in", locales]},
		fields=["name", "locale"],
		limit_page_length=len(locales),
	)
	return {
		row.get("locale"): row.get("name")
		for row in rows
		if row.get("locale") in refs["locales"] and row.get("name")
	}


def _skus(product_model, refs, readable):
	if not refs["needs_skus"] or "PIM SKU" not in readable:
		return []
	return frappe.get_list(
		"PIM SKU",
		filters={"product_model": product_model},
		pluck="name",
		limit_page_length=21,
		order_by="creation asc",
	)


def _known(doctype, names, readable):
	wanted = sorted(name for name in names if name)
	if not wanted or doctype not in readable:
		return set()
	found = frappe.get_list(
		doctype,
		filters={"name": ["in", wanted]},
		pluck="name",
		limit_page_length=len(wanted),
	)
	return set(found)
