# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Provider registry and the future transport boundary.

Adapter choice is a fixed map in application code. A document cannot store
an import path. Transport is declared and not implemented.
"""

from typing import Protocol

from cetech_pim.publication.woocommerce.transform import WooCommerceAdapter

ADAPTERS = {
	"woocommerce": WooCommerceAdapter,
}


class PublicationAdapter(Protocol):
	"""Transform a canonical envelope. Do not perform I/O in this method."""

	def to_provider_document(self, envelope: dict) -> dict:
		"""Return a provider-specific document derived from the envelope."""


class PublicationTransport(Protocol):
	"""Future sender. Phase 9 has no implementation of this protocol."""

	def send(self, operation_plan: dict) -> dict:
		"""Hand a provider plan to a remote system. Not implemented."""


def get_adapter(provider_code):
	"""Return the application-owned adapter for a known provider code."""
	adapter = ADAPTERS.get(provider_code)
	if adapter is None:
		raise KeyError(provider_code)
	return adapter()
