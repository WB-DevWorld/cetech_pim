"""Make a practice write-up proposal on a laptop site, with a stand-in provider. No outside call.

For looking at the write-up screens without a provider's key, on a laptop or test site only:

    cd sites && ../env/bin/python /tmp/<you>/practice_proposal.py <site> <product> <user>

- <site> must end in .localhost (the script refuses any other site);
- <product> is the product's record name (PIM-PM-00001); it needs evidence ticked under
  Write-up > Evidence (the script adds a note if it has none);
- <user> is the login the run is started as (a PIM Editor or a PIM Manager).

The stand-in answers in Anthropic's real shape. Every proposed text starts with "[Practice]".
If write-ups are switched off, the script switches them on for the run with a placeholder in the
key field (not a key) and switches them off again afterwards. The run is logged as any run is.
"""

import json
import sys

import frappe

PLACEHOLDER = "practice-placeholder-not-a-key"


class _Response:
	def __init__(self, body):
		self.status_code = 200
		self.headers = {"request-id": "req_practice"}
		self._body = body

	def json(self):
		return self._body


def _answer(product, offer):
	record = frappe.db.get_value("PIM Product Model", product, ["product_name"], as_dict=True)
	labels = list(offer.labels)
	first = labels[:1]
	texts = [
		{"field": "title", "value": f"[Practice] {record.product_name}", "evidence": first, "risk": "none"},
		{
			"field": "short_description",
			"value": f"[Practice] A short description of {record.product_name}, read from the evidence.",
			"evidence": labels[:2],
			"risk": "none",
		},
		{
			"field": "long_description",
			"value": "[Practice] Without evidence, so it becomes a question.",
			"evidence": [],
			"risk": "none",
		},
		{
			"field": "seo_title",
			"value": f"[Practice] {record.product_name} 230 V",
			"evidence": first,
			"risk": "none",
		},
	]
	if "title_fr" in offer.text_fields:
		texts.append(
			{
				"field": "title_fr",
				"value": f"[Practice] {record.product_name} (FR)",
				"evidence": first,
				"risk": "none",
			}
		)
	specifications = []
	for code, attribute in offer.attributes.items():
		if attribute["data_type"] == "Measurement" and attribute["units"]:
			specifications.append(
				{
					"attribute": code,
					"value": "18",
					"unit": attribute["units"][0],
					"evidence": first,
					"risk": "electrical",
				}
			)
		elif attribute["data_type"] == "Select" and attribute["options"]:
			specifications.append(
				{
					"attribute": code,
					"value": next(iter(attribute["options"])),
					"unit": "",
					"evidence": first,
					"risk": "none",
				}
			)
		elif attribute["data_type"] == "Text":
			specifications.append(
				{"attribute": code, "value": "[Practice] text", "unit": "", "evidence": first, "risk": "none"}
			)
	google = {"id": next(iter(offer.google), ""), "evidence": first if offer.google else []}
	data = {
		"texts": texts,
		"specifications": specifications,
		"google_category": google,
		"questions": [{"field": "long_description", "question": "[Practice] What else does the manual say?"}],
	}
	return {
		"id": "msg_practice",
		"type": "message",
		"content": [{"type": "text", "text": json.dumps(data)}],
		"stop_reason": "end_turn",
		"usage": {"input_tokens": 1500, "output_tokens": 600},
	}


def main(site, product, user):
	if not site.endswith(".localhost"):
		raise SystemExit("This script runs on a laptop site (a name ending in .localhost) only.")
	frappe.init(site=site, sites_path=".")
	frappe.connect()
	try:
		from cetech_pim.services import evidence
		from cetech_pim.services.ai import caller, prompts, proposals
		from cetech_pim.services.ai.settings import SETTINGS

		if not evidence.chosen_evidence(product):
			evidence.add_evidence(
				product, "note", text="Practice note: what the label says.", source="Practice"
			)
		settings_doc = frappe.get_doc(SETTINGS)
		was_on = int(settings_doc.enabled or 0)
		if not was_on:
			settings_doc.enabled = 1
			if not frappe.utils.password.get_decrypted_password(
				SETTINGS, SETTINGS, "api_key", raise_exception=False
			):
				settings_doc.api_key = PLACEHOLDER
			settings_doc.flags.ignore_permissions = True
			settings_doc.save()
		offers = {}
		real_build = prompts.build_request

		def build(name, loaded):
			request = real_build(name, loaded)
			offers[name] = request.offer
			return request

		def stand_in(url, headers, body, timeout):
			return _Response(_answer(product, offers[product]))

		prompts.build_request = build
		proposals.prompts.build_request = build
		caller._post = stand_in
		frappe.flags.in_test = True  # runs the job on the spot; no worker is started
		frappe.set_user(user)
		result = proposals.start_write_up(product)
		frappe.flags.in_test = False
		frappe.set_user("Administrator")
		if not was_on:
			settings_doc = frappe.get_doc(SETTINGS)
			settings_doc.enabled = 0
			settings_doc.flags.ignore_permissions = True
			settings_doc.save()
			# The placeholder goes again, so a later switch-on asks for a real key.
			from frappe.utils.password import get_decrypted_password, remove_encrypted_password

			if get_decrypted_password(SETTINGS, SETTINGS, "api_key", raise_exception=False) == PLACEHOLDER:
				remove_encrypted_password(SETTINGS, SETTINGS, "api_key")
				frappe.db.set_single_value(SETTINGS, "api_key", None)
		frappe.db.commit()
		run = frappe.get_doc("PIM AI Run", result["run"])
		print(run.name, run.status, [(row.product_model, row.status, row.proposal) for row in run.products])
	finally:
		frappe.destroy()


if __name__ == "__main__":
	main(*sys.argv[1:4])
