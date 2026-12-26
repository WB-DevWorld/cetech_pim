# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The AI's suggestions as the simple product page shows them (D37): beside the box they are for.

The proposals, their evidence, who may accept what and what is written are those of `decisions`,
which the full form's window uses too. This only says which box each value belongs to, and starts a
write-up from the product's own photos so that nobody has to choose evidence first.
"""

import frappe
from frappe.utils import cstr

from cetech_pim.services import evidence as evidence_service
from cetech_pim.services.ai import decisions, prompts, proposals, waiting
from cetech_pim.services.ai.settings import load_settings, may_decide, may_start_runs

# Where a proposed text has a box on the page: (part, box). The rest is listed under its part.
BOXES = {
	"title": ("words", "text.title"),
	"short_description": ("words", "text.short_description"),
	"long_description": ("words", "text.long_description"),
	"seo_title": ("words", "text.seo_title"),
	"meta_description": ("words", "text.meta_description"),
	proposals.GOOGLE: ("basics", ""),
}


@frappe.whitelist()
def suggestions(product):
	"""What waits for an answer on this product, and whether more can be asked for."""
	evidence_service.require_product(product)
	may_ask = bool(load_settings().enabled) and may_start_runs()
	result = {
		"can_ask": may_ask,
		"writing": may_ask and _being_written(product),
		"waits": "",
		"message": "",
		"proposal": "",
		"rows": [],
		"questions": [],
		# The choice "How should it be done?" beside the page's AI buttons (D72).
		"prompts": prompts.prompts_for(prompts.WRITING_USE) if may_ask else [],
	}
	if result["writing"]:
		result["waits"] = _why_it_waits(product)
	if not may_decide():
		return result
	name = frappe.db.get_value(
		proposals.PROPOSAL, {"product_model": product}, "name", order_by="creation desc"
	)
	if not name:
		result["message"] = "" if result["writing"] else _last_message(product)
		return result
	view = decisions.proposal_view(name)
	attributes = {
		row.name: row.attribute
		for row in frappe.get_all(
			"PIM AI Proposed Value", filters={"parent": name}, fields=["name", "attribute"]
		)
	}
	result["proposal"] = name
	for row in view["values"]:
		if row["decision"] != decisions.WAITING or row["lock"]:
			continue
		if row["target"] == proposals.SPEC:
			part, box = "details", f"details.{attributes[row['row']]}"
		else:
			part, box = BOXES.get(row["target"], ("words", ""))
		result["rows"].append(
			{
				"row": row["row"],
				"part": part,
				"box": box,
				"label": row["label"],
				"value": row["proposed"],
				"html": row["proposed_html"],
				"current": row["current"],
				"read_from": [
					{"label": source["source"] or source["summary"], "picture": source["picture_url"]}
					for source in row["evidence"]
				],
				"risk": row["risk"],
				# Its words are in none of the sources it names: the page says so (D72).
				"not_found": bool(row["not_found"]),
				"may_use": row["may_accept"],
				"needs_note": bool(row["risk"]),
			}
		)
	if result["rows"]:
		result["questions"] = [row["question"] for row in view["questions"]]
	return result


def google_waiting(product):
	"""The Google category the newest proposal for this product gives, while nobody has answered it."""
	if not may_decide():
		return []
	name = frappe.db.get_value(
		proposals.PROPOSAL, {"product_model": product}, "name", order_by="creation desc"
	)
	return frappe.get_all(
		"PIM AI Proposed Value",
		filters={"parent": name or "", "target": proposals.GOOGLE, "decision": decisions.WAITING},
		pluck="proposed_value",
	)


@frappe.whitelist(methods=["POST"])
def ask(product, prompt=None, extra_instructions=None):
	"""Write suggestions from everything the product has: its pictures, documents and notes.

	``prompt`` and ``extra_instructions`` are what the person chose and typed under "How should it
	be done?"; they are added after the fixed rules (D72).
	"""
	evidence_service.add_product_files(product)
	proposals.start_write_up(product, prompt, extra_instructions)
	return suggestions(product)


@frappe.whitelist(methods=["POST"])
def answer(product, proposal, row, use, note=None):
	"""Use one suggested value, or leave it out. Gives the page back as it now stands."""
	from cetech_pim.services import simple

	decisions.decide(
		proposal, row, decisions.ACCEPT if frappe.utils.cint(use) else decisions.REFUSE, note=cstr(note)
	)
	return {"product": simple.product(product), "suggestions": suggestions(product)}


def _being_written(product):
	return bool(
		frappe.db.sql(
			"""
			select 1 from `tabPIM AI Run Product` row
			join `tabPIM AI Run` run on run.name = row.parent
			where row.product_model = %s and row.status = 'Waiting' and row.local_text is null
				and run.prompt_name = %s
				and run.status in ('Waiting', 'Running', 'Waiting for the provider')
			limit 1
			""",
			(product, prompts.WRITE_UP),
		)
	)


def _why_it_waits(product):
	"""Said while a run for this product waits for the provider and is tried again by itself."""
	waits = frappe.db.sql(
		"""
		select 1 from `tabPIM AI Run Product` row
		join `tabPIM AI Run` run on run.name = row.parent
		where row.product_model = %s and row.status = 'Waiting' and row.local_text is null
			and run.prompt_name = %s
			and run.status = 'Waiting for the provider'
		limit 1
		""",
		(product, prompts.WRITE_UP),
	)
	return waiting.for_staff() if waits else ""


def _last_message(product):
	"""Why the last write-up gave nothing, for the person who waits for it."""
	rows = frappe.db.sql(
		"""
		select row.status, row.message from `tabPIM AI Run Product` row
		join `tabPIM AI Run` run on run.name = row.parent
		where row.product_model = %s and ifnull(row.local_text, '') = '' and run.prompt_name = %s
		order by row.creation desc limit 1
		""",
		(product, prompts.WRITE_UP),
		as_dict=True,
	)
	return rows[0].message or "" if rows and rows[0].status != "Proposal made" else ""
