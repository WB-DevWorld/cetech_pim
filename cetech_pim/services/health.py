# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Per-product health refresh and batched catalogue rebuilds.

A product save recalculates that product only. A family or rule change enqueues
one job. Tests run the same functions immediately so results are deterministic.
These functions write PIM summary fields and PIM Quality Issue rows. They do
not save ERPNext Item, stock, price, or accounting documents.
"""

from dataclasses import dataclass

import frappe
from frappe import _

from cetech_pim.services.completeness import build_context, evaluate_completeness
from cetech_pim.services.quality import collect_findings, sync_findings
from cetech_pim.services.read_once import once
from cetech_pim.services.readiness import decide_readiness

HEALTH_BATCH_SIZE = 100
FAMILY_JOB_TIMEOUT = 30 * 60
CATALOGUE_JOB_TIMEOUT = 60 * 60


@dataclass(frozen=True)
class ProductAssessment:
	completeness: object
	findings: tuple
	readiness: object


def assess_product(product):
	context = build_context(product)
	completeness = evaluate_completeness(product, context)
	findings = tuple(collect_findings(product, context))
	readiness = decide_readiness(completeness, findings)
	return ProductAssessment(completeness=completeness, findings=findings, readiness=readiness)


def assess_stored(product):
	"""`assess_product` for a product as it is stored, given or by name: one time inside `one_reading`."""
	name = product if isinstance(product, str) else product.name
	return once(
		("assessment", name),
		lambda: assess_product(
			frappe.get_doc("PIM Product Model", name) if isinstance(product, str) else product
		),
	)


def product_is_ready(name):
	"""Whether a stored product is ready, assessed afresh."""
	return assess_stored(name).readiness.state == "Ready"


def apply_product_health(doc):
	"""Overwrite cached summary fields. Client values are not trusted."""
	assessment = assess_product(doc)
	doc.flags.pim_assessment = assessment
	doc.completeness_score = assessment.completeness.overall_score
	doc.completeness_state = "Complete" if assessment.completeness.is_complete else "Incomplete"
	doc.open_quality_issue_count = len(assessment.findings)
	doc.blocking_quality_issue_count = sum(1 for finding in assessment.findings if finding.blocks_readiness)
	doc.base_publication_readiness = assessment.readiness.state
	doc.last_quality_evaluation = frappe.utils.now()
	return assessment


def persist_product_findings(doc):
	assessment = doc.flags.get("pim_assessment")
	if assessment is None:
		assessment = assess_product(doc)
	sync_findings(doc, assessment.findings)


def refresh_product(product_model, *, update_modified=True):
	"""Recalculate one product.

	``update_modified=False`` writes the summary without bumping ``modified``.
	PIM SKU uses that so linking an Item does not invalidate a Product Model
	the caller already has open. A later product save still recalculates health.
	"""
	if not product_model or not frappe.db.exists("PIM Product Model", product_model):
		return None
	refreshing = frappe.flags.pim_refreshing_products
	if refreshing is None:
		refreshing = set()
		frappe.flags.pim_refreshing_products = refreshing
	if product_model in refreshing:
		return None
	refreshing.add(product_model)
	refreshed = None
	from cetech_pim.services.review import pop_revision_skip, push_revision_skip

	skip = push_revision_skip()
	try:
		doc = frappe.get_doc("PIM Product Model", product_model)
		doc.flags.ignore_permissions = True
		if update_modified:
			refreshed = doc.save(ignore_permissions=True)
		else:
			assessment = apply_product_health(doc)
			from cetech_pim.services.review import cached_product_approval

			doc.approval_current = cached_product_approval(doc)
			frappe.db.set_value(
				"PIM Product Model",
				doc.name,
				{
					"completeness_score": doc.completeness_score,
					"completeness_state": doc.completeness_state,
					"open_quality_issue_count": doc.open_quality_issue_count,
					"blocking_quality_issue_count": doc.blocking_quality_issue_count,
					"base_publication_readiness": doc.base_publication_readiness,
					"last_quality_evaluation": doc.last_quality_evaluation,
					"approval_current": doc.approval_current,
				},
				update_modified=False,
			)
			sync_findings(doc, assessment.findings)
			refreshed = doc
	finally:
		pop_revision_skip(skip)
		refreshing.discard(product_model)
		if refreshed is not None:
			_refresh_related_listings(product_model)
	return refreshed


def refresh_family(family, after_name=None):
	return _refresh_keyset({"product_family": family}, after_name or "")


def refresh_all(after_name=None):
	"""Recalculate products in name order.

	Pass ``after_name`` to resume after the last successfully processed name.
	The cursor is ``name > after_name``, so inserts and deletes during the run
	do not skip or repeat a row the way an offset would.
	"""
	return _refresh_keyset({}, after_name or "")


def schedule_family_health_refresh(family):
	if not family or frappe.flags.pim_skip_health_schedule:
		return
	if frappe.flags.in_test:
		refresh_family(family)
		return
	frappe.enqueue(
		"cetech_pim.services.health.refresh_family",
		queue="default",
		timeout=FAMILY_JOB_TIMEOUT,
		enqueue_after_commit=True,
		job_id=f"pim-health-family-{family}",
		deduplicate=True,
		family=family,
	)


def schedule_catalogue_health_refresh():
	"""Rebuild after a rule change. Tests run it immediately."""
	if frappe.flags.pim_skip_health_schedule:
		return
	if frappe.flags.in_test:
		refresh_all()
		return
	enqueue_catalogue_health_refresh()


def enqueue_catalogue_health_refresh():
	"""Queue a catalogue rebuild without running it in this process.

	Call this from a patch when a release changes completeness or quality
	semantics. ``after_migrate`` does not call it.
	"""
	if frappe.flags.pim_skip_health_schedule:
		return
	frappe.enqueue(
		"cetech_pim.services.health.refresh_all",
		queue="long",
		timeout=CATALOGUE_JOB_TIMEOUT,
		enqueue_after_commit=True,
		job_id="pim-health-catalogue",
		deduplicate=True,
	)


def _refresh_keyset(filters, after_name):
	processed = []
	last_name = after_name or ""
	while True:
		query = dict(filters)
		if last_name:
			query["name"] = [">", last_name]
		names = frappe.get_all(
			"PIM Product Model",
			filters=query,
			pluck="name",
			order_by="name asc",
			limit=HEALTH_BATCH_SIZE,
		)
		if not names:
			break
		for name in names:
			refresh_product(name)
			processed.append(name)
		last_name = names[-1]
		if len(names) < HEALTH_BATCH_SIZE:
			break
	return processed


@frappe.whitelist()
def refresh_product_model(product_model):
	if not frappe.has_permission("PIM Product Model", "write", doc=product_model):
		frappe.throw(
			_("Your login may not re-check this product. Ask a PIM Manager if it should."),
			frappe.PermissionError,
		)
	doc = refresh_product(product_model)
	if doc is None:
		frappe.throw(_("Product Model {0} does not exist.").format(product_model), frappe.DoesNotExistError)
	return {
		"product_model": doc.name,
		"completeness_score": doc.completeness_score,
		"completeness_state": doc.completeness_state,
		"base_publication_readiness": doc.base_publication_readiness,
		"open_quality_issue_count": doc.open_quality_issue_count,
		"blocking_quality_issue_count": doc.blocking_quality_issue_count,
	}


@frappe.whitelist()
def rebuild_catalogue_health():
	roles = set(frappe.get_roles())
	if not roles.intersection({"PIM Manager", "System Manager", "Administrator"}):
		frappe.throw(_("Only a PIM Manager can rebuild catalogue health."), frappe.PermissionError)
	schedule_catalogue_health_refresh()
	return {"queued": not bool(frappe.flags.in_test)}


def _refresh_related_listings(product_model):
	if not product_model or not frappe.db.exists("DocType", "PIM Listing"):
		return
	from cetech_pim.services.listings import refresh_product_listings
	from cetech_pim.services.review import sync_listing_product_approval

	refresh_product_listings(product_model)
	sync_listing_product_approval(product_model)
