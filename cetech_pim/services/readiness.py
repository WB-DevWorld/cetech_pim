# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Base catalogue readiness.

Ready means the current completeness requirements are satisfied and no open
quality finding has blocks_readiness set. Required-locale title and
descriptions, and required media roles, are part of that bar. SEO warnings,
optional translations, extra category placements, and optional logistics are
not. This is not channel readiness.
"""

from dataclasses import dataclass

import frappe
from frappe import _


@dataclass(frozen=True)
class ReadinessResult:
	ready: bool
	state: str
	reasons: tuple[str, ...]
	completeness: object
	blocking_issues: tuple


def decide_readiness(completeness, findings):
	blocking = tuple(finding for finding in findings if int(finding.blocks_readiness or 0))
	reasons = []
	seen = set()
	for requirement in completeness.missing_requirements:
		reason = requirement.missing_reason
		if reason and reason not in seen:
			reasons.append(reason)
			seen.add(reason)
	for finding in blocking:
		if finding.message and finding.message not in seen:
			reasons.append(finding.message)
			seen.add(finding.message)
	ready = bool(completeness.is_complete and not blocking)
	return ReadinessResult(
		ready=ready,
		state="Ready" if ready else "Not Ready",
		reasons=tuple(reasons),
		completeness=completeness,
		blocking_issues=blocking,
	)


def evaluate_base_readiness(product_model):
	from cetech_pim.services.health import assess_product

	return assess_product(_as_product(product_model)).readiness


def assert_base_publication_ready(product_model):
	"""Refuse base-catalogue publication when current requirements are unmet.

	Future channel publishers call this before sending anything. This function
	does not write to WooCommerce or any other external system.
	"""
	result = evaluate_base_readiness(product_model)
	if result.ready:
		return result
	product = _as_product(product_model)
	detail = "; ".join(result.reasons) or _("base catalogue requirements are not met")
	frappe.throw(
		_("Product {0} is not base-catalogue ready: {1}").format(product.name, detail),
		frappe.ValidationError,
	)


def _as_product(product_model):
	if isinstance(product_model, str):
		return frappe.get_doc("PIM Product Model", product_model)
	return product_model
