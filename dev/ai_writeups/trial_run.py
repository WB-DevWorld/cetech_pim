"""Run a write-up trial for some products as an Editor, and print what came of each.

    ../env/bin/python <path>/trial_run.py <site> <provider> <product,product,...> [--dry-run]

For a trial on a laptop or test site, after `set_key_from_env.py`. <provider> must be the
provider PIM AI Settings is set for (the key is that provider's). The run is started as the
Editor login `trial.editor@cetech-pilot.test` (made here with the PIM Editor role if it is not
there, no password, no email), within the limits in the settings, exactly as Write proposals in
the product list starts it. The background job is not queued: this command does the run itself,
so no worker is needed and no worker of another site can take it.

It prints, for each product, the result, the tokens sent and received, the cost, how many values
were proposed, how many are for a specialist, and how many questions; then a summary and what this
month has cost. The proposals are then on the site for a person to accept, change or refuse.

--dry-run answers with a stand-in provider instead: no outside call, nothing is spent. It shows
the command works before a real run, and removes its run and proposals again afterwards.
"""

import sys

import frappe

EDITOR = "trial.editor@cetech-pilot.test"


def main(site, provider, products, dry_run=False):
	frappe.init(site=site, sites_path=".")
	frappe.connect()
	try:
		from cetech_pim.services.ai import caller, proposals
		from cetech_pim.services.ai.settings import load_settings, spent_this_month

		settings = load_settings()
		if settings.provider.lower() != provider.strip().lower():
			raise SystemExit(
				f"PIM AI Settings is set for {settings.provider}. Run set_key_from_env.py for {provider} first."
			)
		if not settings.enabled and not dry_run:
			raise SystemExit("Write-ups are switched off in PIM AI Settings. Run set_key_from_env.py first.")
		names = [name.strip() for name in products.split(",") if name.strip()]
		queued = []

		def run_here(method, **kwargs):
			"""Nothing goes to the shared queue: the run is kept for this command, the rest is done now."""
			if method == proposals.RUN_JOB:
				queued.append(kwargs["run"])
				return None
			for option in (
				"queue",
				"timeout",
				"now",
				"enqueue_after_commit",
				"job_name",
				"is_async",
				"event",
			):
				kwargs.pop(option, None)
			return (frappe.get_attr(method) if isinstance(method, str) else method)(**kwargs)

		frappe.enqueue = run_here
		_editor()
		if dry_run:
			_use_stand_in(caller)
		frappe.set_user(EDITOR)
		was_on = settings.enabled
		if dry_run and not was_on:
			_switch(True)
		try:
			started = proposals.start_write_ups(names)
			frappe.db.commit()
			for item in started["left_out"]:
				print(f"left out  {item['product']}: {item['reason']}")
			for run in queued:
				proposals.run_write_ups(run)
				frappe.db.commit()
		finally:
			frappe.set_user("Administrator")
			if dry_run and not was_on:
				_switch(False)
		_print(queued, spent_this_month())
		if dry_run:
			_remove(queued)
	finally:
		frappe.destroy()


def _remove(runs):
	"""A dry run leaves nothing behind: its run and its made-up proposals are removed."""
	for run_name in runs:
		run = frappe.get_doc("PIM AI Run", run_name)
		for row in run.products:
			if row.proposal and frappe.db.exists("PIM AI Proposal", row.proposal):
				frappe.delete_doc("PIM AI Proposal", row.proposal, ignore_permissions=True, force=True)
		frappe.delete_doc("PIM AI Run", run_name, ignore_permissions=True, force=True)
	frappe.db.commit()
	print("Dry run: its run and proposals were removed again.")


def _editor():
	if frappe.db.exists("User", EDITOR):
		return
	frappe.get_doc(
		{
			"doctype": "User",
			"email": EDITOR,
			"first_name": "Trial Editor",
			"send_welcome_email": 0,
			"user_type": "System User",
			"roles": [{"doctype": "Has Role", "role": "PIM Editor"}],
		}
	).insert(ignore_permissions=True)
	frappe.db.commit()


PLACEHOLDER = "dry-run-placeholder-not-a-key"


def _switch(on):
	"""Switch write-ups on for a dry run, and off again afterwards, leaving no placeholder key."""
	from frappe.utils.password import get_decrypted_password, remove_encrypted_password

	from cetech_pim.services.ai.settings import SETTINGS

	doc = frappe.get_doc(SETTINGS)
	stored = get_decrypted_password(SETTINGS, SETTINGS, "api_key", raise_exception=False)
	if on and not stored:
		doc.api_key = PLACEHOLDER
	doc.enabled = 1 if on else 0
	doc.flags.ignore_permissions = True
	doc.save()
	if not on and stored == PLACEHOLDER:
		remove_encrypted_password(SETTINGS, SETTINGS, "api_key")
		frappe.db.set_single_value(SETTINGS, "api_key", None)
	frappe.db.commit()


def _use_stand_in(caller):
	import json

	class Response:
		status_code = 200

		def __init__(self, body):
			self.body = body
			self.headers = {"request-id": "req_dry_run", "x-request-id": "req_dry_run"}

		def json(self):
			return self.body

	def stand_in(url, headers, body, timeout):
		data = {
			"texts": [{"field": "title", "value": "[Dry run] Title", "evidence": ["E1"], "risk": "none"}],
			"specifications": [],
			"google_category": {"id": "", "evidence": []},
			"questions": [{"field": "long_description", "question": "[Dry run] What does the manual say?"}],
		}
		text = json.dumps(data)
		if "anthropic" in url:
			return Response(
				{
					"content": [{"type": "text", "text": text}],
					"stop_reason": "end_turn",
					"usage": {"input_tokens": 1000, "output_tokens": 200},
				}
			)
		return Response(
			{
				"status": "completed",
				"output": [{"type": "message", "content": [{"type": "output_text", "text": text}]}],
				"usage": {"input_tokens": 1000, "output_tokens": 200},
			}
		)

	caller._post = stand_in


def _print(runs, month):
	total_in = total_out = 0
	total_cost = 0.0
	made = 0
	for run_name in runs:
		run = frappe.get_doc("PIM AI Run", run_name)
		print(
			f"Run {run.name}: {run.status}; prompt {run.prompt_name} {run.prompt_version}; {run.provider} {run.model}"
		)
		for row in run.products:
			values = specialist = questions = 0
			if row.proposal:
				proposal = frappe.get_doc("PIM AI Proposal", row.proposal)
				values = len(proposal.get("values"))
				specialist = sum(1 for value in proposal.get("values") if value.risk)
				questions = len(proposal.get("questions"))
				made += 1
			name = frappe.db.get_value("PIM Product Model", row.product_model, "product_name")
			print(
				f"  {row.product_model}  {name[:50]:<50}  {row.status:<24}  in {row.tokens_in or 0:>6}  "
				f"out {row.tokens_out or 0:>5}  US${row.cost or 0:.5f}  values {values} "
				f"(for a specialist {specialist})  questions {questions}  {row.proposal or ''}"
			)
			if row.message:
				print(f"      {row.message}")
			total_in += row.tokens_in or 0
			total_out += row.tokens_out or 0
			total_cost += row.cost or 0
		print(f"  {run.message}")
	print(
		f"Summary: {made} {'proposal' if made == 1 else 'proposals'}; tokens sent {total_in}, received {total_out}; "
		f"cost US${total_cost:.5f}. This month so far: US${month:.5f}."
	)


if __name__ == "__main__":
	args = [arg for arg in sys.argv[1:] if arg != "--dry-run"]
	if len(args) != 3:
		raise SystemExit("Usage: trial_run.py <site> <provider> <product,product,...> [--dry-run]")
	main(args[0], args[1], args[2], dry_run="--dry-run" in sys.argv)
