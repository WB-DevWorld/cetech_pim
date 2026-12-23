# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""External systems, instances, audiences, surfaces, and entity mappings.

An External System is a platform family. An External Instance is one
environment of that platform. Staging and production IDs never share a
namespace. This module stores identity only. It does not call a network API,
and it does not store credentials.
"""

import re
from urllib.parse import urlparse

import frappe
from frappe import _

from cetech_pim.services.attributes import CODE_PATTERN
from cetech_pim.services.locales import assert_assignable_locale

SYSTEM_KINDS = (
	"Commerce",
	"ERP Website",
	"Marketplace",
	"Product Feed",
	"Social Commerce",
	"Internal",
)
ENVIRONMENTS = ("Development", "Staging", "Production")
SURFACE_KINDS = (
	"Ecommerce",
	"POS",
	"Marketplace",
	"Product Feed",
	"Social Commerce",
	"Internal Catalogue",
)
MAPPING_DOCTYPES = (
	"PIM Product Model",
	"PIM SKU",
	"PIM Sellable Offer",
	"PIM Category",
	"PIM Media Asset",
	"PIM Listing",
)
BLANK_LOCALE = "-"
# Apps that work with a kind of store declare it in their hooks.py (decision D28), for example
# the store app: pim_store_systems = {"woocommerce": "WooCommerce"}. The key is the System Code,
# the value is what the Manager is shown. The PIM itself declares none.
STORE_SYSTEMS_HOOK = "pim_store_systems"
# Record codes the PIM gives a store and a sales surface (decision D28). A code that is sent, as
# older scripts and the tests do, is kept.
INSTANCE_CODE_PREFIX = "PIM-STORE-"
SURFACE_CODE_PREFIX = "PIM-SURFACE-"
ISSUED_INSTANCE_CODE = re.compile(r"^PIM-STORE-\d{5,}$")
ISSUED_SURFACE_CODE = re.compile(r"^PIM-SURFACE-\d{5,}$")
SEEDED_AUDIENCES = (
	("retail", "Retail", "Retail customers."),
	("b2b", "B2B", "Business customers."),
	("dealer", "Dealer", "Dealer accounts."),
	("contractor", "Contractor", "Trade contractors."),
	("corporate", "Corporate", "Corporate buyers."),
	("internal_pos", "Internal POS", "Staff selling at a till."),
)


def ensure_audiences():
	"""Insert the baseline audience vocabulary once.

	A later migrate does not recreate a deleted audience and does not turn a
	disabled audience back on. Audiences are ordinary records: they can be
	disabled, and they can be deleted while nothing references them.
	"""
	if not frappe.db.exists("DocType", "PIM Audience"):
		return
	for code, label, description in SEEDED_AUDIENCES:
		if frappe.db.exists("PIM Audience", code):
			continue
		frappe.get_doc(
			{
				"doctype": "PIM Audience",
				"audience_code": code,
				"audience_name": label,
				"description": description,
				"enabled": 1,
			}
		).insert(ignore_permissions=True)


def store_system_choices():
	"""The kinds of store the installed apps work with: System Code to the name shown. Last wins."""
	declared = frappe.get_hooks(STORE_SYSTEMS_HOOK) or {}
	return {code: labels[-1] for code, labels in declared.items() if labels}


@frappe.whitelist()
def read_store_system_choices(current=None):
	"""What the System Code box offers: the declared kinds, and a saved record's own code."""
	choices = [{"value": code, "label": label} for code, label in store_system_choices().items()]
	if current and current not in {row["value"] for row in choices}:
		choices.append({"value": current, "label": current})
	return choices


def assign_instance_code(doc):
	"""Give a new store its record code when none was sent: PIM-STORE-00001 and up."""
	_give_code(doc, "instance_code", INSTANCE_CODE_PREFIX)


def assign_surface_code(doc):
	"""Give a new sales surface its record code when none was sent: PIM-SURFACE-00001 and up."""
	_give_code(doc, "surface_code", SURFACE_CODE_PREFIX)


def _give_code(doc, fieldname, prefix):
	if (doc.get(fieldname) or "").strip():
		return
	from frappe.model.naming import getseries

	while True:
		code = f"{prefix}{getseries(prefix, 5)}"
		if not frappe.db.exists(doc.doctype, code):
			doc.set(fieldname, code)
			return


def validate_external_system(doc):
	_require_code(doc.system_code, "System Code", "woocommerce")
	if not (doc.system_name or "").strip():
		frappe.throw(_("System Name is required."), frappe.ValidationError)
	if doc.system_kind not in SYSTEM_KINDS:
		frappe.throw(_("System Kind is not a known platform family."), frappe.ValidationError)
	doc.system_name = doc.system_name.strip()


OUTBOUND_MODES = ("Disabled", "Dry Run", "Live")


def validate_external_instance(doc):
	_require_code(doc.instance_code, "Instance Code", "woo_training", issued=ISSUED_INSTANCE_CODE)
	if not (doc.instance_name or "").strip():
		frappe.throw(_("Instance Name is required."), frappe.ValidationError)
	if not doc.external_system or not frappe.db.exists("PIM External System", doc.external_system):
		frappe.throw(_("External System is required."), frappe.ValidationError)
	if doc.environment not in ENVIRONMENTS:
		frappe.throw(_("Environment must be Development, Staging, or Production."), frappe.ValidationError)
	if not doc.outbound_mode:
		doc.outbound_mode = "Disabled"
	if doc.outbound_mode not in OUTBOUND_MODES:
		frappe.throw(_("Outbound Mode must be Disabled, Dry Run, or Live."), frappe.ValidationError)
	doc.base_url = normalize_base_url(doc.base_url)
	doc.instance_name = doc.instance_name.strip()
	_reject_newly_enabled_on_disabled_system(doc)


def validate_audience(doc):
	_require_code(doc.audience_code, "Audience Code", "retail")
	if not (doc.audience_name or "").strip():
		frappe.throw(_("Audience Name is required."), frappe.ValidationError)
	doc.audience_name = doc.audience_name.strip()


def validate_sales_surface(doc):
	_require_code(doc.surface_code, "Surface Code", "training_b2c", issued=ISSUED_SURFACE_CODE)
	if not (doc.surface_name or "").strip():
		frappe.throw(_("Surface Name is required."), frappe.ValidationError)
	if doc.surface_kind not in SURFACE_KINDS:
		frappe.throw(_("Surface Kind is not a known kind of place."), frappe.ValidationError)
	if not doc.external_instance or not frappe.db.exists("PIM External Instance", doc.external_instance):
		frappe.throw(_("External Instance is required."), frappe.ValidationError)
	doc.surface_name = doc.surface_name.strip()
	_validate_surface_audiences(doc)
	if int(doc.enabled or 0) and not doc.allowed_audiences:
		frappe.throw(
			_("An enabled Sales Surface needs at least one allowed audience."),
			frappe.ValidationError,
		)
	_reject_newly_enabled_on_disabled_instance(doc)
	from cetech_pim.services.shop_media import validate_usual
	from cetech_pim.services.where_sold import validate_businesses_not_sold

	validate_usual(doc)

	validate_businesses_not_sold(doc)


def validate_mapping(doc):
	if doc.internal_doctype not in MAPPING_DOCTYPES:
		frappe.throw(_("That document cannot be mapped to an external id."), frappe.ValidationError)
	if not doc.internal_name or not frappe.db.exists(doc.internal_doctype, doc.internal_name):
		frappe.throw(_("Internal record is required."), frappe.ValidationError)
	if not doc.external_instance or not frappe.db.exists("PIM External Instance", doc.external_instance):
		frappe.throw(_("External Instance is required."), frappe.ValidationError)
	if not doc.external_entity_type or not CODE_PATTERN.match(doc.external_entity_type):
		frappe.throw(
			_("External Entity Type must be a stable code such as product or media."),
			frappe.ValidationError,
		)
	external_id = (doc.external_id or "").strip()
	if not external_id:
		frappe.throw(_("External ID is required."), frappe.ValidationError)
	doc.external_id = external_id
	if doc.locale:
		previous = doc.get_doc_before_save()
		changed = doc.is_new() or not previous or previous.locale != doc.locale
		assert_assignable_locale(doc.locale, newly_assigned=changed)
	else:
		doc.locale = None
	doc.internal_mapping_key = internal_mapping_key(doc)
	doc.remote_mapping_key = remote_mapping_key(doc)
	_reject_duplicate_mapping(doc)


def normalize_base_url(value):
	"""Return a canonical http(s) origin, or None when the field is blank.

	No request is made. A URL with a username or password is rejected.
	"""
	if value is None or not str(value).strip():
		return None
	text = str(value).strip()
	parsed = urlparse(text)
	if parsed.username or parsed.password or "@" in (parsed.netloc or ""):
		frappe.throw(
			_("Base URL must not contain a username or password."),
			frappe.ValidationError,
		)
	if parsed.scheme not in {"http", "https"} or not parsed.hostname:
		frappe.throw(_("Base URL must be an http or https address."), frappe.ValidationError)
	host = parsed.hostname.lower()
	if ":" in host:
		host = f"[{host}]"
	if parsed.port:
		host = f"{host}:{parsed.port}"
	path = (parsed.path or "").rstrip("/")
	return f"{parsed.scheme.lower()}://{host}{path}"


def internal_mapping_key(doc):
	return "|".join(
		(
			doc.external_instance,
			doc.internal_doctype,
			doc.internal_name,
			doc.external_entity_type,
			doc.locale or BLANK_LOCALE,
		)
	)


def remote_mapping_key(doc):
	return "|".join(
		(
			doc.external_instance,
			doc.external_entity_type,
			doc.external_id,
			doc.locale or BLANK_LOCALE,
		)
	)


def schedule_system_listing_refresh(system):
	_schedule_listings("refresh_system_listings", f"pim-listing-system-{system}", system=system)


def schedule_instance_listing_refresh(instance):
	_schedule_listings("refresh_instance_listings", f"pim-listing-instance-{instance}", instance=instance)


def schedule_surface_listing_refresh(surface):
	_schedule_listings("refresh_surface_listings", f"pim-listing-surface-{surface}", surface=surface)


def schedule_audience_listing_refresh(audience):
	_schedule_listings("refresh_audience_listings", f"pim-listing-audience-{audience}", audience=audience)


def _schedule_listings(function_name, job_id, **kwargs):
	if frappe.flags.pim_skip_health_schedule:
		return
	if not frappe.db.exists("DocType", "PIM Listing"):
		return
	from cetech_pim.services import listings

	function = getattr(listings, function_name)
	if frappe.flags.in_test:
		function(**kwargs)
		return
	frappe.enqueue(
		f"cetech_pim.services.listings.{function_name}",
		queue="default",
		timeout=30 * 60,
		enqueue_after_commit=True,
		job_id=job_id,
		deduplicate=True,
		**kwargs,
	)


def _require_code(value, label, example, issued=None):
	if value and issued is not None and issued.match(value):
		return
	if not value or not CODE_PATTERN.match(value):
		frappe.throw(
			_(
				"{0} must be small letters, digits and underscores, starting with a letter, such as {1}."
			).format(label, example),
			frappe.ValidationError,
		)


def _reject_newly_enabled_on_disabled_system(doc):
	if not int(doc.enabled or 0):
		return
	enabled = frappe.db.get_value("PIM External System", doc.external_system, "enabled")
	if int(enabled or 0):
		return
	previous = doc.get_doc_before_save()
	newly = (
		doc.is_new()
		or not previous
		or not int(previous.enabled or 0)
		or previous.external_system != doc.external_system
	)
	if newly:
		frappe.throw(
			_("External System {0} is disabled and cannot receive a new enabled instance.").format(
				doc.external_system
			),
			frappe.ValidationError,
		)


def _reject_newly_enabled_on_disabled_instance(doc):
	if not int(doc.enabled or 0):
		return
	enabled = frappe.db.get_value("PIM External Instance", doc.external_instance, "enabled")
	if int(enabled or 0):
		return
	previous = doc.get_doc_before_save()
	newly = (
		doc.is_new()
		or not previous
		or not int(previous.enabled or 0)
		or previous.external_instance != doc.external_instance
	)
	if newly:
		frappe.throw(
			_("External Instance {0} is disabled and cannot receive a new enabled surface.").format(
				doc.external_instance
			),
			frappe.ValidationError,
		)


def _validate_surface_audiences(doc):
	previous = doc.get_doc_before_save()
	previous_audiences = set()
	if previous:
		previous_audiences = {row.audience for row in previous.allowed_audiences or [] if row.audience}
	seen = set()
	for row in doc.allowed_audiences or []:
		if not row.audience or not frappe.db.exists("PIM Audience", row.audience):
			frappe.throw(_("Allowed audience is required."), frappe.ValidationError)
		if row.audience in seen:
			frappe.throw(
				_("Audience {0} is already allowed on this surface.").format(row.audience),
				frappe.ValidationError,
			)
		seen.add(row.audience)
		if row.audience not in previous_audiences:
			enabled = frappe.db.get_value("PIM Audience", row.audience, "enabled")
			if not int(enabled or 0):
				frappe.throw(
					_("Audience {0} is disabled and cannot be newly allowed.").format(row.audience),
					frappe.ValidationError,
				)


def _reject_duplicate_mapping(doc):
	internal = frappe.db.get_value(
		"PIM External Entity Mapping",
		{"internal_mapping_key": doc.internal_mapping_key},
		"name",
	)
	if internal and internal != doc.name:
		frappe.throw(
			_(
				"This record already has a store id in this store for that kind of record and language. Change the store id it already has instead of adding a second one."
			),
			frappe.ValidationError,
		)
	remote = frappe.db.get_value(
		"PIM External Entity Mapping",
		{"remote_mapping_key": doc.remote_mapping_key},
		"name",
	)
	if remote and remote != doc.name:
		frappe.throw(
			_("External ID {0} is already mapped on that instance.").format(doc.external_id),
			frappe.ValidationError,
		)
