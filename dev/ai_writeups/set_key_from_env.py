"""Put a provider's key into PIM AI Settings from an environment variable, and switch write-ups on.

    CETECH_AI_KEY=... ../env/bin/python <path>/set_key_from_env.py <site> <provider>

For a trial on a laptop or test site. <provider> is Anthropic or OpenAI. The key is read from the
environment variable CETECH_AI_KEY of this one command, stored in the settings' encrypted password
field, and never printed, logged or written anywhere else. The settings record holds one key: a
second run for the other provider replaces it.

It also sets the provider's suggested low-cost model and its prices (as read on the providers'
price pages on 28 Nov 2026), the limits US$10 a month and US$2 a run, and the switch on. It
prints only "key stored for <provider>, N characters" and the settings it set.
"""

import os
import sys

import frappe

MONTHLY_LIMIT = 10.0
RUN_LIMIT = 2.0


def main(site, provider):
	key = (os.environ.get("CETECH_AI_KEY") or "").strip()
	if not key:
		raise SystemExit("Set CETECH_AI_KEY for this command first. Nothing was changed.")
	frappe.init(site=site, sites_path=".")
	frappe.connect()
	try:
		from cetech_pim.services.ai.settings import PROVIDER_DEFAULTS, PROVIDERS, SETTINGS

		chosen = next((name for name in PROVIDERS if name.lower() == provider.strip().lower()), None)
		if not chosen:
			raise SystemExit("The provider is Anthropic or OpenAI. Nothing was changed.")
		defaults = PROVIDER_DEFAULTS[chosen]
		doc = frappe.get_doc(SETTINGS)
		doc.provider = chosen
		doc.model = defaults["model"]
		doc.price_in = defaults["price_in"]
		doc.price_out = defaults["price_out"]
		doc.monthly_limit = MONTHLY_LIMIT
		doc.run_limit = RUN_LIMIT
		doc.api_key = key
		doc.enabled = 1
		doc.flags.ignore_permissions = True
		doc.save()
		frappe.db.commit()
		length = len(key)
		del key
		saved = frappe.get_doc(SETTINGS)
		print(f"key stored for {chosen}, {length} characters")
		print(
			f"provider {saved.provider}; model {saved.model}; price in US${saved.price_in} and out "
			f"US${saved.price_out} per million tokens; limit US${saved.monthly_limit} a month and "
			f"US${saved.run_limit} a run; longest answer {saved.max_output_tokens} tokens; switched on: "
			f"{'yes' if int(saved.enabled or 0) else 'no'}"
		)
	finally:
		frappe.destroy()


if __name__ == "__main__":
	if len(sys.argv) != 3:
		raise SystemExit("Usage: set_key_from_env.py <site> <provider>")
	main(sys.argv[1], sys.argv[2])
