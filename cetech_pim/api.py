# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""What other apps may use of the PIM (ADR-0005, CETECH-ERPNext docs/adr).

Everything another app (today: cetech_commerce_bridge) takes from the PIM comes from this module
and nowhere else; the Bridge has a test that fails on any other `cetech_pim` import in its code.
A name here is a promise: it keeps its meaning, and a change to it gets a changelog line and,
if it breaks callers, the procedure in ARCHITECTURE.md section 9. Anything not listed here may
change without notice.

Test helpers for other apps stay in `cetech_pim.tests` (`base`, `factories`).
"""

from cetech_pim.install import _index_exists as index_exists
from cetech_pim.install import _table_exists as table_exists
from cetech_pim.publication import CONTRACT_VERSION, sync_log
from cetech_pim.publication.access import snapshot_metadata_readable, snapshot_permission_row
from cetech_pim.publication.canonical import canonical_json, payload_hash
from cetech_pim.publication.contract import FORBIDDEN_SECRET_KEYS, assert_no_secrets
from cetech_pim.publication.identity import record_external_identity
from cetech_pim.publication.snapshots import latest_snapshot, snapshot_is_current
from cetech_pim.publication.sync_log import append_sync_log, safe_error_message
from cetech_pim.services import imported
from cetech_pim.services.ai.written import written_with_ai
from cetech_pim.services.attributes import specification_groups
from cetech_pim.services.company_skus import company_sku_owner, company_skus
from cetech_pim.services.content import normalize_slug, plain_text
from cetech_pim.services.examples import REMOVAL_FLAG
from cetech_pim.services.goes_with import goes_with
from cetech_pim.services.google_categories import broad_google_categories
from cetech_pim.services.imported import (
	IMPORTED,
	ItemNotTakenIn,
	add_store_text_as_evidence,
	is_not_yet_refined,
	mark_imported,
	take_in_item,
)
from cetech_pim.services.items import create_sku_with_item, remove_item_made_by_pim
from cetech_pim.services.items import settings as item_settings
from cetech_pim.services.lasting_ids import lasting_ids
from cetech_pim.services.local_text import approved_local_texts
from cetech_pim.services.locales import primary_locale
from cetech_pim.services.logistics import handling_answers, sent_abroad
from cetech_pim.services.media import (
	OTHER_PICTURE_ROLE,
	PRIMARY_IMAGE_ROLE,
	add_product_picture,
	has_main_picture,
	picture_descriptions,
)
from cetech_pim.services.refined_pictures import pictures_made_with_ai
from cetech_pim.services.review import evaluate_publication_eligibility
from cetech_pim.services.shop_media import media_for_shop
from cetech_pim.services.unit_pictures import selling_unit_pictures
from cetech_pim.services.variants import family_variant_dimensions
from cetech_pim.services.version_pictures import first_version_pictures
from cetech_pim.services.where_sold import item_owner, may_be_sold_on, sale_bar

__all__ = [
	"CONTRACT_VERSION",
	"FORBIDDEN_SECRET_KEYS",
	"IMPORTED",
	"OTHER_PICTURE_ROLE",
	"PRIMARY_IMAGE_ROLE",
	"REMOVAL_FLAG",
	"ItemNotTakenIn",
	"add_product_picture",
	"add_store_text_as_evidence",
	"append_sync_log",
	"approved_local_texts",
	"assert_no_secrets",
	"broad_google_categories",
	"canonical_json",
	"company_sku_owner",
	"company_skus",
	"create_sku_with_item",
	"evaluate_publication_eligibility",
	"family_variant_dimensions",
	"first_version_pictures",
	"goes_with",
	"handling_answers",
	"has_main_picture",
	"imported",
	"index_exists",
	"is_not_yet_refined",
	"item_owner",
	"item_settings",
	"lasting_ids",
	"latest_snapshot",
	"mark_imported",
	"may_be_sold_on",
	"media_for_shop",
	"normalize_slug",
	"payload_hash",
	"picture_descriptions",
	"pictures_made_with_ai",
	"plain_text",
	"primary_locale",
	"record_external_identity",
	"remove_item_made_by_pim",
	"safe_error_message",
	"sale_bar",
	"selling_unit_pictures",
	"sent_abroad",
	"snapshot_is_current",
	"snapshot_metadata_readable",
	"snapshot_permission_row",
	"specification_groups",
	"sync_log",
	"table_exists",
	"take_in_item",
	"written_with_ai",
]
