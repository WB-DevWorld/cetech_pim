# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""The prompt library: the record PIM AI Prompt and the prompts a site starts with (D72).

Staff asked to choose how the AI does a piece of work, and to add a sentence, without writing a
whole prompt each time. A PIM AI Prompt has a plain title, the work it is used for, what the AI is
asked, and a note on when to use it. A PIM Manager writes and changes them; Editors and Reviewers
read them. Each is offered only where its kind of work is started.

A prompt never takes the place of the PIM's own rules. Those stay in code, with the shape of the
answer, and a prompt is added after them (`prompts.staff_part`). So a prompt can say what to look
for, the tone and what to leave out, and cannot make the AI invent a fact, skip the person who
checks, or write an amount of money. A run keeps a copy of the prompt it used, so changing a
prompt later does not change what an older run is seen to have been given; for the same reason a
prompt that a run used is switched off, not deleted.

A site starts with a few prompts for each kind of work, as examples to copy. They are made once,
where the library has none for that work, and are never written over or put back.
"""

import frappe
from frappe import _
from frappe.utils import cstr

from cetech_pim.services.ai import prompts

DOCTYPE = prompts.LIBRARY
SEEDED_KEY = "pim_ai_prompts_seeded"

# The prompts a site starts with. Short and plain: staff copy them to write their own.
STARTER_PROMPTS = (
	{
		"title": "Read everything on the pack",
		"use": prompts.READING_USE,
		"note": "For photos of a pack, a label or a carton, when every printed word matters.",
		"instructions": (
			"Read every side that is shown, the small print too: ingredients or materials, sizes and weights, "
			"how to use it, warnings, the maker's name and address, batch and date marks. "
			"Keep each line as it is printed, in its own language. Do not sum anything up."
		),
	},
	{
		"title": "Read a data sheet or safety sheet",
		"use": prompts.READING_USE,
		"note": "For a maker's data sheet, a specification or a safety data sheet (PDF).",
		"instructions": (
			"This is a technical document. Read it section by section and keep each section's heading. "
			"Keep every figure with its unit and the condition it holds for. Keep each table row on one line. "
			"Copy hazard statements, precautions and first-aid measures word for word; leave none out."
		),
	},
	{
		"title": "Plain words for shoppers in Ghana",
		"use": prompts.WRITING_USE,
		"note": "For everyday goods bought by people who are not in the trade.",
		"instructions": (
			"Write for a shopper who is not a tradesperson. Short sentences and everyday words. "
			"Say first what it is and what it is for, then what is in the pack. "
			"Explain a trade word the first time it is used. No praise and no exclamation marks."
		),
	},
	{
		"title": "French for shoppers in Togo",
		"use": prompts.WRITING_USE,
		"note": "For words for a place in Togo, written in French.",
		"instructions": (
			"Write in plain French as it is written in Togo, and address the customer as vous. "
			"Use the names shoppers there use for the goods where the facts give them. "
			"Write units in full in French. Do not translate a brand or a model number."
		),
	},
	{
		"title": "Clean white background, same product",
		"use": prompts.PICTURES_USE,
		"note": "For a main picture that shops and Google show on white.",
		"instructions": (
			"Put the product on a plain white background with a soft shadow under it. "
			"Keep the product exactly as it is: the same shape, colour, label, wording and proportions. "
			"Add nothing and take nothing away: no props, no hands, no text, no logo."
		),
	},
)


def validate_prompt(doc):
	"""On save of a prompt: a title, a use, and words short enough to be sent whole."""
	doc.title = " ".join(cstr(doc.title).split())
	if not doc.title:
		frappe.throw(_("Give the prompt a title staff can choose it by."), frappe.ValidationError)
	if doc.use not in prompts.USES:
		frappe.throw(
			_("Choose what the prompt is used for: {0}.").format(", ".join(_(use) for use in prompts.USES)),
			frappe.ValidationError,
		)
	doc.instructions = prompts._tidy(doc.instructions)
	if not doc.instructions:
		frappe.throw(
			_("Write what the AI is asked: what to look for, the tone, what to leave out."),
			frappe.ValidationError,
		)
	if len(doc.instructions) > prompts.LONGEST_LIBRARY_PROMPT:
		frappe.throw(
			_("This prompt has {0} characters, and at most {1} are sent. Shorten it.").format(
				len(doc.instructions), prompts.LONGEST_LIBRARY_PROMPT
			),
			frappe.ValidationError,
		)
	doc.note = " ".join(cstr(doc.note).split())[:300]
	removed = prompts.remove_amounts(doc.instructions)[1]
	if removed:
		# Said, not refused: the words stay as the person wrote them, and the amount never goes out.
		frappe.msgprint(
			_(
				"An amount of money in a prompt is never sent to the AI: it is taken out each time the prompt is used. Prices are not the AI's work."
			),
			indicator="orange",
			alert=True,
		)


def refuse_deleting_used_prompt(doc):
	"""A prompt a run names stays, so the run still says which one it was given."""
	if frappe.db.exists("PIM AI Run", {"prompt": doc.name}):
		frappe.throw(
			_(
				"The prompt {0} was used by a run, so it stays. Untick Enabled to take it out of the choices."
			).format(doc.title),
			frappe.ValidationError,
		)


def ensure_starter_prompts():
	"""Put the first prompts there, once. Nothing a person wrote is changed, and none is put back."""
	if not frappe.db.exists("DocType", DOCTYPE) or frappe.db.get_default(SEEDED_KEY):
		return
	has_some = set(frappe.get_all(DOCTYPE, pluck="use", distinct=True))
	for row in STARTER_PROMPTS:
		if row["use"] in has_some or frappe.db.exists(DOCTYPE, {"title": row["title"]}):
			continue
		frappe.get_doc({"doctype": DOCTYPE, "enabled": 1, **row}).insert(ignore_permissions=True)
	frappe.db.set_default(SEEDED_KEY, "1")
