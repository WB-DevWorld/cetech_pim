# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The screen where a person accepts, changes or refuses each proposed value.

An accepted value becomes ordinary draft content on the product, in the records a person would
fill in by hand: the product's text in its language (PIM Localized Content), a specification
line on the product, or, where the PIM holds Google's categories, the product's Google category
as proposed (lane 5's `google_categories.propose`, which a person then confirms). It goes on
through review and approval as any change does. Each write runs under the person's own
permissions and the product's own rules, so the locks hold:
- text cannot change while the product waits for review or approval (`content.py`);
- specifications change only while the product is in Draft or Enrichment (`review.py`).

A value marked for a specialist is accepted, or changed, only by a PIM Manager, with a note.
An Editor may refuse it. A text marked in one language is marked in the other as well
(`marked_risk`), and a person's own text in Change is checked the same way: when it names a
rating, a chemical, a safety fact or a certificate, a Manager accepts it, and the message names
the words. The window keeps the typed text until the server has accepted it.

A long description is shown formatted, as its text editor on the product shows it (tags the PIM
does not allow are taken out first); every other text is plain, and tags are taken out of it
before it is shown or put on the product.
"""

import frappe
import nh3
from frappe import _
from frappe.utils import cint, cstr, flt, get_fullname, getdate, now_datetime

from cetech_pim.pim.doctype.pim_ai_run.pim_ai_run import WRITER_FLAG
from cetech_pim.services import evidence as evidence_service
from cetech_pim.services import value_source
from cetech_pim.services.ai import in_source, prompts, risk
from cetech_pim.services.ai.proposals import (
	CHOICE_SEPARATOR,
	CONTENT_FIELDS,
	GOOGLE,
	OTHER_LANGUAGE,
	PLAIN_TARGETS,
	PROPOSAL,
	RICH_TARGETS,
	SPEC,
	choice_labels,
	plain_of,
	question_label,
	typed_value,
)
from cetech_pim.services.ai.settings import is_specialist, may_decide
from cetech_pim.services.content import IN_REVIEW_STATES
from cetech_pim.services.description_html import TEXT_TAGS
from cetech_pim.services.review import EDITABLE_STATES, may_send_back

ACCEPT = "accept"
CHANGE = "change"
REFUSE = "refuse"
WAITING = "Waiting"
LONGEST_NOTE = 1000
# Data fields on PIM Localized Content and on a specification line.
SHORT_FIELDS = frozenset({"title", "seo_title"})
SHORT_LENGTH = 140
# What a formatted long description may hold on the proposal page: paragraphs, lists, emphasis,
# headings and tables. No picture, link or style: nothing is loaded from elsewhere.
RICH_TAGS = TEXT_TAGS | {"b", "i", "h5", "h6", "div", "span"}


def rich_html(text):
	"""A long description as formatted text, with only the tags above and no attributes."""
	return nh3.clean(cstr(text), tags=set(RICH_TAGS), attributes={}, link_rel=None)


def marked_risk(doc, item):
	"""A value's mark for a specialist: its own, or that of the same text in the other language."""
	if item.risk:
		return item.risk
	other = OTHER_LANGUAGE.get(item.target)
	if not other:
		return ""
	return next((row.risk for row in doc.get("values") or [] if row.target == other and row.risk), "")


# ---------------------------------------------------------------- what the screen shows


@frappe.whitelist()
def proposal_view(proposal):
	doc = _proposal(proposal)
	product = frappe.db.get_value(
		"PIM Product Model", doc.product_model, ["name", "product_name", "editorial_state"], as_dict=True
	)
	state = product.editorial_state or "Draft"
	locks = _locks(state, doc.product_model)
	deciding = may_decide()
	specialist = is_specialist()
	evidence = _evidence_rows(doc)
	# Whether a suggested specification's words are in the sources it names (D72, `in_source`).
	texts = in_source.texts_of(list(evidence))
	attributes = prompts.proposable_attributes(doc.product_model)
	by_name = {attribute["attribute"]: attribute for attribute in attributes.values()}
	rows = []
	for value in doc.get("values") or []:
		lock = _lock_for(value, locks)
		marked = marked_risk(doc, value)
		rich = value.target in RICH_TARGETS
		current = _current(doc.product_model, value)
		takes = by_name.get(value.attribute) or {}
		final = (
			_shown(value, value.final_value, value.final_unit, takes) if value.decision != "Refused" else ""
		)
		rows.append(
			{
				"row": value.name,
				"label": value.label,
				"target": value.target,
				"language": value.locale or "",
				"proposed": _shown(value, value.proposed_value, value.proposed_unit, takes),
				"proposed_value": plain_of(value.proposed_value)
				if value.target in PLAIN_TARGETS
				else cstr(value.proposed_value),
				"proposed_unit": value.proposed_unit or "",
				# A long description is shown and changed formatted, as its box on the product is a
				# text editor; the server has taken out every tag it does not allow.
				"rich": rich,
				"proposed_html": rich_html(value.proposed_value) if rich else "",
				"current_html": rich_html(current) if rich else "",
				"final_html": rich_html(value.final_value) if rich and final else "",
				"is_long": value.target
				in (
					"long_description",
					"long_description_fr",
					"short_description",
					"short_description_fr",
					"meta_description",
				)
				or (value.target == SPEC and _data_type(value.attribute) == "Long Text"),
				"takes_unit": value.target == SPEC and _data_type(value.attribute) == "Measurement",
				"current": current,
				"evidence": [evidence[name] for name in cstr(value.evidence).split(",") if name in evidence],
				"not_found": value.target == SPEC
				and (value.decision or WAITING) == WAITING
				and in_source.not_found(
					_shown(value, value.proposed_value, None, takes),
					cstr(value.evidence).split(","),
					texts,
				),
				"risk": risk.label(marked),
				"decision": value.decision or WAITING,
				"final": final,
				"decided_by": get_fullname(value.decided_by) if value.decided_by else "",
				"decided_on": cstr(value.decided_on or ""),
				"note": value.note or "",
				"lock": lock,
				"may_accept": deciding and not lock and (specialist or not marked),
				"may_refuse": deciding,
			}
		)
	return {
		"proposal": doc.name,
		"status": doc.status,
		"product": product.name,
		"product_name": product.product_name,
		"stage": _(state),
		"approved_note": _(
			"This product is approved. An accepted value changes it, and it then needs review and approval again."
		)
		if state == "Approved"
		else "",
		"locks": [message for message in locks.values() if message],
		"may_decide": deciding,
		"is_specialist": specialist,
		"values": rows,
		"questions": [
			# The label is worked out again from what the question is about, so a proposal kept
			# before the PIM named it in its own words reads the same as a new one.
			{
				"label": question_label(question.target, attributes) if question.target else question.label,
				"question": question.question,
			}
			for question in doc.get("questions") or []
		],
		"waiting": sum(1 for row in rows if row["decision"] == WAITING),
		"provider": doc.provider,
		"model": doc.model,
		"prompt": f"{doc.prompt_name} {doc.prompt_version}",
	}


def _proposal(proposal):
	if not proposal or not frappe.db.exists(PROPOSAL, proposal):
		frappe.throw(_("This proposal is no longer there. Reload the page."), frappe.ValidationError)
	doc = frappe.get_doc(PROPOSAL, proposal)
	if not frappe.has_permission(PROPOSAL, "read", doc=doc):
		frappe.throw(
			_("Your login may not open this proposal. Ask a PIM Manager if it should."),
			frappe.PermissionError,
		)
	return doc


def _locks(state, product=None):
	text = ""
	specs = ""
	if state in IN_REVIEW_STATES and may_send_back(state, product):
		# The person reading may send it back at this stage, so is told to (W53).
		text = _(
			"This product is at the stage {0}, so its text cannot be changed now: someone is reading it for review or approval. To change it, send it back with Actions > Request Changes on the product; a text can be accepted here once it is in Enrichment."
		).format(_(state))
		specs = _(
			"This product is at the stage {0}, so its specifications cannot be changed now. To change them, send it back with Actions > Request Changes on the product; a specification can be accepted here once it is in Enrichment."
		).format(_(state))
	elif state in IN_REVIEW_STATES:
		# Who sends it back: the Reviewer while it waits for review, a Manager once it is reviewed.
		who = _("A PIM Reviewer") if state == "Ready for Review" else _("A PIM Manager")
		text = _(
			"This product is at the stage {0}, so its text cannot be changed now: someone is reading it for review or approval. {1} sends it back with Actions > Request Changes on the product; a text can be accepted here once it is in Enrichment."
		).format(_(state), who)
		specs = _(
			"This product is at the stage {0}, so its specifications cannot be changed now. {1} sends it back with Actions > Request Changes on the product; a specification can be accepted here once it is in Enrichment."
		).format(_(state), who)
	elif state not in EDITABLE_STATES:
		specs = _(
			"This product is at the stage {0}, so its specifications cannot be changed now. A PIM Manager reopens it with Actions > Reopen; a specification can be accepted here once it is in Enrichment."
		).format(_(state))
	return {"text": text, "specs": specs}


def _lock_for(value, locks):
	if value.target == SPEC:
		return locks["specs"]
	if value.target in CONTENT_FIELDS:
		return locks["text"]
	return ""


def _evidence_rows(doc):
	names = set()
	for value in doc.get("values") or []:
		names.update(name for name in cstr(value.evidence).split(",") if name)
	rows = {}
	for row in frappe.get_all(
		evidence_service.DOCTYPE,
		filters={"name": ["in", list(names) or [""]]},
		fields=["name", "kind", "summary", "text", "source", "file_url"],
	):
		rows[row.name] = {
			"name": row.name,
			"kind": _(row.kind),
			"summary": evidence_service.shown_summary(row),
			"source": row.source or "",
			"picture_url": row.file_url if row.kind == evidence_service.PICTURE else "",
		}
	return rows


def _data_type(attribute):
	return frappe.db.get_value("PIM Attribute", attribute, "data_type") if attribute else ""


def _shown(value, text, unit=None, takes=None):
	text = cstr(text)
	if value.target == GOOGLE and text:
		path = _google_path(text)
		return f"{path} ({text})" if path else text
	if value.target == SPEC:
		return f"{choice_labels(takes or {}, text)} {cstr(unit)}".strip()
	if value.target in PLAIN_TARGETS:
		# A proposal kept before tags were taken out of plain text reads as text too.
		return plain_of(text)
	return text


def _google_path(category_id):
	doctype = prompts.google_category_doctype()
	if not doctype:
		return ""
	meta = frappe.get_meta(doctype)
	fields = [df.fieldname for df in meta.fields if df.fieldtype in ("Data", "Small Text", "Text")]
	path_field = next((f for f in fields if "path" in f and "fr" not in f), fields[0] if fields else None)
	return cstr(frappe.db.get_value(doctype, category_id, path_field)) if path_field else ""


def _current(product, value):
	"""What the product holds now, for the same place, to show beside the proposal."""
	if value.target in CONTENT_FIELDS:
		return cstr(
			frappe.db.get_value(
				"PIM Localized Content",
				{"product_model": product, "locale": value.locale},
				CONTENT_FIELDS[value.target],
			)
			or ""
		)
	if value.target == SPEC:
		return ", ".join(
			words
			for words in frappe.get_all(
				"PIM Product Attribute Value",
				filters={"parent": product, "parenttype": "PIM Product Model", "attribute": value.attribute},
				pluck="display_value",
				order_by="idx asc",
			)
			if words
		)
	if value.target == GOOGLE and frappe.get_meta("PIM Product Model").has_field("google_category"):
		current = frappe.db.get_value("PIM Product Model", product, "google_category")
		if current:
			path = _google_path(current)
			return f"{path} ({current})" if path else cstr(current)
	return ""


# ---------------------------------------------------------------- deciding


@frappe.whitelist()
def decide(proposal, row, decision, value=None, unit=None, note=None):
	"""Accept, change or refuse one proposed value. Returns the screen's new state."""
	if not may_decide():
		frappe.throw(
			_("Your login may not decide on proposed values. A PIM Editor or a PIM Manager does."),
			frappe.PermissionError,
		)
	decision = cstr(decision).strip().lower()
	if decision not in (ACCEPT, CHANGE, REFUSE):
		frappe.throw(_("Choose Accept, Change or Refuse."), frappe.ValidationError)
	frappe.db.get_value(PROPOSAL, proposal, "name", for_update=True)
	doc = _proposal(proposal)
	item = next((value_row for value_row in doc.get("values") or [] if value_row.name == row), None)
	if not item:
		frappe.throw(_("This value is no longer in the proposal. Reload the page."), frappe.ValidationError)
	if (item.decision or WAITING) != WAITING:
		frappe.throw(
			_("This value was already decided by {0}. Reload the page to see it.").format(
				get_fullname(item.decided_by) if item.decided_by else _("someone")
			),
			frappe.ValidationError,
		)
	note = cstr(note).strip()[:LONGEST_NOTE]
	if decision == REFUSE:
		item.decision = "Refused"
	else:
		final_value = cstr(item.proposed_value if decision == ACCEPT else value).strip()
		if item.target in PLAIN_TARGETS:
			# The box on the product is plain: it never receives a tag, from the provider or typed.
			final_value = plain_of(final_value)
		final_unit = cstr(item.proposed_unit if decision == ACCEPT else (unit or item.proposed_unit)).strip()
		if not final_value:
			frappe.throw(_("Write the value, or refuse it."), frappe.ValidationError)
		kind = marked_risk(doc, item)
		found = ""
		if decision == CHANGE and not kind and item.target != SPEC:
			# The person's own words are checked as the provider's are.
			kind, found = risk.text_risk_found(plain_of(final_value))
		if kind and not is_specialist():
			if found:
				frappe.throw(
					_(
						'Your text names {0} ({1}), so a PIM Manager has to accept it, with a note. Take "{1}" out of your text, or ask a PIM Manager to accept it.'
					).format(_(risk.named(kind)), found),
					frappe.PermissionError,
				)
			frappe.throw(
				_(
					"This value is for a specialist ({0}), so an Editor alone cannot accept it. A PIM Manager accepts it, with a note; you may refuse it."
				).format(risk.label(kind) or kind),
				frappe.PermissionError,
			)
		if kind and not note:
			if found:
				frappe.throw(
					_(
						"Your text names {0} ({1}), so it needs a note. Write in Note why it is right, for example where on the label or in which document it was read."
					).format(_(risk.named(kind)), found),
					frappe.ValidationError,
				)
			frappe.throw(
				_(
					"Write a note on why this value is right, for example where on the label or in which document it was read."
				),
				frappe.ValidationError,
			)
		changed = decision == CHANGE and (final_value, final_unit) != (
			cstr(item.proposed_value).strip(),
			cstr(item.proposed_unit).strip(),
		)
		with value_source.said_by(value_source.of_proposal(doc.product_model, item.evidence, changed)):
			item.written_to = _write(doc, item, final_value, final_unit)
		item.final_value = final_value
		item.final_unit = final_unit or None
		item.decision = "Accepted" if decision == ACCEPT else "Changed and accepted"
	item.decided_by = frappe.session.user
	item.decided_on = now_datetime()
	item.note = note
	doc.values_waiting = sum(
		1 for value_row in doc.get("values") or [] if (value_row.decision or WAITING) == WAITING
	)
	if not doc.values_waiting:
		doc.status = "All decided"
	doc.flags[WRITER_FLAG] = True
	doc.save(ignore_permissions=True)
	return proposal_view(doc.name)


def _write(doc, item, value, unit):
	"""Put one value on the product, as a person would by hand. Returns the record written."""
	product = doc.product_model
	state = frappe.db.get_value("PIM Product Model", product, "editorial_state") or "Draft"
	lock = _lock_for(item, _locks(state, product))
	if lock:
		frappe.throw(lock, frappe.ValidationError)
	if item.target in CONTENT_FIELDS:
		return _write_text(product, item, value)
	if item.target == SPEC:
		return _write_specification(product, item, value, unit)
	if item.target == GOOGLE:
		return _write_google(product, doc, value)
	frappe.throw(_("This value has no place on the product. Refuse it."), frappe.ValidationError)


def _write_text(product, item, value):
	fieldname = CONTENT_FIELDS[item.target]
	if fieldname in SHORT_FIELDS and len(value) > SHORT_LENGTH:
		frappe.throw(
			_("{0} can have at most {1} characters; this one has {2}. Shorten it with Change.").format(
				item.label, SHORT_LENGTH, len(value)
			),
			frappe.ValidationError,
		)
	locale = item.locale or prompts.FRENCH
	name = frappe.db.get_value("PIM Localized Content", {"product_model": product, "locale": locale}, "name")
	if name:
		content = frappe.get_doc("PIM Localized Content", name)
	else:
		content = frappe.new_doc("PIM Localized Content")
		content.product_model = product
		content.locale = locale
	content.set(fieldname, value)
	content.save()
	return content.name


def _write_specification(product, item, value, unit):
	attribute = frappe.db.get_value(
		"PIM Attribute",
		item.attribute,
		["name", "attribute_code", "attribute_name", "data_type"],
		as_dict=True,
	)
	if not attribute:
		frappe.throw(
			_("This specification is no longer in the PIM. Refuse the value."), frappe.ValidationError
		)
	offered = prompts.proposable_attributes(product).get(attribute.attribute_code or attribute.name)
	if not offered:
		frappe.throw(
			_(
				"{0} is no longer a specification of this product's family, so it cannot be put on the product."
			).format(attribute.attribute_name),
			frappe.ValidationError,
		)
	checked = typed_value(offered, value, unit)
	if checked.get("error"):
		frappe.throw(_("{0}: {1}").format(attribute.attribute_name, checked["error"]), frappe.ValidationError)
	doc = frappe.get_doc("PIM Product Model", product)
	held = [row for row in doc.get("attribute_values") or [] if row.attribute == attribute.name]
	if attribute.data_type == "Multi Select":
		chosen = [
			offered["options"][code.strip()]["name"] for code in checked["value"].split(CHOICE_SEPARATOR)
		]
		for row in held:
			if row.value_option not in chosen:
				doc.remove(row)
		for option in chosen:
			if option not in [row.value_option for row in held]:
				doc.append("attribute_values", {"attribute": attribute.name, "value_option": option})
		doc.save()
		return doc.name
	line = held[0] if held else None
	if line is None:
		line = doc.append("attribute_values", {"attribute": attribute.name})
	_set_line(line, attribute.data_type, checked, offered)
	doc.save()
	return doc.name


def _set_line(line, data_type, checked, offered):
	value = checked["value"]
	if data_type == "Text":
		line.value_text = value
	elif data_type == "Long Text":
		line.value_long_text = value
	elif data_type == "Integer":
		line.value_integer = cint(value)
	elif data_type == "Decimal":
		line.value_decimal = flt(value)
	elif data_type == "Boolean":
		line.value_boolean = 1 if value == "Yes" else 0
	elif data_type == "Date":
		line.value_date = getdate(value)
	elif data_type == "Select":
		line.value_option = offered["options"][value]["name"]
	elif data_type == "Measurement":
		line.measurement_value = flt(value)
		line.measurement_uom = checked["unit"]
	elif data_type == "URL":
		line.value_url = value


def _write_google(product, doc, category_id):
	if not prompts.google_category_doctype():
		frappe.throw(
			_(
				"The PIM does not hold Google's categories yet, so this value cannot be put on the product. Refuse it for now."
			),
			frappe.ValidationError,
		)
	from cetech_pim.services import google_categories

	# Lane 5a's interface: the source is "AI proposal"; a person still confirms it on the product,
	# and a category a person confirmed is kept.
	answer = google_categories.propose(product, category_id, "AI proposal")
	if isinstance(answer, dict) and answer.get("state") == "Confirmed" and not answer.get("changed"):
		if cstr(answer.get("google_category")) != cstr(category_id):
			frappe.throw(
				_(
					"A person has already confirmed this product's Google category, so the proposal is not taken. Refuse it, or change the category on the product itself."
				),
				frappe.ValidationError,
			)
	return product
