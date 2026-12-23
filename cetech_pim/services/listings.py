# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Listings and listing readiness.

A Listing is one Sellable Offer on one Sales Surface in one locale. Audiences
hang off that listing. Listing readiness is commercial readiness. It does not
change Product Model completeness, and it does not call an external system.
"""

from dataclasses import dataclass

import frappe
from frappe import _

from cetech_pim.services.content import text_present
from cetech_pim.services.locales import assert_assignable_locale
from cetech_pim.services.offers import MAPPING_ERP

LISTING_BATCH_SIZE = 100
CONTENT_FIELDS = (
	("title", "Localized Title"),
	("short_description", "Short Description"),
	("long_description", "Long Description"),
)


@dataclass(frozen=True)
class ListingReadinessResult:
	ready: bool
	state: str
	reasons: tuple
	blocking_findings: tuple


def validate_listing(doc):
	offer = _require_offer(doc.sellable_offer)
	surface = _require_surface(doc.sales_surface)
	_assign_locale(doc)
	_overwrite_derived_identity(doc, offer)
	doc.listing_key = f"{doc.sellable_offer}|{doc.sales_surface}|{doc.locale}"
	_reject_duplicate_listing(doc)
	_validate_listing_audiences(doc, surface)
	_reject_new_disabled_target(doc, offer, surface)
	apply_listing_readiness(doc)


def apply_listing_readiness(doc):
	"""Overwrite the readiness cache. A typed Ready value is not trusted."""
	defects = listing_defects(doc)
	doc.flags.pim_listing_defects = defects
	doc.listing_readiness = "Ready" if not defects else "Not Ready"
	doc.blocking_issue_count = len(defects)
	summary = "; ".join(message for _rule, _key, message in defects)
	doc.readiness_summary = summary or None
	doc.last_readiness_evaluation = frappe.utils.now()
	return defects


def listing_readiness(doc):
	defects = listing_defects(doc)
	reasons = tuple(message for _rule, _key, message in defects)
	return ListingReadinessResult(
		ready=not defects,
		state="Ready" if not defects else "Not Ready",
		reasons=reasons,
		blocking_findings=tuple(defects),
	)


def listing_defects(doc):
	"""Authoritative listing gates.

	Quality rules mirror these defects while the rules are enabled. Readiness
	keeps applying them even if a rule row is later disabled, so a hidden
	issue cannot mark a listing Ready.
	"""
	defects = []
	if not int(doc.enabled or 0):
		defects.append(("listing_dependency_disabled", "listing", _("Listing is disabled.")))

	offer = _offer_row(doc.sellable_offer)
	if not offer or not int(offer.enabled or 0):
		defects.append(
			(
				"listing_dependency_disabled",
				"dependency:offer",
				_("Sellable Offer {0} is disabled.").format(doc.sellable_offer),
			)
		)
	sku = _sku_row(doc.sku or (offer.sku if offer else None))
	if not sku or not int(sku.enabled or 0):
		defects.append(("listing_dependency_disabled", "dependency:sku", _("PIM SKU is disabled.")))

	surface = _surface_row(doc.sales_surface)
	instance = _instance_row(surface.external_instance) if surface else None
	system = _system_row(instance.external_system) if instance else None
	if not surface or not int(surface.enabled or 0):
		defects.append(("listing_dependency_disabled", "dependency:surface", _("Sales Surface is disabled.")))
	if not instance or not int(instance.enabled or 0):
		defects.append(
			(
				"listing_dependency_disabled",
				"dependency:instance",
				_("External Instance is disabled."),
			)
		)
	if not system or not int(system.enabled or 0):
		defects.append(
			("listing_dependency_disabled", "dependency:system", _("External System is disabled."))
		)

	product_name = doc.product_model or (sku.product_model if sku else None)
	if not _base_ready(product_name):
		defects.append(
			(
				"listing_base_catalogue_not_ready",
				"base_catalogue",
				_("The product is not ready yet. Open the product and clear its blocking findings."),
			)
		)
	content = _content_row(product_name, doc.locale)
	for fieldname, label in CONTENT_FIELDS:
		if content and text_present(content.get(fieldname)):
			continue
		defects.append(
			(
				"listing_locale_content_missing",
				f"locale:{doc.locale}:{fieldname}",
				_("{0} is missing for {1}.").format(label, doc.locale),
			)
		)

	audiences = [row.audience for row in (doc.listing_audiences or []) if row.audience]
	if not audiences:
		defects.append(("listing_no_audience", "audience", _("Listing has no audience.")))
	allowed = _allowed_audiences(surface.name) if surface else set()
	for audience in audiences:
		enabled = frappe.db.get_value("PIM Audience", audience, "enabled")
		if not int(enabled or 0):
			defects.append(
				(
					"listing_dependency_disabled",
					f"dependency:audience:{audience}",
					_("Audience {0} is disabled.").format(audience),
				)
			)
		elif audience not in allowed:
			defects.append(
				(
					"listing_no_audience",
					f"surface_audience:{audience}",
					_("Audience {0} is not allowed on this Sales Surface.").format(audience),
				)
			)

	if surface and product_name:
		from cetech_pim.services.where_sold import item_owner, sale_bar

		owner = item_owner(doc.item_code or (sku.erp_item if sku else None))
		bar = sale_bar(product_name, surface.name, owners=(owner,) if owner else ())
		if bar:
			defects.append(("listing_not_sold_here", "not_sold_here", bar))

	if surface and product_name:
		from cetech_pim.services.shop_media import choice_problem

		if problem := choice_problem(product_name, surface.name):
			defects.append(("listing_no_chosen_picture", "no_chosen_picture", problem))

	if surface and int(surface.requires_erp_uom_mapping or 0):
		mapping = offer.offer_mapping if offer else None
		if mapping != MAPPING_ERP:
			defects.append(
				(
					"listing_erp_uom_mapping_missing",
					"erp_uom_mapping",
					_("This Sales Surface requires an offer mapped to an ERPNext UOM."),
				)
			)
	return defects


def persist_listing_findings(doc):
	from cetech_pim.services.quality import Finding, sync_findings

	defects = doc.flags.get("pim_listing_defects")
	if defects is None:
		defects = listing_defects(doc)
	findings = []
	for rule_code, finding_key, message in defects:
		rule = frappe.db.get_value(
			"PIM Quality Rule",
			rule_code,
			["name", "enabled", "severity", "blocks_readiness"],
			as_dict=True,
		)
		if not rule or not int(rule.enabled or 0):
			continue
		findings.append(
			Finding(
				rule=rule.name,
				finding_key=finding_key,
				message=message,
				severity=rule.severity,
				blocks_readiness=int(rule.blocks_readiness or 0),
			)
		)
	sync_findings(doc, findings, entity_doctype="PIM Listing")


def refresh_listing(name):
	if not name or not frappe.db.exists("DocType", "PIM Listing"):
		return None
	if not frappe.db.exists("PIM Listing", name):
		return None
	refreshing = frappe.flags.pim_refreshing_listings
	if refreshing is None:
		refreshing = set()
		frappe.flags.pim_refreshing_listings = refreshing
	if name in refreshing:
		return None
	refreshing.add(name)
	from cetech_pim.services.review import pop_revision_skip, push_revision_skip

	skip = push_revision_skip()
	try:
		doc = frappe.get_doc("PIM Listing", name)
		doc.flags.ignore_permissions = True
		return doc.save(ignore_permissions=True)
	finally:
		pop_revision_skip(skip)
		refreshing.discard(name)


def refresh_product_listings(product_model):
	if not product_model:
		return []
	return _refresh_listing_keyset({"product_model": product_model}, "")


def refresh_shop_listings(product_model, sales_surface):
	"""The listings of one product in one shop."""
	if not product_model or not sales_surface:
		return []
	return _refresh_listing_keyset({"product_model": product_model, "sales_surface": sales_surface}, "")


def refresh_offer_listings(sellable_offer):
	if not sellable_offer:
		return []
	return _refresh_listing_keyset({"sellable_offer": sellable_offer}, "")


def refresh_surface_listings(surface, after_name=None):
	if not surface:
		return []
	return _refresh_listing_keyset({"sales_surface": surface}, after_name or "")


def refresh_instance_listings(instance, after_name=None):
	if not instance:
		return []
	surfaces = frappe.get_all("PIM Sales Surface", filters={"external_instance": instance}, pluck="name")
	processed = []
	for surface in surfaces:
		processed.extend(refresh_surface_listings(surface, after_name if len(surfaces) == 1 else None))
	return processed


def refresh_system_listings(system):
	if not system:
		return []
	instances = frappe.get_all("PIM External Instance", filters={"external_system": system}, pluck="name")
	processed = []
	for instance in instances:
		processed.extend(refresh_instance_listings(instance))
	return processed


def refresh_audience_listings(audience):
	if not audience or not frappe.db.exists("DocType", "PIM Listing Audience"):
		return []
	names = frappe.get_all("PIM Listing Audience", filters={"audience": audience}, pluck="parent")
	processed = []
	for name in sorted({name for name in names if name}):
		refresh_listing(name)
		processed.append(name)
	return processed


def refresh_all_listings(after_name=None):
	"""Recalculate listings in name order. Migrate does not call this."""
	return _refresh_listing_keyset({}, after_name or "")


def _refresh_listing_keyset(filters, after_name):
	if not frappe.db.exists("DocType", "PIM Listing"):
		return []
	processed = []
	last_name = after_name or ""
	while True:
		query = dict(filters)
		if last_name:
			query["name"] = [">", last_name]
		names = frappe.get_all(
			"PIM Listing",
			filters=query,
			pluck="name",
			order_by="name asc",
			limit=LISTING_BATCH_SIZE,
		)
		if not names:
			break
		for name in names:
			refresh_listing(name)
			processed.append(name)
		last_name = names[-1]
		if len(names) < LISTING_BATCH_SIZE:
			break
	return processed


def _require_offer(name):
	row = _offer_row(name)
	if not row:
		frappe.throw(_("Sellable Offer is required."), frappe.ValidationError)
	return row


def _require_surface(name):
	row = _surface_row(name)
	if not row:
		frappe.throw(_("Sales Surface is required."), frappe.ValidationError)
	return row


def _assign_locale(doc):
	previous = doc.get_doc_before_save()
	changed = doc.is_new() or not previous or previous.locale != doc.locale
	assert_assignable_locale(doc.locale, newly_assigned=changed)


def _overwrite_derived_identity(doc, offer):
	sku = _sku_row(offer.sku)
	if not sku or not sku.erp_item:
		frappe.throw(
			_("Sellable Offer {0} has no item (SKU). Choose its SKU on the offer.").format(offer.name),
			frappe.ValidationError,
		)
	item_code = frappe.db.get_value("Item", sku.erp_item, "item_code")
	doc.sku = sku.name
	doc.product_model = sku.product_model
	doc.item_code = item_code
	doc.variant_label = frappe.db.get_value("PIM SKU", sku.name, "variant_label") or None
	doc.store_sku = frappe.db.get_value("PIM Sellable Offer", offer.name, "store_sku") or None
	doc.listing_title = listing_title_for(sku.product_model, sku.name, offer)


def listing_title_for(product_model, sku_name, offer):
	"""What the listing is, in words: product, the item's variant, and the offer.

	"Azar Paint - 4 L / Cream - 1 bucket" instead of four rows that all read "1 bucket".
	"""
	product_name = (
		frappe.db.get_value("PIM Product Model", product_model, "product_name") if product_model else None
	)
	variant_label = frappe.db.get_value("PIM SKU", sku_name, "variant_label") if sku_name else None
	offer_label = frappe.db.get_value("PIM Sellable Offer", offer.name, "display_label")
	parts = [product_name or product_model, variant_label, offer_label]
	return " - ".join(str(part).strip() for part in parts if part and str(part).strip())[:300]


def _reject_duplicate_listing(doc):
	existing = frappe.db.get_value("PIM Listing", {"listing_key": doc.listing_key}, "name")
	if existing and existing != doc.name:
		frappe.throw(
			_(
				"This offer already has a listing on that sales surface in that language. Open that listing and use it."
			),
			frappe.ValidationError,
		)


def _validate_listing_audiences(doc, surface):
	previous = doc.get_doc_before_save()
	previous_audiences = set()
	if previous:
		previous_audiences = {row.audience for row in previous.listing_audiences or [] if row.audience}
	allowed = _allowed_audiences(surface.name)
	seen = set()
	for row in doc.listing_audiences or []:
		if not row.audience or not frappe.db.exists("PIM Audience", row.audience):
			frappe.throw(_("Listing audience is required."), frappe.ValidationError)
		if row.audience in seen:
			frappe.throw(
				_("Audience {0} is already on this listing.").format(row.audience),
				frappe.ValidationError,
			)
		seen.add(row.audience)
		if row.audience in previous_audiences:
			continue
		enabled = frappe.db.get_value("PIM Audience", row.audience, "enabled")
		if not int(enabled or 0):
			frappe.throw(
				_("Audience {0} is disabled and cannot be newly assigned.").format(row.audience),
				frappe.ValidationError,
			)
		if row.audience not in allowed:
			frappe.throw(
				_("Audience {0} is not allowed on Sales Surface {1}.").format(row.audience, surface.name),
				frappe.ValidationError,
			)


def _reject_new_disabled_target(doc, offer, surface):
	if not int(doc.enabled or 0):
		return
	previous = doc.get_doc_before_save()
	offer_is_new = doc.is_new() or not previous or previous.sellable_offer != doc.sellable_offer
	surface_is_new = doc.is_new() or not previous or previous.sales_surface != doc.sales_surface
	enabling = doc.is_new() or not previous or not int(previous.enabled or 0)
	if (offer_is_new or enabling) and not int(offer.enabled or 0):
		frappe.throw(
			_("Sellable Offer {0} is disabled and cannot be newly listed.").format(offer.name),
			frappe.ValidationError,
		)
	if (surface_is_new or enabling) and not int(surface.enabled or 0):
		frappe.throw(
			_("Sales Surface {0} is disabled and cannot receive a new listing.").format(surface.name),
			frappe.ValidationError,
		)


def _base_ready(product_name):
	if not product_name or not frappe.db.exists("PIM Product Model", product_name):
		return False
	from cetech_pim.services.health import assess_product

	product = frappe.get_doc("PIM Product Model", product_name)
	return assess_product(product).readiness.state == "Ready"


def _content_row(product_name, locale):
	if not product_name or not locale or not frappe.db.exists("DocType", "PIM Localized Content"):
		return None
	return frappe.db.get_value(
		"PIM Localized Content",
		{"product_model": product_name, "locale": locale},
		["title", "short_description", "long_description"],
		as_dict=True,
	)


def _allowed_audiences(surface):
	if not surface or not frappe.db.exists("DocType", "PIM Surface Audience"):
		return set()
	return set(
		frappe.get_all(
			"PIM Surface Audience",
			filters={"parent": surface, "parenttype": "PIM Sales Surface"},
			pluck="audience",
		)
	)


def _offer_row(name):
	if not name or not frappe.db.exists("PIM Sellable Offer", name):
		return None
	return frappe.db.get_value(
		"PIM Sellable Offer",
		name,
		["name", "sku", "enabled", "offer_mapping"],
		as_dict=True,
	)


def _sku_row(name):
	if not name or not frappe.db.exists("PIM SKU", name):
		return None
	return frappe.db.get_value(
		"PIM SKU",
		name,
		["name", "product_model", "erp_item", "enabled"],
		as_dict=True,
	)


def _surface_row(name):
	if not name or not frappe.db.exists("PIM Sales Surface", name):
		return None
	return frappe.db.get_value(
		"PIM Sales Surface",
		name,
		["name", "external_instance", "enabled", "requires_erp_uom_mapping"],
		as_dict=True,
	)


def _instance_row(name):
	if not name or not frappe.db.exists("PIM External Instance", name):
		return None
	return frappe.db.get_value(
		"PIM External Instance",
		name,
		["name", "external_system", "enabled", "environment"],
		as_dict=True,
	)


def _system_row(name):
	if not name or not frappe.db.exists("PIM External System", name):
		return None
	return frappe.db.get_value("PIM External System", name, ["name", "enabled"], as_dict=True)
