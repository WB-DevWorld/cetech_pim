# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Requirement-weighted catalogue completeness.

Score for a set of requirements:

    completed requirement weight / total applicable requirement weight * 100

The default weight is 1. A provider may return a higher weight later without
changing this formula. Dimensions that have no provider are omitted. An empty
applicable set scores 100 because nothing is incomplete. Media, SEO, localized
content, and sales surfaces are not scored until a provider exists for them.

Integer 0, Decimal 0, and Boolean False satisfy a family-attribute requirement.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

import frappe
from frappe import _

from cetech_pim.services.attributes import attribute_requirement_met

DIMENSION_IDENTITY = "Identity"
DIMENSION_TECHNICAL = "Technical"


@dataclass(frozen=True)
class Requirement:
	key: str
	dimension: str
	label: str
	weight: int
	is_satisfied: bool
	missing_reason: str | None = None


@dataclass(frozen=True)
class DimensionResult:
	dimension: str
	score: float
	completed_weight: int
	total_weight: int
	missing: tuple[str, ...]


@dataclass(frozen=True)
class CompletenessResult:
	overall_score: float
	completed_weight: int
	total_weight: int
	dimensions: tuple[DimensionResult, ...]
	missing_requirements: tuple[Requirement, ...]
	is_complete: bool

	def dimension(self, name):
		for row in self.dimensions:
			if row.dimension == name:
				return row
		return None


@dataclass
class EvaluationContext:
	family: object | None
	attributes: dict


_PROVIDERS = []


def register_provider(provider):
	"""Add a completeness provider without editing the scoring function."""
	if provider not in _PROVIDERS:
		_PROVIDERS.append(provider)


def get_providers():
	return tuple(_PROVIDERS)


def build_context(product):
	family = None
	if product.product_family and frappe.db.exists("PIM Product Family", product.product_family):
		family = frappe.get_doc("PIM Product Family", product.product_family)

	names = set()
	if family:
		names.update(row.attribute for row in family.family_attributes or [] if row.attribute)
	names.update(row.attribute for row in product.attribute_values or [] if row.attribute)
	attributes = {}
	if names:
		rows = frappe.get_all(
			"PIM Attribute",
			filters={"name": ["in", list(names)]},
			fields=["name", "attribute_name", "data_type", "enabled"],
		)
		attributes = {row.name: row for row in rows}
	return EvaluationContext(family=family, attributes=attributes)


def evaluate_completeness(product, context=None):
	context = context or build_context(product)
	requirements = []
	for provider in get_providers():
		requirements.extend(provider(product, context))
	return score_requirements(requirements)


def score_requirements(requirements):
	requirements = tuple(requirements)
	completed = sum(row.weight for row in requirements if row.is_satisfied)
	total = sum(row.weight for row in requirements)
	missing = tuple(row for row in requirements if not row.is_satisfied)

	grouped = {}
	order = []
	for row in requirements:
		if row.dimension not in grouped:
			order.append(row.dimension)
			grouped[row.dimension] = []
		grouped[row.dimension].append(row)

	dimensions = []
	for name in order:
		rows = grouped[name]
		dim_completed = sum(row.weight for row in rows if row.is_satisfied)
		dim_total = sum(row.weight for row in rows)
		dimensions.append(
			DimensionResult(
				dimension=name,
				score=weighted_score(dim_completed, dim_total),
				completed_weight=dim_completed,
				total_weight=dim_total,
				missing=tuple(row.label for row in rows if not row.is_satisfied),
			)
		)

	return CompletenessResult(
		overall_score=weighted_score(completed, total),
		completed_weight=completed,
		total_weight=total,
		dimensions=tuple(dimensions),
		missing_requirements=missing,
		is_complete=not missing,
	)


def weighted_score(completed_weight, total_weight):
	if not total_weight:
		return 100.0
	raw = (Decimal(completed_weight) / Decimal(total_weight)) * Decimal(100)
	return float(raw.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def core_identity_requirements(product, context):
	"""Identity fields that structural validation already requires.

	Brand and manufacturer model are not identity requirements. A missing
	manufacturer model is a quality warning, not a completeness failure.
	"""
	del context
	checks = (
		("product_model_code", "Product Model Code", _text_present(product.product_model_code)),
		("product_name", "Product Name", _text_present(product.product_name)),
		("product_family", "Product Family", bool(product.product_family)),
	)
	requirements = []
	for key, label, satisfied in checks:
		requirements.append(
			Requirement(
				key=key,
				dimension=DIMENSION_IDENTITY,
				label=label,
				weight=1,
				is_satisfied=satisfied,
				missing_reason=None if satisfied else _("{0} is missing.").format(label),
			)
		)
	return requirements


def family_attribute_requirements(product, context):
	"""Each required family attribute is one Technical requirement of weight 1."""
	if not context.family:
		return []

	grouped = {}
	for row in product.attribute_values or []:
		if row.attribute:
			grouped.setdefault(row.attribute, []).append(row)

	requirements = []
	for schema_row in context.family.family_attributes or []:
		if not schema_row.required or not schema_row.attribute:
			continue
		attribute = context.attributes.get(schema_row.attribute)
		label = attribute.attribute_name if attribute else schema_row.attribute
		data_type = attribute.data_type if attribute else None
		satisfied = attribute_requirement_met(data_type, grouped.get(schema_row.attribute, []))
		weight = int(getattr(schema_row, "weight", 0) or 1)
		if weight < 1:
			weight = 1
		requirements.append(
			Requirement(
				key=schema_row.attribute,
				dimension=DIMENSION_TECHNICAL,
				label=label,
				weight=weight,
				is_satisfied=satisfied,
				missing_reason=None
				if satisfied
				else _("Required technical specification missing: {0}").format(label),
			)
		)
	return requirements


def _text_present(value):
	return bool(value and str(value).strip())


register_provider(core_identity_requirements)
register_provider(family_attribute_requirements)
