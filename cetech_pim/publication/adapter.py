# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Future provider boundary.

A provider adapter will turn the canonical contract into a provider document.
Transport stays behind that transformation. No provider is registered here,
and adapter code is not chosen from a value stored on a document.
"""

from typing import Protocol


class PublicationAdapter(Protocol):
	"""Transform a canonical envelope. Do not perform I/O in this method."""

	def to_provider_document(self, envelope: dict) -> dict:
		"""Return a provider-specific document derived from the envelope."""
