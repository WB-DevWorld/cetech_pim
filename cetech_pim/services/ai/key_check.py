# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Check the Key, on AI Settings: one short question to the provider.

A real answer is asked for, not only a look at the key, because an account without credit and a
model name with a typing mistake accept the key and still refuse the work. It is an ordinary run:
within the limits, logged with its cost (far below a cent), and nothing about a product is sent.
It is never kept waiting for a busy provider: the person at the button is told what was said.
"""

import json

import frappe

from cetech_pim.services.ai import prompts

KEY_CHECK = "key_check"
KEY_CHECK_VERSION = "2026-12-23.1"
SYSTEM_PROMPT = 'You are asked whether you can be reached. Answer with "yes" in "ready".'
ANSWER_SCHEMA = {
	"type": "object",
	"additionalProperties": False,
	"required": ["ready"],
	"properties": {"ready": {"type": "string"}},
}

prompts.PROMPTS[KEY_CHECK] = prompts.Prompt(KEY_CHECK, KEY_CHECK_VERSION, SYSTEM_PROMPT, ANSWER_SCHEMA)
prompts.TITLES[KEY_CHECK] = "Key check"


def build_request(settings):
	question = "Are you ready?"
	return prompts.Request(
		prompt=prompts.prompt(KEY_CHECK),
		parts=[{"type": "text", "text": question}],
		max_output_tokens=settings.max_output_tokens,
		estimated_input_tokens=sum(
			prompts._text_tokens(text) for text in (SYSTEM_PROMPT, json.dumps(ANSWER_SCHEMA), question)
		)
		+ 300,
		offer=prompts.Offer(text_fields=(), attributes={}, google={}, labels={}, french=False),
		sent=[KEY_CHECK],
	)


@frappe.whitelist(methods=["POST"])
def check():
	"""Check the saved key and model. Returns whether they work, what was said and the cost."""
	from cetech_pim.services.ai import proposals, settings

	frappe.has_permission(settings.SETTINGS, "write", throw=True)
	run = frappe.get_doc(proposals.RUN, proposals.start_key_check())
	return {
		"works": run.products[0].status == "Key works",
		"message": run.message,
		"provider": run.provider,
		"model": run.model,
		"cost": settings._money(run.cost),
	}
