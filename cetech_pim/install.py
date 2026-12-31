# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Install-time roles, read access, and catalogue indexes.

PIM roles do not receive stock, accounting, or payroll permissions.
Read access on Brand and UOM lets catalogue users link those ERPNext masters.
Item is pick-only: a catalogue user can choose an Item in a link box and
cannot open the Item or read its cost and price fields. Item Group is pick-only
too, for the family's ERPNext Item Group box, and Cost Center for the Shop or
Business Cost Centre of a product or family.
"""

import frappe

PIM_ROLES = ("PIM Viewer", "PIM Editor", "PIM Reviewer", "PIM Manager")

# Read-only so a PIM user can select and open a Brand, UOM, Language, or File. Write stays off.
READ_ONLY_ERP_DOCTYPES = ("Brand", "UOM", "Language", "File")

# Pick-only. Frappe's `select` permission lets a link box search and name the record and
# exposes only the name, title, and search fields. The Item form, list, and reports stay
# closed, so `valuation_rate`, `standard_rate`, and every other Item field are not readable.
#
# Item Group is picked on a family (ERPNext Item Group) and in PIM Settings. ERPNext gives every
# desk user `select` on it, but only in its standard rules, and Frappe stops reading those as soon
# as a site has any Custom DocPerm row for the record type. Production has two (for its own buying
# and till roles), so a PIM Manager got "Insufficient Permission for Item Group" in the family's
# box (checker, 4 Dec 2026). The PIM roles get their own `select` row, as on Item; nothing more is
# needed, since the box searches and validates with `select` and the PIM reads the group itself
# (`services/items.py`) without a person's permission.
#
# Cost Center is picked on a product and a family (Shop or Business Cost Centre, D35), so that the
# PIM can give it to an Item it makes. Only its name is seen; accounts stay closed.
PICK_ONLY_ERP_DOCTYPES = ("Item", "Item Group", "Cost Center")

ERP_GRANTS = {
	"read": ("select", "read", "report", "print"),
	"pick": ("select",),
}
ERP_PERMISSION_TYPES = (
	"select",
	"read",
	"report",
	"print",
	"write",
	"create",
	"delete",
	"submit",
	"cancel",
	"amend",
	"export",
	"import",
	"share",
	"email",
)

# Composite indexes for catalogue filters. Frappe field `search_index` is
# single-column, so these are created explicitly. See README for the rationale.
CATALOGUE_INDEXES = (
	("PIM Product Attribute Value", ("parent", "attribute"), "pim_pav_parent_attribute"),
	("PIM Product Attribute Value", ("attribute", "value_option"), "pim_pav_attribute_option"),
	("PIM Product Attribute Value", ("attribute", "value_integer"), "pim_pav_attribute_integer"),
	("PIM Product Attribute Value", ("attribute", "value_decimal"), "pim_pav_attribute_decimal"),
	("PIM Product Attribute Value", ("attribute", "value_boolean"), "pim_pav_attribute_boolean"),
	("PIM Product Attribute Value", ("attribute", "measurement_value"), "pim_pav_attribute_measurement"),
	("PIM SKU", ("erp_item", "enabled"), "pim_sku_item_enabled"),
	("PIM SKU", ("product_model", "enabled"), "pim_sku_model_enabled"),
	# One company SKU for an item and a company (D73).
	("PIM Company SKU", ("sku", "company"), "pim_company_sku_pair", True),
	("PIM Company Pack SKU", ("sellable_offer", "company"), "pim_company_pack_sku_pair", True),
	("PIM Attribute Option", ("attribute", "option_code"), "pim_option_attr_code"),
	# Quality list and idempotent finding identity. See README.
	("PIM Quality Rule", ("scope", "enabled"), "pim_qr_scope_enabled"),
	("PIM Quality Issue", ("entity_doctype", "entity_name", "status"), "pim_qi_entity_status"),
	("PIM Quality Issue", ("quality_rule", "status"), "pim_qi_rule_status"),
	("PIM Quality Issue", ("status", "blocks_readiness"), "pim_qi_status_blocking"),
	("PIM Quality Issue", ("severity", "status"), "pim_qi_severity_status"),
	(
		"PIM Quality Issue",
		("entity_doctype", "entity_name", "quality_rule", "finding_key"),
		"pim_qi_identity",
		True,
	),
	# Offers for one SKU, and one active operational UOM mapping per SKU.
	("PIM Sellable Offer", ("sku", "enabled"), "pim_offer_sku_enabled"),
	("PIM Sellable Offer", ("sku", "erp_uom", "enabled"), "pim_offer_sku_uom_enabled"),
	# One content row per product and locale. Slug lookup is separate because blank slugs repeat.
	(
		"PIM Localized Content",
		("product_model", "locale"),
		"pim_content_model_locale",
		True,
	),
	("PIM Localized Content", ("locale", "slug"), "pim_content_locale_slug"),
	# One additional category, and one application, per product.
	("PIM Product Category", ("parent", "category"), "pim_product_category_parent", True),
	("PIM Product Application", ("parent", "application"), "pim_product_application_parent", True),
	# Placements for one product, one role, and one exact asset/role pair.
	("PIM Product Media", ("product_model", "enabled"), "pim_media_model_enabled"),
	("PIM Product Media", ("product_model", "media_role", "enabled"), "pim_media_model_role_enabled"),
	(
		"PIM Product Media",
		("product_model", "media_asset", "media_role"),
		"pim_media_placement",
		True,
	),
	("PIM Family Media Requirement", ("parent", "media_role"), "pim_family_media_role", True),
	("PIM Required Media Role", ("parent", "media_role"), "pim_settings_media_role", True),
	# External configuration and listing identity.
	("PIM External Instance", ("external_system", "enabled"), "pim_instance_system_enabled"),
	("PIM External Instance", ("environment", "enabled"), "pim_instance_environment_enabled"),
	("PIM Sales Surface", ("external_instance", "enabled"), "pim_surface_instance_enabled"),
	(
		"PIM Listing",
		("sellable_offer", "sales_surface", "locale"),
		"pim_listing_identity",
		True,
	),
	("PIM Listing", ("sales_surface", "enabled"), "pim_listing_surface_enabled"),
	("PIM Listing", ("product_model", "enabled"), "pim_listing_model_enabled"),
	(
		"PIM External Entity Mapping",
		("external_instance", "internal_doctype", "internal_name"),
		"pim_map_instance_internal",
	),
	(
		"PIM External Entity Mapping",
		("external_instance", "external_entity_type", "external_id"),
		"pim_map_instance_remote",
	),
	("PIM Surface Audience", ("parent", "audience"), "pim_surface_audience", True),
	("PIM Listing Audience", ("parent", "audience"), "pim_listing_audience", True),
	# Review queues filter editorial state and whether that approval is current.
	("PIM Product Model", ("editorial_state", "approval_current"), "pim_product_editorial"),
	("PIM Listing", ("editorial_state", "approval_current"), "pim_listing_editorial"),
	("PIM Publication Snapshot", ("listing", "generated_on"), "pim_snapshot_listing_generated"),
	("PIM Publication Snapshot", ("external_instance", "generated_on"), "pim_snapshot_instance_generated"),
	("PIM Publication Snapshot", ("payload_hash",), "pim_snapshot_payload_hash"),
	("PIM Sync Log", ("listing", "event_type", "status"), "pim_sync_listing_event"),
	("PIM Sync Log", ("external_instance", "event_type"), "pim_sync_instance_event"),
	("PIM Sync Log", ("correlation_id",), "pim_sync_correlation"),
)


def after_install():
	ensure_pim_setup()


def after_migrate():
	"""Install roles, permissions, indexes, and built-in rules.

	This does not recalculate product health. A semantic change requests a
	rebuild from its own patch via enqueue_catalogue_health_refresh.
	"""
	ensure_pim_setup()


def ensure_pim_setup():
	ensure_roles()
	ensure_catalogue_read_permissions()
	ensure_indexes()
	from cetech_pim.services.sku_codes import ensure_code_counter

	ensure_code_counter()
	from cetech_pim.services.google_categories import ensure_google_categories

	# Google's product categories, loaded once from the copy in the app; nothing when already there.
	ensure_google_categories()
	# Seeding a rule must not enqueue a catalogue rebuild. A release that
	# changes health semantics adds a patch which calls
	# enqueue_catalogue_health_refresh. Ordinary migrate does not.
	frappe.flags.pim_skip_health_schedule = True
	try:
		from cetech_pim.services.external import ensure_audiences
		from cetech_pim.services.locales import ensure_pim_settings
		from cetech_pim.services.media import ensure_media_roles, ensure_primary_image_requirement

		ensure_media_roles()
		ensure_pim_settings()
		from cetech_pim.services.locales import ensure_french_language, ensure_locale_defaults

		ensure_locale_defaults()
		# French beside Ghana English: offered, never required.
		ensure_french_language()
		from cetech_pim.services.places import ensure_starting_places

		ensure_starting_places()
		from cetech_pim.services.review import ensure_review_settings

		ensure_review_settings()
		from cetech_pim.services.items import ensure_item_settings

		ensure_item_settings()
		ensure_primary_image_requirement()
		ensure_audiences()
		ensure_default_quality_rules()
		from cetech_pim.services.workflows import ensure_review_workflows

		ensure_review_workflows()
		from cetech_pim.services.ai.settings import ensure_ai_settings

		ensure_ai_settings()
		from cetech_pim.services.ai.library import ensure_starter_prompts

		# The prompt library's first prompts, once (D72); nothing a person wrote is changed.
		ensure_starter_prompts()
	finally:
		frappe.flags.pim_skip_health_schedule = False
	from cetech_pim.services.site_settings import switch_mcp_off_once

	switch_mcp_off_once()


def ensure_roles():
	role_meta = frappe.get_meta("Role")
	for role_name in PIM_ROLES:
		if frappe.db.exists("Role", role_name):
			continue
		role = frappe.new_doc("Role")
		role.role_name = role_name
		if role_meta.has_field("desk_access"):
			role.desk_access = 1
		role.insert(ignore_permissions=True)


def ensure_catalogue_read_permissions():
	"""Give PIM roles their access to the ERPNext masters the catalogue links to.

	Frappe switches a DocType to custom permissions as soon as any Custom DocPerm
	exists, so this uses ``add_permission``. That copies the standard ERPNext
	rules first and then adds the PIM rule. Every run sets each permission type
	to its intended value, so a site that granted Item read in an earlier
	version loses it on the next migrate. It does not grant stock, pricing, or
	accounting permissions.
	"""
	from frappe.core.doctype.doctype.doctype import validate_permissions_for_doctype
	from frappe.permissions import add_permission, update_permission_property

	perm_meta = frappe.get_meta("Custom DocPerm")
	plan = [(doctype, "read") for doctype in READ_ONLY_ERP_DOCTYPES]
	plan += [(doctype, "pick") for doctype in PICK_ONLY_ERP_DOCTYPES]

	for doctype, level in plan:
		if not frappe.db.exists("DocType", doctype):
			continue
		granted = ERP_GRANTS[level]
		first = "select" if perm_meta.has_field("select") else "read"
		for role in PIM_ROLES:
			exists = frappe.db.get_value(
				"Custom DocPerm",
				{"parent": doctype, "role": role, "permlevel": 0, "if_owner": 0},
				"name",
			)
			if not exists:
				add_permission(doctype, role, 0, first)
			for ptype in ERP_PERMISSION_TYPES:
				if not perm_meta.has_field(ptype):
					continue
				value = 1 if ptype in granted else 0
				update_permission_property(doctype, role, 0, ptype, value, validate=False)
		validate_permissions_for_doctype(doctype)
	frappe.clear_cache()


def ensure_default_quality_rules():
	if not frappe.db.exists("DocType", "PIM Quality Rule"):
		return
	from cetech_pim.services.quality import default_quality_rules

	for spec in default_quality_rules():
		if frappe.db.exists("PIM Quality Rule", spec["rule_code"]):
			continue
		rule = frappe.get_doc({"doctype": "PIM Quality Rule", "enabled": 1, **spec})
		rule.insert(ignore_permissions=True)


def ensure_indexes():
	for spec in CATALOGUE_INDEXES:
		doctype, columns, index_name = spec[0], spec[1], spec[2]
		unique = bool(spec[3]) if len(spec) > 3 else False
		table = f"tab{doctype}"
		if not _table_exists(table):
			continue
		if _index_exists(table, index_name):
			continue
		column_sql = ", ".join(f"`{column}`" for column in columns)
		uniqueness = "UNIQUE " if unique else ""
		# DDL implicitly commits. This runs from install/migrate, not from document saves.
		frappe.db.commit()
		frappe.db.sql(f"ALTER TABLE `{table}` ADD {uniqueness}INDEX `{index_name}` ({column_sql})")


def _table_exists(table):
	return bool(
		frappe.db.sql(
			"""
			SELECT 1
			FROM information_schema.tables
			WHERE table_schema = DATABASE() AND table_name = %s
			LIMIT 1
			""",
			(table,),
		)
	)


def _index_exists(table, index_name):
	return bool(
		frappe.db.sql(
			"""
			SELECT 1
			FROM information_schema.statistics
			WHERE table_schema = DATABASE()
				AND table_name = %s
				AND index_name = %s
			LIMIT 1
			""",
			(table, index_name),
		)
	)
