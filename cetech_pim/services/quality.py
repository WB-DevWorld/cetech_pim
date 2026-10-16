# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Controlled quality evaluators and idempotent issue sync.

Evaluator keys are a fixed registry in this module. A Quality Rule stores the
key, never Python. Unknown keys are rejected on save and skipped if a stale
row is still in the database. User text is never executed.
"""

from dataclasses import dataclass

import frappe
from frappe import _

from cetech_pim.services.completeness import DIMENSION_TECHNICAL, evaluate_completeness

ENTITY_DOCTYPE = "PIM Product Model"
SCOPE_PRODUCT_MODEL = "PIM Product Model"
SEVERITIES = ("Info", "Warning", "Error", "Blocking")
ISSUE_STATUSES = ("Open", "Resolved")

BUILT_IN_RULES = (
	"required_family_attribute_missing",
	"missing_manufacturer_model",
	"missing_active_sku",
	"missing_active_sellable_offer",
)


@dataclass(frozen=True)
class Finding:
	rule: str
	finding_key: str
	message: str
	severity: str
	blocks_readiness: int
	attribute: str | None = None
	fieldname: str | None = None


EVALUATORS = {}


def register_evaluator(key, fn):
	if key in EVALUATORS and EVALUATORS[key] is not fn:
		raise ValueError(f"Evaluator {key} is already registered")
	EVALUATORS[key] = fn


def validate_quality_rule(doc):
	from cetech_pim.services.attributes import CODE_PATTERN

	if not doc.rule_code or not CODE_PATTERN.match(doc.rule_code):
		frappe.throw(
			_("Rule Code must be a stable lowercase identifier such as missing_manufacturer_model."),
			frappe.ValidationError,
		)
	if doc.scope != SCOPE_PRODUCT_MODEL:
		frappe.throw(
			_("Phase 2 quality rules apply to {0}.").format(SCOPE_PRODUCT_MODEL),
			frappe.ValidationError,
		)
	if doc.evaluator_key not in EVALUATORS:
		frappe.throw(
			_("Evaluator {0} is not registered. Quality rules cannot run arbitrary code.").format(
				doc.evaluator_key
			),
			frappe.ValidationError,
		)
	if doc.severity not in SEVERITIES:
		frappe.throw(
			_("Severity must be one of: {0}.").format(", ".join(SEVERITIES)),
			frappe.ValidationError,
		)
	if doc.sort_order is not None and int(doc.sort_order) < 0:
		frappe.throw(_("Sort Order cannot be negative."), frappe.ValidationError)


def validate_quality_issue(doc):
	if doc.status not in ISSUE_STATUSES:
		frappe.throw(
			_("Quality Issue status must be one of: {0}.").format(", ".join(ISSUE_STATUSES)),
			frappe.ValidationError,
		)
	if not doc.finding_key:
		frappe.throw(_("Finding Key is required."), frappe.ValidationError)
	if doc.status == "Open":
		doc.resolved_on = None
	elif not doc.resolved_on:
		doc.resolved_on = frappe.utils.now()


def prevent_builtin_rule_delete(doc):
	if doc.name in BUILT_IN_RULES or doc.rule_code in BUILT_IN_RULES:
		frappe.throw(
			_("Built-in quality rule {0} is disabled, not deleted.").format(doc.rule_code or doc.name),
			frappe.ValidationError,
		)


def rule_evaluation_changed(doc):
	previous = doc.get_doc_before_save()
	if not previous:
		return bool(doc.enabled)
	fields = ("enabled", "evaluator_key", "severity", "blocks_readiness", "scope")
	return any(doc.get(field) != previous.get(field) for field in fields)


def collect_findings(product, context=None):
	rules = frappe.get_all(
		"PIM Quality Rule",
		filters={"enabled": 1, "scope": SCOPE_PRODUCT_MODEL},
		fields=["name", "evaluator_key", "severity", "blocks_readiness"],
		order_by="sort_order asc, name asc",
	)
	findings = []
	for rule in rules:
		evaluator = EVALUATORS.get(rule.evaluator_key)
		if evaluator is None:
			frappe.logger("cetech_pim").warning(
				"Skipping quality rule %s because evaluator %s is not registered",
				rule.name,
				rule.evaluator_key,
			)
			continue
		findings.extend(evaluator(rule, product, context))
	return findings


def sync_findings(product, findings):
	"""Upsert current findings and resolve open findings that are no longer produced.

	The stable identity is entity + rule + finding key. A repeated run updates
	that row. A defect that returns reopens the same row instead of inserting
	another one. Resolved rows are kept.
	"""
	now = frappe.utils.now()
	existing = frappe.get_all(
		"PIM Quality Issue",
		filters={"entity_doctype": ENTITY_DOCTYPE, "entity_name": product.name},
		fields=[
			"name",
			"quality_rule",
			"finding_key",
			"status",
			"message",
			"severity",
			"blocks_readiness",
			"attribute",
			"fieldname",
			"first_seen",
		],
	)
	by_key = {(row.quality_rule, row.finding_key): row for row in existing}
	seen = set()

	for finding in findings:
		key = (finding.rule, finding.finding_key)
		seen.add(key)
		current = by_key.get(key)
		if current is None:
			_insert_issue(product, finding, now)
			continue
		if _finding_changed(current, finding):
			_reopen_issue(current.name, finding, now)
		else:
			frappe.db.set_value("PIM Quality Issue", current.name, "last_seen", now, update_modified=False)

	for row in existing:
		if (row.quality_rule, row.finding_key) in seen or row.status != "Open":
			continue
		issue = frappe.get_doc("PIM Quality Issue", row.name)
		issue.status = "Resolved"
		issue.resolved_on = now
		issue.last_seen = now
		issue.save(ignore_permissions=True)


def default_quality_rules():
	return (
		{
			"rule_code": "required_family_attribute_missing",
			"rule_name": "Required Family Attribute Missing",
			"scope": SCOPE_PRODUCT_MODEL,
			"evaluator_key": "required_family_attribute_missing",
			"severity": "Error",
			"blocks_readiness": 1,
			"sort_order": 10,
			"description": (
				"Opens one blocking issue for each required family attribute that has no value. "
				"False, 0, and 0.0 are values."
			),
		},
		{
			"rule_code": "missing_manufacturer_model",
			"rule_name": "Manufacturer Model Missing",
			"scope": SCOPE_PRODUCT_MODEL,
			"evaluator_key": "missing_manufacturer_model",
			"severity": "Warning",
			"blocks_readiness": 0,
			"sort_order": 20,
			"description": "Warns when manufacturer model is blank. It does not block base readiness.",
		},
		{
			"rule_code": "missing_active_sku",
			"rule_name": "Active ERP SKU Missing",
			"scope": SCOPE_PRODUCT_MODEL,
			"evaluator_key": "missing_active_sku",
			"severity": "Warning",
			"blocks_readiness": 0,
			"sort_order": 30,
			"description": (
				"Warns when the product has no enabled PIM SKU. A product may be enriched "
				"before an ERPNext Item is linked."
			),
		},
		{
			"rule_code": "missing_active_sellable_offer",
			"rule_name": "Active Sellable Offer Missing",
			"scope": SCOPE_PRODUCT_MODEL,
			"evaluator_key": "missing_active_sellable_offer",
			"severity": "Warning",
			"blocks_readiness": 0,
			"sort_order": 40,
			"description": (
				"Warns when an enabled SKU has no enabled sellable offer. "
				"It does not block base catalogue readiness."
			),
		},
	)


def evaluate_required_family_attributes(rule, product, context):
	result = evaluate_completeness(product, context)
	findings = []
	for requirement in result.missing_requirements:
		if requirement.dimension != DIMENSION_TECHNICAL:
			continue
		findings.append(
			Finding(
				rule=rule.name,
				finding_key=requirement.key,
				message=requirement.missing_reason,
				severity=rule.severity,
				blocks_readiness=int(rule.blocks_readiness or 0),
				attribute=requirement.key,
			)
		)
	return findings


def evaluate_missing_manufacturer_model(rule, product, context):
	del context
	if product.manufacturer_model and str(product.manufacturer_model).strip():
		return []
	return [
		Finding(
			rule=rule.name,
			finding_key="manufacturer_model",
			message=_("Manufacturer model is missing."),
			severity=rule.severity,
			blocks_readiness=int(rule.blocks_readiness or 0),
			fieldname="manufacturer_model",
		)
	]


def evaluate_missing_active_sku(rule, product, context):
	del context
	if not product.name:
		return []
	if frappe.db.exists("PIM SKU", {"product_model": product.name, "enabled": 1}):
		return []
	return [
		Finding(
			rule=rule.name,
			finding_key="active_sku",
			message=_("No active PIM SKU links this product to an ERPNext Item."),
			severity=rule.severity,
			blocks_readiness=int(rule.blocks_readiness or 0),
			fieldname="product_model",
		)
	]


def _insert_issue(product, finding, now):
	issue = frappe.get_doc(
		{
			"doctype": "PIM Quality Issue",
			"entity_doctype": ENTITY_DOCTYPE,
			"entity_name": product.name,
			"quality_rule": finding.rule,
			"finding_key": finding.finding_key,
			"severity": finding.severity,
			"message": finding.message,
			"status": "Open",
			"blocks_readiness": int(finding.blocks_readiness or 0),
			"first_seen": now,
			"last_seen": now,
			"attribute": finding.attribute,
			"fieldname": finding.fieldname,
		}
	)
	issue.insert(ignore_permissions=True)


def _reopen_issue(name, finding, now):
	issue = frappe.get_doc("PIM Quality Issue", name)
	issue.status = "Open"
	issue.resolved_on = None
	issue.message = finding.message
	issue.severity = finding.severity
	issue.blocks_readiness = int(finding.blocks_readiness or 0)
	issue.attribute = finding.attribute
	issue.fieldname = finding.fieldname
	issue.last_seen = now
	issue.save(ignore_permissions=True)


def _finding_changed(current, finding):
	return any(
		(
			current.status != "Open",
			(current.message or "") != (finding.message or ""),
			(current.severity or "") != (finding.severity or ""),
			int(current.blocks_readiness or 0) != int(finding.blocks_readiness or 0),
			(current.attribute or None) != (finding.attribute or None),
			(current.fieldname or None) != (finding.fieldname or None),
		)
	)


def evaluate_missing_active_sellable_offer(rule, product, context):
	"""Warn only when a stock link exists and none of its offers are enabled.

	A product with no SKU is already covered by missing_active_sku. Packaging
	is not a technical-completeness requirement.
	"""
	del context
	if not product.name:
		return []
	skus = frappe.get_all("PIM SKU", filters={"product_model": product.name, "enabled": 1}, pluck="name")
	if not skus:
		return []
	if frappe.db.exists("PIM Sellable Offer", {"sku": ["in", skus], "enabled": 1}):
		return []
	return [
		Finding(
			rule=rule.name,
			finding_key="sellable_offer",
			message=_("No enabled sellable offer is configured for an active SKU."),
			severity=rule.severity,
			blocks_readiness=int(rule.blocks_readiness or 0),
			fieldname="product_model",
		)
	]


register_evaluator("required_family_attribute_missing", evaluate_required_family_attributes)
register_evaluator("missing_manufacturer_model", evaluate_missing_manufacturer_model)
register_evaluator("missing_active_sku", evaluate_missing_active_sku)
register_evaluator("missing_active_sellable_offer", evaluate_missing_active_sellable_offer)
