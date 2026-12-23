# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Which texts of a product were written with AI, for shops and Google (`cetech_pim.api`).

Google asks that a title or description made with generative AI is given to it as such, also after
a person checked it. The PIM knows from its proposals: a value a person accepted, as it was or
changed. A text counts while most of its words are still those that were accepted; one a person
wrote afresh later does not. The words a person changed before accepting count as the AI's text,
because it was the start of them.
"""

import difflib

import frappe
from frappe.utils import cstr

from cetech_pim.services.ai.proposals import CONTENT_FIELDS, PROPOSAL, plain_of

STILL_THE_SAME = 0.6


def written_with_ai(product, texts):
	"""The names in `texts` (PIM Localized Content's fields: title, short_description,
	long_description, seo_title, meta_description) whose text was written with AI.

	`texts` is what is about to be shown, such as a sealed copy's, not what the PIM holds now.
	"""
	accepted = frappe.get_all(
		"PIM AI Proposed Value",
		filters={
			"parenttype": PROPOSAL,
			"parent": ["in", frappe.get_all(PROPOSAL, {"product_model": product}, pluck="name") or [""]],
			"target": ["in", list(CONTENT_FIELDS)],
			"decision": ["in", ["Accepted", "Changed and accepted"]],
		},
		fields=["target", "final_value"],
	)
	return sorted(
		name
		for name, text in (texts or {}).items()
		if any(CONTENT_FIELDS[row.target] == name and _same(row.final_value, text) for row in accepted)
	)


def _same(accepted, text):
	accepted, text = (plain_of(cstr(value)).lower().split() for value in (accepted, text))
	if not accepted or not text:
		return False
	return (
		accepted == text
		or difflib.SequenceMatcher(None, accepted, text, autojunk=False).ratio() >= STILL_THE_SAME
	)
