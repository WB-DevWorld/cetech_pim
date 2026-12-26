# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Private papers of a product: proof that it may be sold (D53).

A supplier's invoice, a brand's permission or a test report is neither a document for customers nor
evidence for a write-up. A document placed on a product goes to the shops once a listing is approved,
and evidence is there to be sent to the AI provider. So a paper is a record of its own, which nothing
in the PIM or in another app reads: it is not in the sealed copy and not in `cetech_pim.api`.

The same file cannot be both. It is known by its content, so a second upload does not get round it.
An editor adds papers and sees their own; an invoice says what the goods cost, which most staff may
not see.

A paper belongs to a company (D77): a new one gets the business that owns the product's goods (D31).
A PIM Manager can change it afterwards, for a paper of another company that sells the same product.
Nothing here decides who may see it. Frappe's own User Permissions do: somebody whose login is kept
to one company finds that company's papers and not another's. A paper from before D77 names no
company and is seen as before.
"""

import frappe
from frappe import _
from frappe.permissions import has_user_permission
from frappe.utils import cstr, now_datetime

from cetech_pim.services.items import owner_for

DOCTYPE = "PIM Private Paper"
FILE_TYPES = frozenset({"pdf", "jpg", "jpeg", "png", "webp"})


def validate_paper(doc):
	if not frappe.has_permission("PIM Product Model", "read", doc=doc.product_model):
		frappe.throw(
			_("Your login may not open this product. Ask a PIM Manager if it should."), frappe.PermissionError
		)
	file = _file_of(doc.paper_file)
	if _on_a_product(file.content_hash):
		frappe.throw(
			_(
				"This file is on a product as a picture or a document, where customers can see it. Remove it there first, then add it here."
			),
			frappe.ValidationError,
		)
	doc.content_hash = file.content_hash
	if doc.is_new():
		doc.added_by = frappe.session.user
		doc.added_on = now_datetime()
		_give_company(doc)


def _give_company(doc):
	"""A new paper belongs to the business that owns the product's goods (D31, D77).

	Whatever came with it is replaced: Frappe fills a box called Company with the site's own company
	by itself, which says nothing about these goods. Where nobody owns the goods yet, that stays.
	Frappe asked whether the person may add the paper before the company was known, so it is asked
	again here.
	"""
	owner = owner_for(doc.product_model)
	if not owner or owner == doc.get("company"):
		return
	doc.company = owner
	if not has_user_permission(doc, frappe.session.user):
		frappe.throw(
			_(
				"The goods of this product belong to a company your login is not for. If that is wrong, choose the right Business on the product. Otherwise ask a PIM Manager to add this paper."
			),
			frappe.PermissionError,
		)


def _on_a_product(content_hash):
	assets = frappe.get_all("PIM Media Asset", filters={"content_hash": content_hash}, pluck="name")
	return assets and frappe.db.exists("PIM Product Media", {"media_asset": ["in", assets], "enabled": 1})


def _file_of(address):
	address = cstr(address).strip()
	file = address and frappe.db.get_value(
		"File",
		{"file_url": address, "is_folder": 0},
		["file_name", "file_type", "is_private", "content_hash"],
		as_dict=True,
	)
	if not file or not file.content_hash:
		frappe.throw(_("Upload the file itself. A web address is not kept here."), frappe.ValidationError)
	if not int(file.is_private or 0):
		frappe.throw(
			_("This file was uploaded as public, so anyone could open it. Upload it again as private."),
			frappe.ValidationError,
		)
	if (file.file_type or cstr(file.file_name).rpartition(".")[2]).lower() not in FILE_TYPES:
		frappe.throw(_("Choose a PDF or a picture (JPG, PNG or WebP)."), frappe.ValidationError)
	return file


def refuse_private_paper(content_hash):
	"""Refuse a file kept as a private paper, of whichever product, where customers or the AI would get it."""
	if content_hash and frappe.db.exists(DOCTYPE, {"content_hash": content_hash}):
		frappe.throw(
			_(
				"This file is kept as a private paper, so it cannot be a picture, a document or evidence. If customers may see it, ask a PIM Manager to remove the private paper first."
			),
			frappe.ValidationError,
		)


def keep_file_private(doc, method=None):
	"""Refuse to make the file of a private paper public, for whoever may change the file.

	Before Frappe's own check, which moves the file on the disk.
	"""
	if doc.is_new() or doc.is_folder or int(doc.is_private or 0) or not doc.content_hash:
		return
	if frappe.db.get_value("File", doc.name, "is_private") and frappe.db.exists(
		DOCTYPE, {"content_hash": doc.content_hash}
	):
		frappe.throw(
			_("This file is kept as a private paper, so it stays private. Remove the private paper first."),
			frappe.ValidationError,
		)
