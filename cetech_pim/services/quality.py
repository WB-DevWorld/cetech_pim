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

from cetech_pim.services.completeness import DIMENSION_MEDIA, DIMENSION_TECHNICAL, evaluate_completeness
from cetech_pim.services.content import text_present

ENTITY_DOCTYPE = "PIM Product Model"
SCOPE_PRODUCT_MODEL = "PIM Product Model"
SCOPE_LISTING = "PIM Listing"
QUALITY_SCOPES = (SCOPE_PRODUCT_MODEL, SCOPE_LISTING)
SEVERITIES = ("Info", "Warning", "Error", "Blocking")
ISSUE_STATUSES = ("Open", "Resolved")

BUILT_IN_RULES = (
	"required_family_attribute_missing",
	"family_without_attributes",
	"missing_manufacturer_model",
	"missing_active_sku",
	"missing_active_sellable_offer",
	"missing_primary_category",
	"missing_localized_title",
	"missing_short_description",
	"missing_long_description",
	"missing_seo_title",
	"missing_meta_description",
	"disabled_category_assigned",
	"disabled_application_assigned",
	"missing_required_media",
	"disabled_media_asset_assigned",
	"disabled_media_role_assigned",
	"listing_base_catalogue_not_ready",
	"listing_locale_content_missing",
	"listing_no_audience",
	"listing_dependency_disabled",
	"listing_erp_uom_mapping_missing",
	"listing_not_sold_here",
	"listing_no_chosen_picture",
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
			_(
				"Rule Code must be small letters, digits and underscores, starting with a letter, such as missing_manufacturer_model."
			),
			frappe.ValidationError,
		)
	if doc.scope not in QUALITY_SCOPES:
		frappe.throw(
			_("Quality rule scope must be {0}.").format(" or ".join(QUALITY_SCOPES)),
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


def sync_findings(entity, findings, entity_doctype=None):
	"""Upsert current findings and resolve open findings that are no longer produced.

	The stable identity is entity + rule + finding key. A repeated run updates
	that row. A defect that returns reopens the same row instead of inserting
	another one. Resolved rows are kept. Product Model remains the default scope.
	"""
	doctype = entity_doctype or ENTITY_DOCTYPE
	now = frappe.utils.now()
	existing = frappe.get_all(
		"PIM Quality Issue",
		filters={"entity_doctype": doctype, "entity_name": entity.name},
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
			_insert_issue(doctype, entity.name, finding, now)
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
			"rule_code": "family_without_attributes",
			"rule_name": "Product Family Has No Attributes",
			"scope": SCOPE_PRODUCT_MODEL,
			"evaluator_key": "family_without_attributes",
			"severity": "Warning",
			"blocks_readiness": 0,
			"sort_order": 15,
			"description": (
				"Warns when the product's family lists no attributes. Nothing is asked of the "
				"product's specifications until a PIM Manager adds attributes to the family."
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
		{
			"rule_code": "missing_primary_category",
			"rule_name": "Primary Category Missing",
			"scope": SCOPE_PRODUCT_MODEL,
			"evaluator_key": "missing_primary_category",
			"severity": "Error",
			"blocks_readiness": 1,
			"sort_order": 50,
			"description": (
				"Blocks base readiness when the product has no primary PIM Category. "
				"The product can still be saved."
			),
		},
		{
			"rule_code": "missing_localized_title",
			"rule_name": "Localized Title Missing",
			"scope": SCOPE_PRODUCT_MODEL,
			"evaluator_key": "missing_localized_title",
			"severity": "Error",
			"blocks_readiness": 1,
			"sort_order": 60,
			"description": "Blocks base readiness when a required locale has no localized title.",
		},
		{
			"rule_code": "missing_short_description",
			"rule_name": "Short Description Missing",
			"scope": SCOPE_PRODUCT_MODEL,
			"evaluator_key": "missing_short_description",
			"severity": "Error",
			"blocks_readiness": 1,
			"sort_order": 70,
			"description": "Blocks base readiness when a required locale has no short description.",
		},
		{
			"rule_code": "missing_long_description",
			"rule_name": "Long Description Missing",
			"scope": SCOPE_PRODUCT_MODEL,
			"evaluator_key": "missing_long_description",
			"severity": "Error",
			"blocks_readiness": 1,
			"sort_order": 80,
			"description": "Blocks base readiness when a required locale has no long description.",
		},
		{
			"rule_code": "missing_seo_title",
			"rule_name": "Search Title Missing",
			"scope": SCOPE_PRODUCT_MODEL,
			"evaluator_key": "missing_seo_title",
			"severity": "Warning",
			"blocks_readiness": 0,
			"sort_order": 90,
			"description": (
				"Warns when a required-locale content record exists without a search title. "
				"It does not block base readiness."
			),
		},
		{
			"rule_code": "missing_meta_description",
			"rule_name": "Search Description Missing",
			"scope": SCOPE_PRODUCT_MODEL,
			"evaluator_key": "missing_meta_description",
			"severity": "Warning",
			"blocks_readiness": 0,
			"sort_order": 100,
			"description": (
				"Warns when a required-locale content record exists without a search description. "
				"It does not block base readiness."
			),
		},
		{
			"rule_code": "disabled_category_assigned",
			"rule_name": "Disabled Category Assigned",
			"scope": SCOPE_PRODUCT_MODEL,
			"evaluator_key": "disabled_category_assigned",
			"severity": "Warning",
			"blocks_readiness": 0,
			"sort_order": 110,
			"description": "Warns when a product still points at a disabled PIM Category.",
		},
		{
			"rule_code": "disabled_application_assigned",
			"rule_name": "Disabled Application Assigned",
			"scope": SCOPE_PRODUCT_MODEL,
			"evaluator_key": "disabled_application_assigned",
			"severity": "Warning",
			"blocks_readiness": 0,
			"sort_order": 120,
			"description": "Warns when a product still points at a disabled PIM Application.",
		},
		{
			"rule_code": "missing_required_media",
			"rule_name": "Required Media Missing",
			"scope": SCOPE_PRODUCT_MODEL,
			"evaluator_key": "missing_required_media",
			"severity": "Error",
			"blocks_readiness": 1,
			"sort_order": 130,
			"description": (
				"Blocks base readiness when an enabled usable placement is missing for a "
				"global or family media role. The product can still be saved."
			),
		},
		{
			"rule_code": "disabled_media_asset_assigned",
			"rule_name": "Disabled Media Asset Assigned",
			"scope": SCOPE_PRODUCT_MODEL,
			"evaluator_key": "disabled_media_asset_assigned",
			"severity": "Warning",
			"blocks_readiness": 0,
			"sort_order": 140,
			"description": "Warns when a placement still points at a disabled media asset.",
		},
		{
			"rule_code": "disabled_media_role_assigned",
			"rule_name": "Disabled Media Role Assigned",
			"scope": SCOPE_PRODUCT_MODEL,
			"evaluator_key": "disabled_media_role_assigned",
			"severity": "Warning",
			"blocks_readiness": 0,
			"sort_order": 150,
			"description": "Warns when a placement still uses a disabled media role.",
		},
		{
			"rule_code": "listing_base_catalogue_not_ready",
			"rule_name": "Listing Base Catalogue Not Ready",
			"scope": SCOPE_LISTING,
			"evaluator_key": "listing_base_catalogue_not_ready",
			"severity": "Error",
			"blocks_readiness": 1,
			"sort_order": 160,
			"description": "The product is not base-catalogue ready. This does not change product completeness.",
		},
		{
			"rule_code": "listing_locale_content_missing",
			"rule_name": "Listing Locale Content Missing",
			"scope": SCOPE_LISTING,
			"evaluator_key": "listing_locale_content_missing",
			"severity": "Error",
			"blocks_readiness": 1,
			"sort_order": 170,
			"description": "The listing locale needs a title, short description, and long description.",
		},
		{
			"rule_code": "listing_no_audience",
			"rule_name": "Listing Has No Audience",
			"scope": SCOPE_LISTING,
			"evaluator_key": "listing_no_audience",
			"severity": "Error",
			"blocks_readiness": 1,
			"sort_order": 180,
			"description": "A listing needs an audience that the sales surface allows.",
		},
		{
			"rule_code": "listing_dependency_disabled",
			"rule_name": "Listing Dependency Disabled",
			"scope": SCOPE_LISTING,
			"evaluator_key": "listing_dependency_disabled",
			"severity": "Error",
			"blocks_readiness": 1,
			"sort_order": 190,
			"description": "The listing, offer, SKU, surface, instance, system, or audience is disabled.",
		},
		{
			"rule_code": "listing_erp_uom_mapping_missing",
			"rule_name": "Listing ERP UOM Mapping Missing",
			"scope": SCOPE_LISTING,
			"evaluator_key": "listing_erp_uom_mapping_missing",
			"severity": "Error",
			"blocks_readiness": 1,
			"sort_order": 200,
			"description": "This sales surface needs an offer that matches a unit on the ERPNext Item. The PIM does not create that conversion: ask whoever looks after ERPNext.",
		},
		{
			"rule_code": "listing_not_sold_here",
			"rule_name": "Product Not Sold Here",
			"scope": SCOPE_LISTING,
			"evaluator_key": "listing_not_sold_here",
			"severity": "Error",
			"blocks_readiness": 1,
			"sort_order": 210,
			"description": "The product is kept off this sales surface: it is Not Sold Online, Discontinued or Archived, the surface is on its Not Sold On list, or its owning business is on the surface's list of businesses whose goods are not sold there.",
		},
		{
			"rule_code": "listing_no_chosen_picture",
			"rule_name": "No Picture Chosen for This Shop",
			"scope": SCOPE_LISTING,
			"evaluator_key": "listing_no_chosen_picture",
			"severity": "Error",
			"blocks_readiness": 1,
			"sort_order": 220,
			"description": "The product has pictures of its own choice for this shop, and none of them is on the product any more.",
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
				fieldname=requirement.fieldname,
			)
		)
	return findings


def evaluate_family_without_attributes(rule, product, context):
	del product
	family = context.family
	if not family:
		return []
	if any(row.attribute for row in family.family_attributes or []):
		return []
	return [
		Finding(
			rule=rule.name,
			finding_key="family_attributes",
			message=_(
				"Product family {0} has no attributes yet, so no specification is checked for this product."
			).format(family.family_name or family.name),
			severity=rule.severity,
			blocks_readiness=int(rule.blocks_readiness or 0),
			fieldname="product_family",
		)
	]


def evaluate_missing_manufacturer_model(rule, product, context):
	del context
	if product.manufacturer_model and str(product.manufacturer_model).strip():
		return []
	# Staff said the maker gives this product no model number.
	if int(product.get("no_manufacturer_model") or 0):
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
			message=_("This product has no item yet. Add an item (SKU) and link it to its ERPNext Item."),
			severity=rule.severity,
			blocks_readiness=int(rule.blocks_readiness or 0),
			fieldname="product_model",
		)
	]


def _insert_issue(entity_doctype, entity_name, finding, now):
	issue = frappe.get_doc(
		{
			"doctype": "PIM Quality Issue",
			"entity_doctype": entity_doctype,
			"entity_name": entity_name,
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
			message=_("An item of this product has no offer. Add an offer for each way the item is sold."),
			severity=rule.severity,
			blocks_readiness=int(rule.blocks_readiness or 0),
			fieldname="product_model",
		)
	]


def evaluate_missing_primary_category(rule, product, context):
	del context
	if product.primary_category:
		return []
	return [
		_content_finding(
			rule,
			"primary_category",
			_("Primary Category is missing."),
			"primary_category",
		)
	]


def evaluate_missing_localized_title(rule, product, context):
	del product
	return _missing_copy(rule, context, "title", _("Localized Title ({0}) is missing."))


def evaluate_missing_short_description(rule, product, context):
	del product
	return _missing_copy(rule, context, "short_description", _("Short Description ({0}) is missing."))


def evaluate_missing_long_description(rule, product, context):
	del product
	return _missing_copy(rule, context, "long_description", _("Long Description ({0}) is missing."))


def evaluate_missing_seo_title(rule, product, context):
	del product
	return _missing_optional_copy(rule, context, "seo_title", _("Search Title ({0}) is missing."))


def evaluate_missing_meta_description(rule, product, context):
	del product
	return _missing_optional_copy(
		rule, context, "meta_description", _("Search Description ({0}) is missing.")
	)


def evaluate_disabled_category_assigned(rule, product, context):
	del context
	names = []
	if product.primary_category:
		names.append(product.primary_category)
	names.extend(row.category for row in product.additional_categories or [] if row.category)
	return _disabled_term_findings(rule, "PIM Category", names, _("PIM Category {0} is disabled."))


def evaluate_disabled_application_assigned(rule, product, context):
	del context
	names = [row.application for row in product.applications or [] if row.application]
	return _disabled_term_findings(rule, "PIM Application", names, _("PIM Application {0} is disabled."))


def _missing_copy(rule, context, fieldname, template):
	findings = []
	for locale in context.required_locales:
		row = context.localized_content.get(locale)
		if row and text_present(row.get(fieldname)):
			continue
		findings.append(_content_finding(rule, f"{locale}:{fieldname}", template.format(locale), fieldname))
	return findings


def _missing_optional_copy(rule, context, fieldname, template):
	"""SEO warnings apply only after a content record exists for that locale."""
	findings = []
	for locale in context.required_locales:
		row = context.localized_content.get(locale)
		if not row or text_present(row.get(fieldname)):
			continue
		findings.append(_content_finding(rule, f"{locale}:{fieldname}", template.format(locale), fieldname))
	return findings


def _content_finding(rule, finding_key, message, fieldname):
	return Finding(
		rule=rule.name,
		finding_key=finding_key,
		message=message,
		severity=rule.severity,
		blocks_readiness=int(rule.blocks_readiness or 0),
		fieldname=fieldname,
	)


def _disabled_term_findings(rule, doctype, names, template):
	unique = list(dict.fromkeys(names))
	if not unique:
		return []
	disabled = frappe.get_all(doctype, filters={"name": ["in", unique], "enabled": 0}, pluck="name")
	return [
		Finding(
			rule=rule.name,
			finding_key=name,
			message=template.format(name),
			severity=rule.severity,
			blocks_readiness=int(rule.blocks_readiness or 0),
			fieldname="primary_category" if doctype == "PIM Category" else "applications",
		)
		for name in disabled
	]


def evaluate_missing_required_media(rule, product, context):
	result = evaluate_completeness(product, context)
	findings = []
	for requirement in result.missing_requirements:
		if requirement.dimension != DIMENSION_MEDIA:
			continue
		findings.append(
			_content_finding(
				rule,
				requirement.key,
				requirement.missing_reason or _("Required media is missing."),
				"media",
			)
		)
	return findings


def evaluate_disabled_media_asset_assigned(rule, product, context):
	del product
	findings = []
	seen = set()
	for placement in context.media_placements:
		asset = context.media_assets.get(placement.media_asset)
		if not asset or int(asset.enabled or 0) or asset.name in seen:
			continue
		seen.add(asset.name)
		findings.append(
			_content_finding(
				rule,
				asset.name,
				_("Media Asset {0} is disabled.").format(asset.name),
				"media_asset",
			)
		)
	return findings


def evaluate_disabled_media_role_assigned(rule, product, context):
	del product
	findings = []
	seen = set()
	for placement in context.media_placements:
		role = context.media_roles.get(placement.media_role)
		if not role or int(role.enabled or 0) or role.name in seen:
			continue
		seen.add(role.name)
		findings.append(
			_content_finding(
				rule,
				role.name,
				_("Media Role {0} is disabled.").format(role.name),
				"media_role",
			)
		)
	return findings


def evaluate_listing_rule(rule, listing, context):
	"""Mirror one listing defect. Readiness uses the same defect list."""
	del context
	from cetech_pim.services.listings import listing_defects

	return [
		Finding(
			rule=rule.name,
			finding_key=finding_key,
			message=message,
			severity=rule.severity,
			blocks_readiness=int(rule.blocks_readiness or 0),
		)
		for rule_code, finding_key, message in listing_defects(listing)
		if rule_code == rule.evaluator_key
	]


register_evaluator("required_family_attribute_missing", evaluate_required_family_attributes)
register_evaluator("family_without_attributes", evaluate_family_without_attributes)
register_evaluator("missing_manufacturer_model", evaluate_missing_manufacturer_model)
register_evaluator("missing_active_sku", evaluate_missing_active_sku)
register_evaluator("missing_active_sellable_offer", evaluate_missing_active_sellable_offer)
register_evaluator("missing_primary_category", evaluate_missing_primary_category)
register_evaluator("missing_localized_title", evaluate_missing_localized_title)
register_evaluator("missing_short_description", evaluate_missing_short_description)
register_evaluator("missing_long_description", evaluate_missing_long_description)
register_evaluator("missing_seo_title", evaluate_missing_seo_title)
register_evaluator("missing_meta_description", evaluate_missing_meta_description)
register_evaluator("disabled_category_assigned", evaluate_disabled_category_assigned)
register_evaluator("disabled_application_assigned", evaluate_disabled_application_assigned)
register_evaluator("missing_required_media", evaluate_missing_required_media)
register_evaluator("disabled_media_asset_assigned", evaluate_disabled_media_asset_assigned)
register_evaluator("disabled_media_role_assigned", evaluate_disabled_media_role_assigned)
register_evaluator("listing_base_catalogue_not_ready", evaluate_listing_rule)
register_evaluator("listing_locale_content_missing", evaluate_listing_rule)
register_evaluator("listing_no_audience", evaluate_listing_rule)
register_evaluator("listing_dependency_disabled", evaluate_listing_rule)
register_evaluator("listing_erp_uom_mapping_missing", evaluate_listing_rule)
register_evaluator("listing_not_sold_here", evaluate_listing_rule)
register_evaluator("listing_no_chosen_picture", evaluate_listing_rule)
