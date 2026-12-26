# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Editorial review, revision freshness, and internal publication eligibility.

Completeness and readiness are computed facts. Editorial state is the human
process. Approval freshness says whether that human decision still covers the
current revision. Approval never overrides a Not Ready result, and nothing
here publishes to an external system.
"""

from dataclasses import dataclass

import frappe
from frappe import _

from cetech_pim.services.offers import sold_to
from cetech_pim.services.read_once import one_reading

EDITABLE_STATES = frozenset({"Draft", "Enrichment"})
ENRICH_ROLES = frozenset({"PIM Editor", "PIM Manager", "System Manager"})
PRODUCT_AUDIT = (
	"submitted_by",
	"submitted_on",
	"reviewed_revision",
	"reviewed_by",
	"reviewed_on",
	"approved_revision",
	"approved_by",
	"approved_on",
	"changes_requested_by",
	"changes_requested_on",
	"changes_requested_reason",
	"changes_requested_step",
	"changes_requested_revision",
)
# The step a reason is about is a step of the product's page: a listing has none.
ABOUT_STEP = "changes_requested_step"
# The revision a product had when it was sent back: while it still has it, nothing on the product
# has been changed since. The product's page says so before it is sent again; nothing is refused.
SENT_BACK_REVISION = "changes_requested_revision"
LISTING_AUDIT = tuple(field for field in PRODUCT_AUDIT if field not in (ABOUT_STEP, SENT_BACK_REVISION))
REVIEWED_RECORDS = ("PIM Product Model", "PIM Listing")
# What a person wrote when asked what has to change is kept for these seconds, for the
# Request Changes step that follows it.
CHANGE_REASON_KEY = "pim_change_reason"
# The steps a reason can be about, as the product keeps them (`changes_requested_step`). The review
# is not one of them: nothing is changed there.
ABOUT_STEPS = ("Step 1", "Step 2", "Step 3", "Step 4")
CHANGE_REASON_SECONDS = 10 * 60
CHANGE_REASON_LENGTH = 1000
PRODUCT_FIELDS = (
	"product_model_code",
	"product_name",
	"product_family",
	"brand",
	"manufacturer_model",
	"lifecycle_status",
	"enabled",
	"primary_category",
)
LISTING_FIELDS = ("sellable_offer", "sales_surface", "locale", "enabled")
CONTENT_FIELDS = (
	"title",
	"short_description",
	"short_description_html",
	"long_description",
	"applications_text",
	"seo_title",
	"meta_description",
	"search_keyword",
	"slug",
	"locale",
	"product_model",
)
OFFER_FIELDS = ("display_label", "quantity", "erp_uom", "pack_unit", "store_sku", "enabled")
ASSET_FIELDS = ("asset_name", "asset_kind", "file", "external_url", "description", "content_hash")
PLACEMENT_FIELDS = ("product_model", "media_asset", "media_role", "enabled", "alt_text", "only_where_chosen")


@dataclass(frozen=True)
class PublicationEligibility:
	"""Internal gate only. This result does not publish anything."""

	eligible: bool
	reasons: tuple
	product_approval_current: bool
	listing_approval_current: bool
	listing_readiness: str
	product_readiness: str


def apply_product_review(doc):
	"""Maintain product revision and approval metadata during save."""
	previous = doc.get_doc_before_save()
	_restore_audit(doc, previous, PRODUCT_AUDIT)
	if not doc.editorial_state:
		doc.editorial_state = "Draft"
	if not previous:
		_reject_forged_initial_state(doc)
		doc.editorial_revision = 1
	elif not frappe.flags.pim_skip_revision:
		doc.editorial_revision = int(previous.editorial_revision or 0) or 1
		if _product_material_changed(doc, previous):
			_reject_locked_edit(previous)
			doc.editorial_revision = int(previous.editorial_revision or 0) + 1
		_apply_transition(doc, previous, kind="product")
	doc.approval_current = cached_product_approval(doc)


def apply_listing_review(doc):
	"""Maintain listing revision and approval metadata during save."""
	previous = doc.get_doc_before_save()
	_restore_audit(doc, previous, LISTING_AUDIT)
	if not doc.editorial_state:
		doc.editorial_state = "Draft"
	if not previous:
		_reject_forged_initial_state(doc)
		doc.editorial_revision = 1
	elif not frappe.flags.pim_skip_revision:
		doc.editorial_revision = int(previous.editorial_revision or 0) or 1
		if _listing_material_changed(doc, previous):
			_reject_locked_edit(previous)
			doc.editorial_revision = int(previous.editorial_revision or 0) + 1
		_apply_transition(doc, previous, kind="listing")
	doc.approval_current = cached_listing_approval(doc)
	doc.product_approval_current = stored_product_approval(doc.product_model)


def cached_product_approval(doc):
	return _approval_flag(
		doc.editorial_state,
		doc.editorial_revision,
		doc.approved_revision,
		doc.base_publication_readiness,
	)


def cached_listing_approval(doc):
	return _approval_flag(
		doc.editorial_state,
		doc.editorial_revision,
		doc.approved_revision,
		doc.listing_readiness,
	)


def stored_product_approval(product_model):
	"""The product's saved approval flag, as its own list and form show it."""
	if not product_model:
		return 0
	return int(frappe.db.get_value("PIM Product Model", product_model, "approval_current") or 0)


def sync_listing_product_approval(product_model, flag=None):
	"""Copy the product's approval flag onto its listings.

	A listing keeps its own approval. This flag only lets the listing list and
	form say that the product behind it needs approval again. It is a cache:
	it does not change a revision, an approval, or ``modified``.
	"""
	if not product_model or not frappe.db.exists("DocType", "PIM Listing"):
		return
	if not frappe.db.has_column("PIM Listing", "product_approval_current"):
		return
	if flag is None:
		flag = stored_product_approval(product_model)
	frappe.db.sql(
		"""
		update `tabPIM Listing`
		set product_approval_current = %s
		where product_model = %s and ifnull(product_approval_current, 0) != %s
		""",
		(int(flag), product_model, int(flag)),
	)


def bump_product_revision(name):
	"""Atomically advance one product revision and refresh its approval flag."""
	if not name or frappe.flags.pim_skip_revision:
		return
	if not frappe.db.exists("PIM Product Model", name):
		return
	row = frappe.db.sql(
		"""
		select editorial_revision, editorial_state, approved_revision, base_publication_readiness
		from `tabPIM Product Model`
		where name = %s
		for update
		""",
		name,
		as_dict=True,
	)
	if not row:
		return
	current = row[0]
	revision = int(current.editorial_revision or 0) + 1
	frappe.db.set_value(
		"PIM Product Model",
		name,
		{
			"editorial_revision": revision,
			"approval_current": _approval_flag(
				current.editorial_state,
				revision,
				current.approved_revision,
				current.base_publication_readiness,
			),
		},
		update_modified=False,
	)
	sync_listing_product_approval(name)


def bump_products(names):
	for name in sorted({name for name in names if name}):
		bump_product_revision(name)


def bump_listing_revision(name):
	"""Atomically advance one listing revision. The row lock prevents two writers storing the same number."""
	if not name or frappe.flags.pim_skip_revision:
		return
	if not frappe.db.exists("PIM Listing", name):
		return
	row = frappe.db.sql(
		"""
		select editorial_revision, editorial_state, approved_revision, listing_readiness
		from `tabPIM Listing`
		where name = %s
		for update
		""",
		name,
		as_dict=True,
	)
	if not row:
		return
	current = row[0]
	revision = int(current.editorial_revision or 0) + 1
	frappe.db.set_value(
		"PIM Listing",
		name,
		{
			"editorial_revision": revision,
			"approval_current": _approval_flag(
				current.editorial_state,
				revision,
				current.approved_revision,
				current.listing_readiness,
			),
		},
		update_modified=False,
	)


def bump_listings_for_offer(offer):
	if not offer or not frappe.db.exists("DocType", "PIM Listing"):
		return
	for name in frappe.get_all("PIM Listing", filters={"sellable_offer": offer}, pluck="name"):
		bump_listing_revision(name)


def products_using_category(category):
	if not category:
		return []
	names = set(frappe.get_all("PIM Product Model", filters={"primary_category": category}, pluck="name"))
	if frappe.db.exists("DocType", "PIM Product Category"):
		names.update(
			frappe.get_all(
				"PIM Product Category",
				filters={"category": category, "parenttype": "PIM Product Model"},
				pluck="parent",
			)
		)
	return sorted(name for name in names if name)


def products_using_application(application):
	if not application or not frappe.db.exists("DocType", "PIM Product Application"):
		return []
	return sorted(
		{
			name
			for name in frappe.get_all(
				"PIM Product Application",
				filters={"application": application, "parenttype": "PIM Product Model"},
				pluck="parent",
			)
			if name
		}
	)


def products_using_asset(asset):
	if not asset or not frappe.db.exists("DocType", "PIM Product Media"):
		return []
	return sorted(
		{
			name
			for name in frappe.get_all(
				"PIM Product Media", filters={"media_asset": asset}, pluck="product_model"
			)
			if name
		}
	)


def product_approval_is_current(name):
	"""Recompute product approval from the stored revision and a fresh readiness assessment."""
	if not name or not frappe.db.exists("PIM Product Model", name):
		return False
	row = frappe.db.get_value(
		"PIM Product Model",
		name,
		["editorial_state", "editorial_revision", "approved_revision"],
		as_dict=True,
	)
	if not row or row.editorial_state != "Approved":
		return False
	if int(row.approved_revision or 0) != int(row.editorial_revision or 0):
		return False
	from cetech_pim.services.health import product_is_ready

	return product_is_ready(name)


def evaluate_publication_eligibility(listing_name):
	"""Say whether a listing is internally eligible. This does not call a channel."""
	with one_reading():
		return _eligibility(listing_name)


def _eligibility(listing_name):
	if not listing_name or not frappe.db.exists("PIM Listing", listing_name):
		return PublicationEligibility(
			eligible=False,
			reasons=(_("Listing is required."),),
			product_approval_current=False,
			listing_approval_current=False,
			listing_readiness="Not Ready",
			product_readiness="Not Ready",
		)
	from cetech_pim.services.listings import listing_readiness

	listing = frappe.get_doc("PIM Listing", listing_name)
	readiness = listing_readiness(listing)
	product_current = product_approval_is_current(listing.product_model)
	product_ready = False
	if listing.product_model:
		from cetech_pim.services.health import product_is_ready

		product_ready = product_is_ready(listing.product_model)
	listing_current = (
		listing.editorial_state == "Approved"
		and int(listing.approved_revision or 0) == int(listing.editorial_revision or 0)
		and readiness.ready
	)
	reasons = []
	if not product_ready:
		reasons.append(_("The product is not ready yet. Open it and clear its blocking findings."))
	if not product_current:
		reasons.append(
			_(
				"The product is not approved, or it was changed after it was approved. Have the product reviewed and approved first."
			)
		)
	if not readiness.ready:
		reasons.extend(readiness.reasons)
	if listing.editorial_state in ("Ready for Review", "Reviewed"):
		# Already sent for review: the next step is the review or the approval, not sending it.
		reasons.append(
			_("This listing is waiting for review or approval. Have it reviewed and approved first.")
		)
	elif listing.editorial_state != "Approved" or int(listing.approved_revision or 0) != int(
		listing.editorial_revision or 0
	):
		reasons.append(
			_(
				"This listing is not approved, or it was changed after it was approved. Send it for review and have it approved first."
			)
		)
	return PublicationEligibility(
		eligible=not reasons,
		reasons=tuple(reasons),
		product_approval_current=product_current,
		listing_approval_current=listing_current,
		listing_readiness=readiness.state,
		product_readiness="Ready" if product_ready else "Not Ready",
	)


def content_is_material(doc):
	"""Customer-facing copy, SEO, benefits, locale, or the product the copy belongs to."""
	previous = doc.get_doc_before_save()
	if not previous:
		return True
	if values_changed(doc, previous, CONTENT_FIELDS):
		return True
	return _rows_changed(doc.get("benefits"), previous.get("benefits"), ("benefit_text", "sort_order"))


def placement_is_material(doc):
	"""A media placement change. The single-slot key alone is not editorial content."""
	previous = doc.get_doc_before_save()
	if not previous:
		return True
	return (
		values_changed(doc, previous, PLACEMENT_FIELDS)
		or _rows_changed(
			doc.get("shown_versions"),
			previous.get("shown_versions"),
			("attribute", "value_option", "value_key"),
		)
		# Which way of selling it shows (D77) is in the sealed copy too.
		or _rows_changed(doc.get("shown_units"), previous.get("shown_units"), ("unit_key",))
	)


def asset_source_is_material(doc):
	"""Asset source or description. Enabling or disabling the asset is a readiness change."""
	previous = doc.get_doc_before_save()
	if not previous:
		return False
	return values_changed(doc, previous, ASSET_FIELDS)


def sku_relationship_is_material(doc):
	"""The SKU's ERP Item, product assignment, or variant values. Fetched Item fields are not enrichment."""
	previous = doc.get_doc_before_save()
	if not previous:
		return True
	if previous.erp_item != doc.erp_item or previous.product_model != doc.product_model:
		return True
	# Variant values are customer-facing: 4 L becoming 10 L needs a fresh approval.
	from cetech_pim.services.variants import variant_signature

	return variant_signature(previous) != variant_signature(doc)


def offer_presentation_is_material(doc):
	"""Commercial presentation of an offer. Price and stock stay on the ERP Item."""
	previous = doc.get_doc_before_save()
	if not previous:
		return False
	return values_changed(doc, previous, OFFER_FIELDS) or sold_to(doc) != sold_to(previous)


def values_changed(current, previous, fields):
	if not previous:
		return True
	return any(current.get(field) != previous.get(field) for field in fields)


def push_revision_skip():
	token = frappe.flags.pim_skip_revision
	frappe.flags.pim_skip_revision = True
	return token


def pop_revision_skip(token):
	frappe.flags.pim_skip_revision = token


def _apply_transition(doc, previous, kind):
	old = (previous.editorial_state if previous else None) or "Draft"
	new = doc.editorial_state or old
	if not previous or old == new:
		return
	if new == "Ready for Review":
		_require_ready(doc, kind)
		doc.submitted_by = frappe.session.user
		doc.submitted_on = frappe.utils.now()
		# A new round: what was asked for last time has been dealt with.
		doc.changes_requested_by = None
		doc.changes_requested_on = None
		doc.changes_requested_reason = None
		if kind == "product":
			doc.set(ABOUT_STEP, None)
			doc.set(SENT_BACK_REVISION, 0)
	elif new == "Enrichment" and old in ("Ready for Review", "Reviewed"):
		# Request Changes. Who sent it back, when, and what they wrote when the form asked.
		doc.changes_requested_by = frappe.session.user
		doc.changes_requested_on = frappe.utils.now()
		doc.changes_requested_reason = _take_change_reason(doc.doctype, doc.name)
		if kind == "product":
			doc.set(ABOUT_STEP, _take_change_step(doc.doctype, doc.name))
			doc.set(SENT_BACK_REVISION, frappe.utils.cint(doc.editorial_revision))
	elif new == "Reviewed":
		_require_ready(doc, kind)
		_require_another_person(doc, kind, "review")
		doc.reviewed_by = frappe.session.user
		doc.reviewed_on = frappe.utils.now()
		doc.reviewed_revision = doc.editorial_revision
	elif new == "Approved":
		_require_ready(doc, kind)
		_require_another_person(doc, kind, "approve")
		if int(doc.reviewed_revision or 0) != int(doc.editorial_revision or 0):
			frappe.throw(
				_("The review is stale. Send this back to Enrichment and review the current revision."),
				frappe.ValidationError,
			)
		if kind == "listing":
			_require_current_product_approval(doc)
			from cetech_pim.services.offers import fix_store_sku

			fix_store_sku(doc.sellable_offer)
		doc.approved_by = frappe.session.user
		doc.approved_on = frappe.utils.now()
		doc.approved_revision = doc.editorial_revision


@frappe.whitelist()
def note_change_reason(doctype, name, reason, step=None):
	"""Keep what has to change, for the Request Changes step the person takes next.

	The form asks before it sends the record back, and the step itself reloads the record,
	so the words cannot travel with it. They are kept for that person and that record for a
	few minutes and written on the record when it goes back to Enrichment (`_apply_transition`).
	Nothing is written here, and a step that is refused leaves no trace.

	``step``: for a product, the step of its page the reason is about, as the record keeps it
	("Step 1" to "Step 4"); anything else is kept as "not said".
	"""
	if doctype not in REVIEWED_RECORDS or not name or not frappe.db.exists(doctype, name):
		frappe.throw(_("This record does not exist any more. Reload the page."), frappe.ValidationError)
	if not frappe.has_permission(doctype, "read", doc=name):
		frappe.throw(
			_("Your login may not open this record. Ask a PIM Manager if it should."), frappe.PermissionError
		)
	reason = frappe.utils.cstr(reason).replace("\r\n", "\n").strip()
	if not reason:
		frappe.throw(
			_("Write what has to change, so that the person who gets this record back knows what to do."),
			frappe.ValidationError,
		)
	frappe.cache.set_value(
		_change_reason_key(doctype, name),
		reason[:CHANGE_REASON_LENGTH],
		expires_in_sec=CHANGE_REASON_SECONDS,
	)
	# Always written, so that a step said for an earlier try that was refused is not taken now.
	frappe.cache.set_value(
		_change_step_key(doctype, name),
		step if step in ABOUT_STEPS else "",
		expires_in_sec=CHANGE_REASON_SECONDS,
	)
	return {"kept": True}


def _change_reason_key(doctype, name):
	return f"{CHANGE_REASON_KEY}:{frappe.session.user}:{doctype}:{name}"


def _take_change_reason(doctype, name):
	key = _change_reason_key(doctype, name)
	reason = frappe.cache.get_value(key)
	frappe.cache.delete_value(key)
	return reason or None


def _change_step_key(doctype, name):
	return f"{CHANGE_REASON_KEY}:step:{frappe.session.user}:{doctype}:{name}"


def _take_change_step(doctype, name):
	key = _change_step_key(doctype, name)
	step = frappe.cache.get_value(key)
	frappe.cache.delete_value(key)
	return step if step in ABOUT_STEPS else None


def may_delete_approved():
	"""A System Manager is not held back by decision D27."""
	return frappe.session.user == "Administrator" or "System Manager" in frappe.get_roles()


def refuse_deleting_approved(doc):
	"""Decision D27: a product or listing that has ever been approved is retired, not deleted.

	Its approval marks are never cleared, so a record reopened after approval is still covered.
	What was never approved may be deleted by whoever has the right to. Remove example products
	takes example records away whatever their state, and a System Manager is not held back.
	"""
	if not doc.get("approved_on"):
		return
	from cetech_pim.services.examples import REMOVAL_FLAG

	if doc.flags.get(REMOVAL_FLAG):
		return
	if may_delete_approved():
		return
	if doc.doctype == "PIM Listing":
		message = _(
			"This listing has been approved, so it cannot be deleted. To take it out of use, Reopen it "
			"and untick Enabled."
		)
	else:
		message = _(
			"This product has been approved, so it cannot be deleted. To take it off sale now, press Stop "
			"selling this on its page. To take it out of use for good, Reopen it and set Lifecycle Status "
			"to Discontinued or Archived: that takes it off sale online too."
		)
	frappe.throw(message, frappe.ValidationError)


SETTING_FIELD = "different_person_approval"
# The two actions the person who submitted a record may not take on it.
OTHER_PERSON_ACTIONS = ("Mark Reviewed", "Approve")


def different_person_required():
	"""Whether the submitter is barred from reviewing and approving. On unless switched off.

	A site that has never saved the setting is treated as on, the same as a new one.
	"""
	value = _stored_setting()
	return True if value is None else bool(frappe.utils.cint(value))


def _stored_setting():
	"""The raw stored value, or None when the setting was never saved."""
	rows = frappe.db.sql(
		"select `value` from `tabSingles` where `doctype` = %s and `field` = %s",
		("PIM Settings", SETTING_FIELD),
	)
	return rows[0][0] if rows else None


def ensure_review_settings():
	"""Store the rule as on where it was never stored. A site that turned it off keeps that."""
	if not frappe.db.exists("DocType", "PIM Settings"):
		return
	if not frappe.get_meta("PIM Settings").has_field(SETTING_FIELD):
		return
	if _stored_setting() is None:
		frappe.db.set_single_value("PIM Settings", SETTING_FIELD, 1)


def tell_when_the_rule_changes(settings, was_on):
	"""Tell every System Manager when PIM Settings is saved with this rule switched on or off.

	Who changed it, when, and from what to what is kept by Frappe's own version of PIM Settings. The
	person who changed it is told as well, so that a change made with someone's login does not
	pass them by.
	"""
	is_on = bool(frappe.utils.cint(settings.get(SETTING_FIELD)))
	if was_on == is_on:
		return
	from frappe.desk.doctype.notification_log.notification_log import enqueue_create_notification

	who = frappe.utils.get_fullname(frappe.session.user)
	if who != frappe.session.user:
		who = f"{who} ({frappe.session.user})"
	when = frappe.utils.format_datetime(frappe.utils.now_datetime(), "d MMMM yyyy, HH:mm")
	rule = _("Submitter Cannot Review or Approve")
	if is_on:
		subject = _(
			"{0} was switched on by {1} on {2}. Someone else than the sender has to review and approve again."
		)
	else:
		subject = _(
			"{0} was switched off by {1} on {2}. The person who sends a product for review can now also "
			"approve it. If this was not meant, tick the box again in PIM Settings, under Checking."
		)
	enqueue_create_notification(
		_system_managers(),
		{
			"type": "Alert",
			"document_type": "PIM Settings",
			"document_name": "PIM Settings",
			"subject": subject.format(rule, frappe.utils.escape_html(who), when),
			"link": "/desk/pim-settings",
		},
	)


def _system_managers():
	"""Every enabled desk login that is a System Manager, by email."""
	holders = frappe.get_all(
		"Has Role", filters={"role": "System Manager", "parenttype": "User"}, pluck="parent", distinct=True
	)
	return frappe.get_all(
		"User",
		filters={"name": ("in", holders or [""]), "enabled": 1, "user_type": "System User"},
		pluck="email",
	)


def submitted_by_current_user(doc):
	"""True when the rule is on and the signed-in person is the one who sent this for review."""
	submitter = doc.get("submitted_by")
	return bool(submitter) and submitter == frappe.session.user and different_person_required()


def _require_another_person(doc, kind, step):
	if not submitted_by_current_user(doc):
		return
	record = _("product") if kind == "product" else _("listing")
	if step == "review":
		message = _(
			"You sent this {0} for review yourself, so you cannot also mark it reviewed. "
			"Another PIM Reviewer has to do that."
		)
	else:
		message = _(
			"You sent this {0} for review yourself, so you cannot also approve it. "
			"Another PIM Manager has to do that."
		)
	frappe.throw(message.format(record), frappe.ValidationError)


READINESS_REASONS_SHOWN = 8


def _not_ready_reasons(doc, kind):
	"""What still stops a record, in the words the panel at its top uses (team 1's pilot, A2 step 8)."""
	try:
		if kind == "product":
			from cetech_pim.services.readiness import evaluate_base_readiness

			return list(evaluate_base_readiness(doc).reasons)
		from cetech_pim.services.listings import listing_readiness

		return list(listing_readiness(doc).reasons)
	except Exception:
		# The refusal must still be given if the reasons cannot be worked out.
		frappe.clear_last_message()
		return []


def _require_ready(doc, kind):
	if kind == "product":
		if doc.base_publication_readiness == "Ready":
			return
		message = _("This product is not ready, so it cannot move forward in review.")
	else:
		if doc.listing_readiness == "Ready":
			return
		message = _("This listing is not ready, so it cannot move forward in review.")
	where = (
		_("The list under Catalogue Health, on the product's Checking tab, says where to enter each one.")
		if kind == "product"
		else _("Listing checks and preparation details, in the panel at the top of the listing, says more.")
	)
	reasons = _not_ready_reasons(doc, kind)
	if reasons:
		shown = reasons[:READINESS_REASONS_SHOWN]
		message += " " + _("Still needed:") + "<ul>"
		message += "".join(f"<li>{frappe.utils.escape_html(reason)}</li>" for reason in shown) + "</ul>"
		if len(reasons) > len(shown):
			message += _("and {0} more.").format(len(reasons) - len(shown)) + " "
	else:
		message += " "
	frappe.throw(message + where, frappe.ValidationError)


def _require_current_product_approval(doc):
	if not product_approval_is_current(doc.product_model):
		frappe.throw(
			_(
				"Listing approval requires a current product approval. The product must be Approved and not stale."
			),
			frappe.ValidationError,
		)


def _reject_forged_initial_state(doc):
	if doc.editorial_state not in (None, "", "Draft"):
		frappe.throw(_("A new record starts in Draft."), frappe.ValidationError)


def _reject_locked_edit(previous):
	state = previous.editorial_state or "Draft"
	if state not in EDITABLE_STATES:
		frappe.throw(
			_("Reopen this record to Enrichment before changing reviewed information."),
			frappe.ValidationError,
		)
	if not _can_enrich():
		frappe.throw(
			_("Only a PIM Editor or PIM Manager can change these details."),
			frappe.ValidationError,
		)


def _can_enrich():
	if frappe.session.user == "Administrator":
		return True
	return bool(ENRICH_ROLES.intersection(frappe.get_roles()))


def who_sends_back(state):
	"""Who sends a product back with Request Changes from this stage, in a message's words.

	As the workflow gives the step (`workflows.py`): a PIM Reviewer while the product waits
	for review, a PIM Manager once it is reviewed and waits for approval.
	"""
	return _("a PIM Reviewer") if state == "Ready for Review" else _("a PIM Manager")


SEND_BACK_ACTION = "Request Changes"


def may_send_back(state, product=None):
	"""True when the signed-in person may send a product at this stage back with Request Changes.

	The lock lines then tell this person to send it back themself, where they tell everyone else
	whom to ask (W53, 5 Dec 2026: a PIM Reviewer was told to ask a PIM Reviewer). Read from the
	product's review workflow as migrate installs it (`workflows.py`): a Request Changes step from
	this stage that one of the person's roles holds. Today that is a PIM Reviewer while the product
	waits for review, a PIM Manager once it is reviewed, and a System Manager at both. The person
	who sent the product for review is not held back here: the rule on that (`_require_another_person`)
	covers Mark Reviewed and Approve, not Request Changes. Should a step carry a condition or refuse
	self-approval, it counts only when it is met for the product given; without the product it does
	not count, and the person is told whom to ask, as before.
	"""
	from frappe.model.workflow import (
		get_workflow_name,
		has_approval_access,
		is_transition_condition_satisfied,
	)

	workflow_name = get_workflow_name("PIM Product Model")
	if not workflow_name or not state:
		return False
	roles = set(frappe.get_roles())
	doc = None
	for step in frappe.get_cached_doc("Workflow", workflow_name).transitions:
		if step.state != state or step.action != SEND_BACK_ACTION or step.allowed not in roles:
			continue
		if not step.condition and step.allow_self_approval:
			return True
		if not product or not frappe.db.exists("PIM Product Model", product):
			continue
		doc = doc or frappe.get_doc("PIM Product Model", product)
		if is_transition_condition_satisfied(step, doc) and has_approval_access(
			frappe.session.user, doc, step
		):
			return True
	return False


def _restore_audit(doc, previous, fields):
	if not previous:
		for field in fields:
			doc.set(field, None)
		return
	for field in fields:
		doc.set(field, previous.get(field))


def _product_material_changed(doc, previous):
	if values_changed(doc, previous, PRODUCT_FIELDS):
		return True
	from cetech_pim.services.google_categories import confirmed_google_category

	# The confirmed Google category goes into the snapshot; a proposal does not.
	if confirmed_google_category(doc) != confirmed_google_category(previous):
		return True
	if _rows_changed(
		doc.get("attribute_values"),
		previous.get("attribute_values"),
		(
			"attribute",
			"value_text",
			"value_long_text",
			"value_integer",
			"value_decimal",
			"value_boolean",
			"value_date",
			"value_option",
			"measurement_value",
			"measurement_uom",
			"value_link_doctype",
			"value_link_name",
			"value_url",
		),
	):
		return True
	if _rows_changed(doc.get("additional_categories"), previous.get("additional_categories"), ("category",)):
		return True
	return _rows_changed(doc.get("applications"), previous.get("applications"), ("application",))


def _listing_material_changed(doc, previous):
	if values_changed(doc, previous, LISTING_FIELDS):
		return True
	return _rows_changed(doc.get("listing_audiences"), previous.get("listing_audiences"), ("audience",))


def _rows_changed(current, previous, fields):
	return _row_signature(current, fields) != _row_signature(previous, fields)


def _row_signature(rows, fields):
	signature = []
	for row in rows or []:
		data = row.as_dict() if hasattr(row, "as_dict") else dict(row)
		signature.append(tuple("" if data.get(field) is None else str(data.get(field)) for field in fields))
	return tuple(sorted(signature))


def _approval_flag(state, editorial_revision, approved_revision, readiness):
	return int(
		state == "Approved"
		and int(approved_revision or 0) == int(editorial_revision or 0)
		and readiness == "Ready"
	)
