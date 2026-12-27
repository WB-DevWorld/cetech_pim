# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Evidence a product's write-up may be based on.

One PIM Product Evidence row is one piece of evidence for one product: a picture or a document
of the product (a file the product already has), the shop's present text, or a note typed by
staff. Each row can be left out of a run by unticking Use in Write-ups. Evidence is not product
content: adding or changing it changes nothing on the product and needs no review.

A note can also hold what the AI read from one picture or document, word for word; it then names
that row in Read From. And a product has at most one row of the kind Source text (D72): what its
pack and papers say, put together from those notes, corrected and checked by a person
(`source_text.py`). It is sent to a run only once it is checked, and a change to its words takes
the check away.

Other code adds evidence with `add_evidence` (the store app's catalogue intake adds the shop's
present text this way). The same evidence added twice is one row: the second call returns the
first row's name and changes nothing, so an intake can be run again.
"""

import hashlib

import frappe
from frappe import _
from frappe.utils import cstr, now_datetime

from cetech_pim.services.content import plain_text
from cetech_pim.services.private_papers import refuse_private_paper

DOCTYPE = "PIM Product Evidence"
PICTURE = "Picture"
DOCUMENT = "Document"
SHOP_TEXT = "Shop text"
NOTE = "Note"
SOURCE_TEXT = "Source text"
KINDS = (PICTURE, DOCUMENT, SHOP_TEXT, NOTE, SOURCE_TEXT)
TEXT_KINDS = (SHOP_TEXT, NOTE, SOURCE_TEXT)
FILE_KINDS = (PICTURE, DOCUMENT)
_KIND_NAMES = {
	"picture": PICTURE,
	"image": PICTURE,
	"document": DOCUMENT,
	"shop_text": SHOP_TEXT,
	"shop text": SHOP_TEXT,
	"note": NOTE,
	"source_text": SOURCE_TEXT,
	"source text": SOURCE_TEXT,
}
PICTURE_TYPES = frozenset({"jpg", "jpeg", "png", "webp", "gif"})
DOCUMENT_TYPES = frozenset({"pdf"})
SUMMARY_LENGTH = 120
# A text longer than this is refused: it would take a large share of one product's tokens.
LONGEST_TEXT = 60000
# The same for a source text, in the characters a person reads: its formatting is not counted.
LONGEST_SOURCE_TEXT = 40000
# Set by `source_text.check` while it writes who checked the text and when.
CHECK_FLAG = "pim_source_text_check"


def kind_of(value):
	"""The kind as the record holds it, from a code (`shop_text`) or the label (`Shop text`)."""
	if value in KINDS:
		return value
	kind = _KIND_NAMES.get(cstr(value).strip().lower())
	if not kind:
		frappe.throw(
			_(
				"Evidence is a picture, a document, the shop's present text, a note or the source text; {0} is none of these."
			).format(value),
			frappe.ValidationError,
		)
	return kind


def add_evidence(product, kind, *, text=None, file_url=None, source=None, use_in_write_ups=True):
	"""Add one piece of evidence to a product and return the row's name.

	kind: "picture", "document", "shop_text" or "note" (or the labels Picture, Document, Shop
	text, Note). A shop text or a note takes `text`; a picture or a document takes `file_url`, the
	address of a file on this site attached to the product or to one of its pictures or documents.
	A web address elsewhere is refused: the PIM fetches nothing. Runs under the caller's own
	permissions. Adding the same evidence again returns the existing row and changes nothing.
	"""
	kind = kind_of(kind)
	if not product or not frappe.db.exists("PIM Product Model", product):
		frappe.throw(_("This product does not exist any more. Reload the page."), frappe.ValidationError)
	fields = {
		"doctype": DOCTYPE,
		"product_model": product,
		"kind": kind,
		"source": cstr(source).strip()[:140],
	}
	if kind in TEXT_KINDS:
		if file_url:
			frappe.throw(_("A shop text or a note is text, not a file."), frappe.ValidationError)
		fields["text"] = cstr(text).strip()
	else:
		if text:
			frappe.throw(_("A picture or a document is a file; put words in a note."), frappe.ValidationError)
		file_row = _product_file(product, file_url, kind)
		fields["file"] = file_row.name
		fields["file_url"] = file_row.file_url
		fields["media_asset"] = file_row.get("media_asset")
	fields["content_key"] = content_key(product, kind, fields.get("text"), fields.get("file_url"))
	existing = frappe.db.get_value(
		DOCTYPE, {"product_model": product, "content_key": fields["content_key"]}, "name"
	)
	if existing:
		return existing
	fields["use_in_write_ups"] = 1 if use_in_write_ups else 0
	return frappe.get_doc(fields).insert().name


def content_key(product, kind, text=None, file_url=None):
	"""What makes two pieces of evidence the same: the product, the kind, and the words or the file."""
	words = " ".join(cstr(text).split()).lower()
	raw = "|".join((product, kind, words, cstr(file_url)))
	return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:40]


def _product_file(product, file_url, kind):
	"""The File row behind `file_url`, if it belongs to this product. With the media asset it is placed as."""
	if not file_url:
		frappe.throw(_("Choose the file of the picture or the document."), frappe.ValidationError)
	if cstr(file_url).lower().startswith(("http://", "https://")) and "/files/" not in cstr(file_url):
		frappe.throw(
			_(
				"Only a file kept in the PIM can be evidence. Add the picture or document to the product first."
			),
			frappe.ValidationError,
		)
	rows = frappe.get_all(
		"File",
		filters={"file_url": file_url, "is_folder": 0},
		fields=[
			"name",
			"file_url",
			"file_name",
			"file_type",
			"content_hash",
			"attached_to_doctype",
			"attached_to_name",
		],
		order_by="creation asc",
	)
	if not rows:
		frappe.throw(
			_("The file {0} is not in the PIM. Upload it again.").format(file_url), frappe.ValidationError
		)
	assets = set(_product_assets(product))
	chosen = None
	for row in rows:
		if row.attached_to_doctype == "PIM Product Model" and row.attached_to_name == product:
			chosen = row
			break
		if row.attached_to_doctype == "PIM Media Asset" and row.attached_to_name in assets:
			chosen = row
			break
	if not chosen:
		frappe.throw(_("Add the file from this product's own page."), frappe.ValidationError)
	refuse_private_paper(chosen.content_hash)
	file_type = (chosen.file_type or cstr(chosen.file_name).rpartition(".")[2]).lower()
	allowed = PICTURE_TYPES if kind == PICTURE else DOCUMENT_TYPES
	if file_type not in allowed:
		frappe.throw(
			_("A picture is a JPG, PNG, WebP or GIF file.")
			if kind == PICTURE
			else _("A document is a PDF file."),
			frappe.ValidationError,
		)
	chosen.media_asset = frappe.db.get_value(
		"PIM Media Asset", {"file": chosen.name, "name": ["in", list(assets) or [""]]}, "name"
	)
	return chosen


def _product_assets(product):
	return frappe.get_all("PIM Product Media", filters={"product_model": product}, pluck="media_asset")


def validate_evidence(doc):
	"""On save of an evidence row: what it holds fits its kind, and it says what it is."""
	doc.kind = kind_of(doc.kind)
	if doc.kind == SOURCE_TEXT:
		_validate_source_text(doc)
	elif doc.kind in TEXT_KINDS:
		doc.text = cstr(doc.text).strip()
		if not plain_text(doc.text):
			frappe.throw(_("Write the text of this evidence, or delete it."), frappe.ValidationError)
		if len(doc.text) > LONGEST_TEXT:
			frappe.throw(
				_(
					"This text has {0} characters; at most {1} can be evidence. Keep the part about the product."
				).format(len(doc.text), LONGEST_TEXT),
				frappe.ValidationError,
			)
	elif not doc.file:
		frappe.throw(_("Choose the file of the picture or the document."), frappe.ValidationError)
	if doc.kind in TEXT_KINDS:
		doc.media_asset = None
		doc.file = None
		doc.file_url = None
	previous = doc.get_doc_before_save()
	if previous and (previous.kind != doc.kind or previous.product_model != doc.product_model):
		frappe.throw(
			_("Evidence stays with its product and its kind. Add a new row instead."), frappe.ValidationError
		)
	if previous and (cstr(previous.text) != cstr(doc.text) or previous.file != doc.file):
		doc.content_key = content_key(doc.product_model, doc.kind, doc.text, doc.file_url)
	if not doc.content_key:
		doc.content_key = content_key(doc.product_model, doc.kind, doc.text, doc.file_url)
	if doc.is_new():
		doc.added_by = frappe.session.user
		doc.added_on = now_datetime()
	_keep_or_clear_the_check(doc, previous)
	doc.summary = _summary(doc)


def _validate_source_text(doc):
	"""The one source text of a product: tidy formatted text, not too long."""
	from cetech_pim.services.description_html import length
	from cetech_pim.services.source_text import source_html

	doc.text = source_html(doc.text)
	if not plain_text(doc.text):
		frappe.throw(
			_("Write what the pack and the papers say. Nothing is written yet."), frappe.ValidationError
		)
	if length(doc.text) > LONGEST_SOURCE_TEXT:
		frappe.throw(
			_(
				"The source text has {0} characters; at most {1} are kept. Keep what a customer needs to choose, buy and use the product."
			).format(length(doc.text), LONGEST_SOURCE_TEXT),
			frappe.ValidationError,
		)
	other = frappe.db.get_value(
		DOCTYPE,
		{"product_model": doc.product_model, "kind": SOURCE_TEXT, "name": ["!=", doc.name or ""]},
		"name",
	)
	if other:
		frappe.throw(
			_("This product already has its source text. Change that one on the product's page."),
			frappe.ValidationError,
		)


def _keep_or_clear_the_check(doc, previous):
	"""Who checked a source text and when is written by `source_text.check` and by nothing else.

	A change to the words takes the check away; any other save keeps it as it was.
	"""
	if doc.kind != SOURCE_TEXT:
		doc.checked_by = doc.checked_on = doc.built_from = None
		return
	doc.read_from = None
	if doc.flags.get(CHECK_FLAG):
		return
	same_words = bool(previous) and cstr(previous.text) == cstr(doc.text)
	doc.checked_by = previous.checked_by if same_words else None
	doc.checked_on = previous.checked_on if same_words else None


def _summary(doc):
	if doc.kind in FILE_KINDS:
		name = doc.media_asset and frappe.db.get_value("PIM Media Asset", doc.media_asset, "asset_name")
		name = name or frappe.db.get_value("File", doc.file, "file_name") or doc.file
		return cstr(name)[:SUMMARY_LENGTH]
	return text_summary(doc.text)


def text_summary(text):
	"""The start of a text, cut at the end of a word, for a list."""
	words = plain_text(text)
	if len(words) <= SUMMARY_LENGTH:
		return words
	cut = words[: SUMMARY_LENGTH - 3]
	if " " in cut and not words[SUMMARY_LENGTH - 3].isspace():
		cut = cut.rsplit(" ", 1)[0]
	return cut.rstrip(" ,;:") + "..."


def shown_summary(row):
	"""What a list shows for one row; a text is cut again at a word, for rows kept before that rule."""
	if row.get("kind") in TEXT_KINDS and row.get("text"):
		return text_summary(row.get("text"))
	return cstr(row.get("summary"))


def refuse_deleting_used_evidence(doc):
	"""A row a proposal names stays, so the proposal can still show where its values came from."""
	used = frappe.db.sql(
		"""
		select parent from `tabPIM AI Proposed Value`
		where parenttype = 'PIM AI Proposal' and concat(',', evidence, ',') like %s
		limit 1
		""",
		(f"%,{doc.name},%",),
	)
	if used:
		frappe.throw(
			_(
				"This evidence is named by the proposal {0}, so it stays. Untick Use in Write-ups to leave it out of the next run."
			).format(used[0][0]),
			frappe.ValidationError,
		)


def chosen_evidence(product):
	"""The rows a run sends, oldest first. A source text is among them only once a person has checked it."""
	rows = frappe.get_all(
		DOCTYPE,
		filters={"product_model": product, "use_in_write_ups": 1},
		fields=[
			"name",
			"kind",
			"text",
			"file",
			"file_url",
			"media_asset",
			"source",
			"summary",
			"read_from",
			"checked_on",
			"built_from",
		],
		order_by="creation asc, name asc",
	)
	return [row for row in rows if row.kind != SOURCE_TEXT or row.checked_on]


# ---------------------------------------------------------------- the product page


def _require_product(product, ptype="read"):
	if not product or not frappe.db.exists("PIM Product Model", product):
		frappe.throw(_("This product does not exist any more. Reload the page."), frappe.ValidationError)
	if not frappe.has_permission("PIM Product Model", ptype, doc=product):
		frappe.throw(
			_("Your login may not open this product. Ask a PIM Manager if it should."), frappe.PermissionError
		)


require_product = _require_product


def _require_may_add():
	if not frappe.has_permission(DOCTYPE, "create"):
		frappe.throw(
			_("Your login may not add evidence. A PIM Editor or a PIM Manager adds it."),
			frappe.PermissionError,
		)


@frappe.whitelist()
def product_evidence(product):
	"""The product's evidence, for the Write-up window on the product page."""
	_require_product(product)
	rows = frappe.get_all(
		DOCTYPE,
		filters={"product_model": product},
		fields=[
			"name",
			"kind",
			"summary",
			"text",
			"source",
			"use_in_write_ups",
			"added_by",
			"added_on",
			"file_url",
			"checked_on",
		],
		order_by="creation asc, name asc",
	)
	chosen = 0
	for row in rows:
		row.added_by_name = frappe.utils.get_fullname(row.added_by) if row.added_by else ""
		row.picture_url = row.file_url if row.kind == PICTURE else ""
		row.summary = shown_summary(row)
		if row.kind == SOURCE_TEXT and not row.checked_on:
			# A source text nobody has checked is not sent, whatever its tick says.
			row.summary = _("Not checked yet, so it is not sent: {0}").format(row.summary)
		elif int(row.use_in_write_ups or 0):
			chosen += 1
		row.pop("file_url", None)
		row.pop("text", None)
		row.pop("checked_on", None)
	return {
		"evidence": rows,
		"can_change": bool(
			frappe.has_permission(DOCTYPE, "create") and frappe.has_permission(DOCTYPE, "write")
		),
		"chosen": chosen,
	}


@frappe.whitelist()
def add_product_files(product):
	"""Add each picture and document on the product as evidence. A file already added is left as it is."""
	_require_product(product)
	_require_may_add()
	added = already = 0
	placements = frappe.get_all(
		"PIM Product Media",
		filters={"product_model": product, "enabled": 1},
		fields=["media_asset"],
		order_by="sort_order asc, creation asc",
	)
	for placement in placements:
		asset = frappe.db.get_value(
			"PIM Media Asset",
			placement.media_asset,
			["name", "asset_kind", "source_type", "file", "file_url", "enabled"],
			as_dict=True,
		)
		if (
			not asset
			or not int(asset.enabled or 0)
			or asset.source_type != "Frappe File"
			or not asset.file_url
		):
			continue
		if asset.asset_kind not in ("Image", "Document"):
			continue
		kind = PICTURE if asset.asset_kind == "Image" else DOCUMENT
		key = content_key(product, kind, None, asset.file_url)
		if frappe.db.exists(DOCTYPE, {"product_model": product, "content_key": key}):
			already += 1
			continue
		file_type = (cstr(asset.file_url).rpartition(".")[2] or "").lower()
		if file_type not in (PICTURE_TYPES if kind == PICTURE else DOCUMENT_TYPES):
			continue
		frappe.get_doc(
			{
				"doctype": DOCTYPE,
				"product_model": product,
				"kind": kind,
				"file": asset.file,
				"file_url": asset.file_url,
				"media_asset": asset.name,
				"source": _("This product's own file"),
				"content_key": key,
				"use_in_write_ups": 1,
			}
		).insert()
		added += 1
	return {"added": added, "already": already}


@frappe.whitelist()
def add_note(product, text, source=None):
	"""Add a typed note as evidence."""
	_require_product(product)
	_require_may_add()
	if not plain_text(text):
		frappe.throw(_("Write the note first."), frappe.ValidationError)
	source = cstr(source).strip() or _("Typed by {0}").format(frappe.utils.get_fullname(frappe.session.user))
	return {"evidence": add_evidence(product, NOTE, text=text, source=source)}


@frappe.whitelist()
def set_use_in_write_ups(evidence, use):
	"""Tick or untick one row."""
	if not evidence or not frappe.db.exists(DOCTYPE, evidence):
		frappe.throw(_("This evidence is no longer there. Reload the page."), frappe.ValidationError)
	doc = frappe.get_doc(DOCTYPE, evidence)
	if not frappe.has_permission(DOCTYPE, "write", doc=doc):
		frappe.throw(
			_("Your login may not change evidence. A PIM Editor or a PIM Manager does."),
			frappe.PermissionError,
		)
	doc.use_in_write_ups = 1 if frappe.utils.cint(use) else 0
	doc.save()
	return {"evidence": doc.name, "use_in_write_ups": doc.use_in_write_ups}
