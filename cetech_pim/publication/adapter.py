# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Registry of store adapters, and the future transport boundary.

The PIM knows no store. An app that knows one kind of store registers its adapter through
the hook ``pim_publication_adapters`` in its own ``hooks.py``:

    pim_publication_adapters = {"woocommerce": "that_app.woocommerce.transform.WooCommerceAdapter"}

Adapter choice stays application code: the map is read from installed apps, and a document
cannot store an import path. With no store app installed the registry is empty. Transport is
declared here and not implemented.
"""

from typing import Protocol

import frappe

HOOK = "pim_publication_adapters"


class PublicationAdapter(Protocol):
	"""Transform a canonical envelope. Do not perform I/O in this method."""

	def to_provider_document(self, envelope: dict) -> dict:
		"""Return a provider-specific document derived from the envelope."""


class PublicationTransport(Protocol):
	"""Future sender. No app implements this protocol yet."""

	def send(self, operation_plan: dict) -> dict:
		"""Hand a provider plan to a remote system. Not implemented."""


def registered_adapters():
	"""Provider code to dotted path, as the installed apps declare them. The last app wins."""
	registered = frappe.get_hooks(HOOK) or {}
	return {code: paths[-1] for code, paths in registered.items() if paths}


def get_adapter(provider_code):
	"""Return the adapter an installed app registered for a provider code."""
	path = registered_adapters().get(provider_code)
	if not path:
		raise KeyError(provider_code)
	return frappe.get_attr(path)()
