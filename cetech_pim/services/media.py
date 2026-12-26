# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Product media placements.

A PIM Media Asset points at one Frappe File or one external URL. A PIM
Product Media row places that asset on one product in one media role.
Frappe File stays the binary store. This module reads File metadata and
does not save the File.
"""

import re
from urllib.parse import urlparse

import frappe
from frappe import _
from frappe.utils import cstr, strip_html, validate_url

from cetech_pim.services.attributes import CODE_PATTERN
from cetech_pim.services.private_papers import refuse_private_paper
from cetech_pim.services.read_once import once
from cetech_pim.services.review import EDITABLE_STATES, may_send_back, who_sends_back

ASSET_KINDS = ("Image", "Document", "Video")
SOURCE_FRAPPE_FILE = "Frappe File"
SOURCE_EXTERNAL_URL = "External URL"
SOURCE_TYPES = (SOURCE_FRAPPE_FILE, SOURCE_EXTERNAL_URL)
PRIMARY_IMAGE_ROLE = "primary_image"
PRODUCT = "PIM Product Model"
# Set while the PIM itself ticks Made with AI on a picture its AI refined (D78,
# `refined_pictures.py`). Nobody else ticks or unticks it.
MADE_WITH_AI_FLAG = "pim_made_with_ai"

BUILTIN_MEDIA_ROLES = (
	{
		"role_code": "primary_image",
		"role_name": "Primary Image",
		"allows_image": 1,
		"allows_document": 0,
		"allows_video": 0,
		"maximum_per_product": 1,
		"sort_order": 10,
		"description": "The single enabled customer-facing image for a product.",
	},
	{
		"role_code": "alternate_image",
		"role_name": "Alternate Image",
		"allows_image": 1,
		"allows_document": 0,
		"allows_video": 0,
		"maximum_per_product": 0,
		"sort_order": 20,
		"description": "Another product photograph. Zero means no maximum.",
	},
	{
		"role_code": "packaging_image",
		"role_name": "Packaging Image",
		"allows_image": 1,
		"allows_document": 0,
		"allows_video": 0,
		"maximum_per_product": 0,
		"sort_order": 30,
		"description": "Photograph of the package.",
	},
	{
		"role_code": "in_use_image",
		"role_name": "In-Use Image",
		"allows_image": 1,
		"allows_document": 0,
		"allows_video": 0,
		"maximum_per_product": 0,
		"sort_order": 40,
		"description": "Photograph of the product in use.",
	},
	{
		"role_code": "dimension_diagram",
		"role_name": "Dimension Diagram",
		"allows_image": 1,
		"allows_document": 0,
		"allows_video": 0,
		"maximum_per_product": 0,
		"sort_order": 50,
		"description": "Drawing that shows measurements.",
	},
	{
		"role_code": "size_guide",
		"role_name": "Size Guide",
		"allows_image": 1,
		"allows_document": 0,
		"allows_video": 0,
		"maximum_per_product": 0,
		"sort_order": 55,
		"description": "Picture that shows where to measure or which size to order. The numbers go in the detail Size chart.",
	},
	{
		"role_code": "technical_image",
		"role_name": "Technical Image",
		"allows_image": 1,
		"allows_document": 0,
		"allows_video": 0,
		"maximum_per_product": 0,
		"sort_order": 60,
		"description": "Technical photograph or illustration.",
	},
	{
		"role_code": "swatch",
		"role_name": "Swatch",
		"allows_image": 1,
		"allows_document": 0,
		"allows_video": 0,
		"maximum_per_product": 0,
		"sort_order": 70,
		"description": "Colour or finish swatch.",
	},
	{
		"role_code": "flyer",
		"role_name": "Flyer",
		"allows_image": 1,
		"allows_document": 1,
		"allows_video": 0,
		"maximum_per_product": 0,
		"sort_order": 80,
		"description": "Promotional flyer, as an image or a document.",
	},
	{
		"role_code": "datasheet",
		"role_name": "Datasheet",
		"allows_image": 0,
		"allows_document": 1,
		"allows_video": 0,
		"maximum_per_product": 0,
		"sort_order": 90,
		"description": "Technical datasheet.",
	},
	{
		"role_code": "manual",
		"role_name": "Manual",
		"allows_image": 0,
		"allows_document": 1,
		"allows_video": 0,
		"maximum_per_product": 0,
		"sort_order": 100,
		"description": "User or service manual.",
	},
	{
		"role_code": "sds",
		"role_name": "Safety Data Sheet",
		"allows_image": 0,
		"allows_document": 1,
		"allows_video": 0,
		"maximum_per_product": 0,
		"sort_order": 110,
		"description": "Safety data sheet.",
	},
	{
		"role_code": "certificate",
		"role_name": "Certificate",
		"allows_image": 0,
		"allows_document": 1,
		"allows_video": 0,
		"maximum_per_product": 0,
		"sort_order": 120,
		"description": "Certificate. One asset may be placed on several products.",
	},
	{
		"role_code": "installation_guide",
		"role_name": "Installation Guide",
		"allows_image": 0,
		"allows_document": 1,
		"allows_video": 0,
		"maximum_per_product": 0,
		"sort_order": 130,
		"description": "Installation guide.",
	},
	{
		"role_code": "video",
		"role_name": "Video",
		"allows_image": 0,
		"allows_document": 0,
		"allows_video": 1,
		"maximum_per_product": 0,
		"sort_order": 140,
		"description": "Product video. An external URL is not fetched during save.",
	},
)

_BUILTIN_BY_CODE = {row["role_code"]: row for row in BUILTIN_MEDIA_ROLES}
_KIND_FLAGS = {"Image": "allows_image", "Document": "allows_document", "Video": "allows_video"}


def ensure_media_roles():
	if not frappe.db.exists("DocType", "PIM Media Role"):
		return
	for spec in BUILTIN_MEDIA_ROLES:
		if frappe.db.exists("PIM Media Role", spec["role_code"]):
			continue
		frappe.get_doc({"doctype": "PIM Media Role", "enabled": 1, **spec}).insert(ignore_permissions=True)


def ensure_primary_image_requirement():
	"""Offer the V1 primary-image requirement once.

	``bench install-app`` marks patches complete without running them, so this
	also runs from setup. ``media_requirements_seeded`` stops a later migrate
	from putting the row back after a manager removes it.
	"""
	if not frappe.db.exists("DocType", "PIM Settings"):
		return
	if not frappe.db.exists("PIM Media Role", PRIMARY_IMAGE_ROLE):
		return
	if int(frappe.db.get_single_value("PIM Settings", "media_requirements_seeded") or 0):
		return
	if not frappe.db.exists(
		"PIM Required Media Role",
		{"parent": "PIM Settings", "media_role": PRIMARY_IMAGE_ROLE},
	):
		frappe.clear_cache(doctype="PIM Settings")
		settings = frappe.get_doc("PIM Settings")
		settings.append("required_media_roles", {"media_role": PRIMARY_IMAGE_ROLE, "minimum_count": 1})
		settings.flags.ignore_permissions = True
		settings.save()
		if not frappe.db.exists(
			"PIM Required Media Role",
			{"parent": "PIM Settings", "media_role": PRIMARY_IMAGE_ROLE},
		):
			frappe.get_doc(
				{
					"doctype": "PIM Required Media Role",
					"parent": "PIM Settings",
					"parenttype": "PIM Settings",
					"parentfield": "required_media_roles",
					"media_role": PRIMARY_IMAGE_ROLE,
					"minimum_count": 1,
					"idx": 1,
				}
			).db_insert()
	frappe.db.set_single_value("PIM Settings", "media_requirements_seeded", 1)


def validate_media_role(doc):
	if not doc.role_code or not CODE_PATTERN.match(doc.role_code):
		frappe.throw(
			_(
				"Role Code must be small letters, digits and underscores, starting with a letter, such as primary_image."
			),
			frappe.ValidationError,
		)
	if not (doc.role_name or "").strip():
		frappe.throw(_("Role Name is required."), frappe.ValidationError)
	spec = _BUILTIN_BY_CODE.get(doc.role_code)
	if spec:
		for flag in _KIND_FLAGS.values():
			doc.set(flag, spec[flag])
		if doc.role_code == PRIMARY_IMAGE_ROLE:
			doc.maximum_per_product = 1
	if not any(int(doc.get(flag) or 0) for flag in _KIND_FLAGS.values()):
		frappe.throw(_("A media role must allow at least one asset kind."), frappe.ValidationError)
	maximum = int(doc.maximum_per_product or 0)
	if maximum < 0:
		frappe.throw(_("Maximum Per Product cannot be negative."), frappe.ValidationError)
	doc.maximum_per_product = maximum
	sort_order = int(doc.sort_order or 0)
	if sort_order < 0:
		frappe.throw(_("Sort Order cannot be negative."), frappe.ValidationError)
	doc.sort_order = sort_order
	_reject_single_slot_collapse(doc)


def single_slot_key_for(product_model, media_role, enabled, maximum):
	"""Identity for one enabled placement when the role allows only one.

	Blank means SQL NULL, so roles with a higher or unlimited maximum can
	repeat. Only maximum 1 has this database constraint.
	"""
	if int(enabled or 0) and int(maximum or 0) == 1 and product_model and media_role:
		return f"{product_model}|{media_role}"
	return None


def sync_single_slot_keys(role_name):
	if not role_name or not frappe.db.exists("DocType", "PIM Product Media"):
		return
	maximum = frappe.db.get_value("PIM Media Role", role_name, "maximum_per_product")
	rows = frappe.get_all(
		"PIM Product Media",
		filters={"media_role": role_name},
		fields=["name", "product_model", "enabled"],
	)
	for row in rows:
		frappe.db.set_value(
			"PIM Product Media",
			row.name,
			"single_slot_key",
			single_slot_key_for(row.product_model, role_name, row.enabled, maximum),
			update_modified=False,
		)


def _reject_single_slot_collapse(doc):
	previous = doc.get_doc_before_save()
	if not previous or int(doc.maximum_per_product or 0) != 1:
		return
	if int(previous.maximum_per_product or 0) == 1:
		return
	duplicates = frappe.db.sql(
		"""
		select product_model, count(*) as placement_count
		from `tabPIM Product Media`
		where media_role = %s and enabled = 1
		group by product_model
		having placement_count > 1
		""",
		doc.name,
		as_dict=True,
	)
	if not duplicates:
		return
	sample = duplicates[0]
	frappe.throw(
		_(
			"Cannot set {0} to one enabled placement. Product {1} already has {2}. "
			"Disable or remove the extra placements first."
		).format(doc.role_code or doc.name, sample.product_model, sample.placement_count),
		frappe.ValidationError,
	)


def prevent_builtin_role_delete(doc):
	if doc.name in _BUILTIN_BY_CODE or doc.role_code in _BUILTIN_BY_CODE:
		frappe.throw(
			_("Built-in media role {0} is disabled, not deleted.").format(doc.role_code or doc.name),
			frappe.ValidationError,
		)


def validate_media_asset(doc):
	if not doc.asset_code or not CODE_PATTERN.match(doc.asset_code):
		frappe.throw(
			_(
				"Asset Code must be small letters, digits and underscores, starting with a letter, such as hammer_primary."
			),
			frappe.ValidationError,
		)
	if not (doc.asset_name or "").strip():
		frappe.throw(_("Asset Name is required."), frappe.ValidationError)
	if doc.asset_kind not in ASSET_KINDS:
		frappe.throw(_("Asset Kind must be Image, Document, or Video."), frappe.ValidationError)
	if doc.source_type not in SOURCE_TYPES:
		frappe.throw(_("Source Type must be Frappe File or External URL."), frappe.ValidationError)
	if doc.source_type == SOURCE_FRAPPE_FILE:
		doc.external_url = None
		_refresh_file_cache(doc)
	else:
		doc.file = None
		doc.external_url = _clean_external_url(doc.external_url)
		_clear_file_cache(doc)
	_keep_ai_mark(doc)
	_reject_kind_change_breaking_placements(doc)


def _keep_ai_mark(doc):
	"""Made with AI is said of the file the PIM's AI refined, by the PIM alone (D78).

	It stays while the picture keeps that file, and goes when another file is put in its place.
	"""
	if doc.flags.get(MADE_WITH_AI_FLAG):
		return
	before = doc.get_doc_before_save()
	same_file = bool(before and before.source_type == doc.source_type and before.file == doc.file)
	doc.made_with_ai = int(before.get("made_with_ai") or 0) if same_file else 0


def validate_product_media(doc):
	if not doc.product_model or not frappe.db.exists("PIM Product Model", doc.product_model):
		frappe.throw(_("This product does not exist any more. Reload the page."), frappe.ValidationError)
	if not doc.media_asset or not frappe.db.exists("PIM Media Asset", doc.media_asset):
		frappe.throw(_("Media Asset is required."), frappe.ValidationError)
	if not doc.media_role or not frappe.db.exists("PIM Media Role", doc.media_role):
		frappe.throw(_("Media Role is required."), frappe.ValidationError)
	sort_order = int(doc.sort_order or 0)
	if sort_order < 0:
		frappe.throw(_("Sort Order cannot be negative."), frappe.ValidationError)
	doc.sort_order = sort_order
	if doc.media_role == PRIMARY_IMAGE_ROLE:
		# Every shop that shows the shared set needs its main picture.
		doc.only_where_chosen = 0
	doc.alt_text = " ".join(strip_html(cstr(doc.get("alt_text"))).split()) or None
	_reject_duplicate_placement(doc)
	from cetech_pim.services.unit_pictures import validate_units
	from cetech_pim.services.version_pictures import validate_marks

	validate_marks(doc)
	validate_units(doc)
	asset = frappe.get_doc("PIM Media Asset", doc.media_asset)
	if int(doc.enabled or 0):
		refuse_private_paper(asset.content_hash)
	role = frappe.get_doc("PIM Media Role", doc.media_role)
	if not kind_allowed(role, asset.asset_kind):
		frappe.throw(
			_("{0} cannot be placed in role {1}.").format(asset.asset_kind, role.role_name),
			frappe.ValidationError,
		)
	if not source_is_usable(asset):
		frappe.throw(
			_("Media Asset {0} has no usable source.").format(asset.name),
			frappe.ValidationError,
		)
	previous = doc.get_doc_before_save()
	asset_is_new = doc.is_new() or not previous or previous.media_asset != doc.media_asset
	role_is_new = doc.is_new() or not previous or previous.media_role != doc.media_role
	if asset_is_new and not int(asset.enabled or 0):
		frappe.throw(
			_("Media Asset {0} is disabled and cannot be newly assigned.").format(asset.name),
			frappe.ValidationError,
		)
	if role_is_new and not int(role.enabled or 0):
		frappe.throw(
			_("Media Role {0} is disabled and cannot be newly assigned.").format(role.name),
			frappe.ValidationError,
		)
	_reject_over_cap(doc, role)
	maximum = 1 if role.name == PRIMARY_IMAGE_ROLE else int(role.maximum_per_product or 0)
	doc.single_slot_key = single_slot_key_for(doc.product_model, role.name, doc.enabled, maximum)


def validate_family_media_requirements(doc):
	_validate_requirement_rows(doc, "media_requirements", "Family")


def validate_required_media_roles(doc):
	_validate_requirement_rows(doc, "required_media_roles", "Global")


def media_requirements_changed(previous, doc):
	return _requirement_signature(previous, "required_media_roles") != _requirement_signature(
		doc, "required_media_roles"
	)


def family_media_signature(doc):
	return _requirement_signature(doc, "media_requirements")


def merged_media_requirements(family):
	"""Union of global and family roles. The same role uses the higher minimum."""
	if not frappe.db.exists("DocType", "PIM Media Role"):
		return []
	minimums = {}
	for role_name, minimum in _settings_requirement_rows() + _family_requirement_rows(family):
		current = minimums.get(role_name, 0)
		if minimum > current:
			minimums[role_name] = minimum
	if not minimums:
		return []
	roles = {
		row.name: row
		for row in frappe.get_all(
			"PIM Media Role",
			filters={"name": ["in", list(minimums)]},
			fields=["name", "role_name", "enabled"],
		)
	}
	requirements = []
	for role_name, minimum in minimums.items():
		role = roles.get(role_name)
		if not role or not int(role.enabled or 0):
			continue
		requirements.append(
			{
				"role": role.name,
				"label": role.role_name,
				"minimum_count": minimum,
			}
		)
	return requirements


def load_media_state(product_name):
	if not product_name or not frappe.db.exists("DocType", "PIM Product Media"):
		return [], {}, {}
	placements = frappe.get_all(
		"PIM Product Media",
		filters={"product_model": product_name},
		fields=["name", "media_asset", "media_role", "enabled", "sort_order"],
	)
	asset_names = {row.media_asset for row in placements if row.media_asset}
	role_names = {row.media_role for row in placements if row.media_role}
	assets = _asset_rows(asset_names)
	roles = _role_rows(role_names)
	return placements, assets, roles


def satisfying_count(role_name, placements, assets, roles):
	count = 0
	for placement in placements:
		if placement.media_role != role_name or not int(placement.enabled or 0):
			continue
		asset = assets.get(placement.media_asset)
		role = roles.get(placement.media_role)
		if asset and role and placement_counts(asset, role):
			count += 1
	return count


def placement_counts(asset, role):
	if not int(asset.enabled or 0) or not int(role.enabled or 0):
		return False
	if not kind_allowed(role, asset.asset_kind):
		return False
	return source_is_usable(asset)


def kind_allowed(role, asset_kind):
	flag = _KIND_FLAGS.get(asset_kind)
	return bool(flag and int(role.get(flag) or 0))


def source_is_usable(asset):
	source_type = asset.get("source_type")
	if source_type == SOURCE_FRAPPE_FILE:
		return _file_is_usable(asset.get("file"))
	if source_type == SOURCE_EXTERNAL_URL:
		return _http_url(asset.get("external_url"))
	return False


def refresh_products_using_asset(asset_name):
	if not asset_name or not frappe.db.exists("DocType", "PIM Product Media"):
		return
	names = frappe.get_all(
		"PIM Product Media",
		filters={"media_asset": asset_name},
		pluck="product_model",
	)
	_refresh_named(names)


def refresh_products_using_role(role_name):
	if not role_name or not frappe.db.exists("DocType", "PIM Product Media"):
		return
	names = frappe.get_all(
		"PIM Product Media",
		filters={"media_role": role_name},
		pluck="product_model",
	)
	_refresh_named(names)


def _validate_requirement_rows(doc, fieldname, label):
	previous = doc.get_doc_before_save()
	previous_roles = set()
	if previous:
		previous_roles = {row.media_role for row in (previous.get(fieldname) or []) if row.media_role}
	seen = set()
	for row in doc.get(fieldname) or []:
		if not row.media_role:
			frappe.throw(_("{0} media requirement needs a media role.").format(label), frappe.ValidationError)
		if row.media_role in seen:
			frappe.throw(
				_("Media role {0} is already required.").format(row.media_role),
				frappe.ValidationError,
			)
		seen.add(row.media_role)
		minimum = int(row.minimum_count or 0)
		if minimum < 1:
			frappe.throw(
				_("Minimum count for {0} must be a positive integer.").format(row.media_role),
				frappe.ValidationError,
			)
		row.minimum_count = minimum
		if not frappe.db.exists("PIM Media Role", row.media_role):
			frappe.throw(_("Media Role {0} does not exist.").format(row.media_role), frappe.ValidationError)
		newly = doc.is_new() or row.media_role not in previous_roles
		enabled = frappe.db.get_value("PIM Media Role", row.media_role, "enabled")
		if newly and not int(enabled or 0):
			frappe.throw(
				_("Media Role {0} is disabled and cannot be newly required.").format(row.media_role),
				frappe.ValidationError,
			)


def _requirement_signature(doc, fieldname):
	if not doc:
		return ()
	return tuple(
		sorted(
			(row.media_role, int(row.minimum_count or 0))
			for row in (doc.get(fieldname) or [])
			if row.media_role
		)
	)


def _settings_requirement_rows():
	if not frappe.db.exists("DocType", "PIM Required Media Role"):
		return []
	rows = frappe.get_all(
		"PIM Required Media Role",
		filters={"parent": "PIM Settings", "parenttype": "PIM Settings"},
		fields=["media_role", "minimum_count"],
	)
	return [(row.media_role, int(row.minimum_count or 0)) for row in rows if row.media_role]


def _family_requirement_rows(family):
	if not family:
		return []
	return [
		(row.media_role, int(row.minimum_count or 0))
		for row in (family.get("media_requirements") or [])
		if row.media_role
	]


def _asset_rows(names):
	if not names:
		return {}
	rows = frappe.get_all(
		"PIM Media Asset",
		filters={"name": ["in", list(names)]},
		fields=["name", "asset_kind", "source_type", "file", "external_url", "enabled"],
	)
	return {row.name: row for row in rows}


def _role_rows(names):
	if not names:
		return {}
	rows = frappe.get_all(
		"PIM Media Role",
		filters={"name": ["in", list(names)]},
		fields=["name", "role_name", "enabled", "allows_image", "allows_document", "allows_video"],
	)
	return {row.name: row for row in rows}


def _refresh_file_cache(doc):
	if not doc.file or not frappe.db.exists("File", doc.file):
		frappe.throw(_("Frappe File is required for this asset."), frappe.ValidationError)
	file_row = frappe.db.get_value(
		"File",
		doc.file,
		["file_name", "file_url", "is_private", "file_size", "content_hash", "file_type", "is_folder"],
		as_dict=True,
	)
	if not file_row or int(file_row.is_folder or 0) or not file_row.file_url:
		frappe.throw(_("Frappe File {0} has no file to reference.").format(doc.file), frappe.ValidationError)
	refuse_private_paper(file_row.content_hash)
	doc.file_name = file_row.file_name
	doc.file_url = file_row.file_url
	doc.is_private = int(file_row.is_private or 0)
	doc.file_size = int(file_row.file_size or 0)
	doc.content_hash = file_row.content_hash
	doc.file_type = file_row.file_type


def _clear_file_cache(doc):
	doc.file_name = None
	doc.file_url = None
	doc.is_private = 0
	doc.file_size = 0
	doc.content_hash = None
	doc.file_type = None


def _clean_external_url(value):
	if not _http_url(value):
		frappe.throw(
			_("External URL must be an http or https address."),
			frappe.ValidationError,
		)
	return str(value).strip()


def _http_url(value):
	if not value or not str(value).strip():
		return False
	text = str(value).strip()
	parsed = urlparse(text)
	if parsed.scheme not in {"http", "https"} or not parsed.netloc:
		return False
	try:
		validate_url(text, throw=True)
	except frappe.ValidationError:
		return False
	return True


def _file_is_usable(file_name):
	if not file_name:
		return False
	row = once(
		("file", file_name),
		lambda: frappe.db.get_value("File", file_name, ["file_url", "is_folder"], as_dict=True),
	)
	return bool(row and row.file_url) and not int(row.is_folder or 0)


def _reject_kind_change_breaking_placements(doc):
	if doc.is_new() or not frappe.db.exists("DocType", "PIM Product Media"):
		return
	roles = frappe.get_all(
		"PIM Product Media",
		filters={"media_asset": doc.name},
		pluck="media_role",
	)
	for role_name in set(roles):
		role = frappe.db.get_value(
			"PIM Media Role",
			role_name,
			["allows_image", "allows_document", "allows_video"],
			as_dict=True,
		)
		if role and not kind_allowed(role, doc.asset_kind):
			frappe.throw(
				_("Asset Kind {0} does not fit media already placed in role {1}.").format(
					doc.asset_kind, role_name
				),
				frappe.ValidationError,
			)


def _reject_duplicate_placement(doc):
	existing = frappe.db.get_value(
		"PIM Product Media",
		{
			"product_model": doc.product_model,
			"media_asset": doc.media_asset,
			"media_role": doc.media_role,
		},
		"name",
	)
	if existing and existing != doc.name:
		frappe.throw(
			_("This asset is already placed on the product in that role."),
			frappe.ValidationError,
		)


def _reject_over_cap(doc, role):
	if not int(doc.enabled or 0):
		return
	maximum = 1 if role.name == PRIMARY_IMAGE_ROLE else int(role.maximum_per_product or 0)
	if maximum <= 0:
		return
	names = frappe.get_all(
		"PIM Product Media",
		filters={"product_model": doc.product_model, "media_role": role.name, "enabled": 1},
		pluck="name",
	)
	others = [name for name in names if name != doc.name]
	if len(others) >= maximum:
		frappe.throw(
			_(
				"This product already has as many enabled {1} placements as it may have ({0}). Disable one before adding another."
			).format(maximum, role.role_name),
			frappe.ValidationError,
		)


def _refresh_named(names):
	from cetech_pim.services.health import refresh_product

	for name in sorted({name for name in names if name}):
		refresh_product(name, update_modified=False)


OTHER_PICTURE_ROLE = "alternate_image"
PICTURE_ROLES = (PRIMARY_IMAGE_ROLE, OTHER_PICTURE_ROLE)
LONGEST_DESCRIPTION = 250
PICTURE_FILE_TYPES = frozenset({"jpg", "jpeg", "png", "webp", "gif"})
PICTURE_CODE_SUFFIX = {PRIMARY_IMAGE_ROLE: "main", OTHER_PICTURE_ROLE: "picture"}


def picture_kinds():
	"""The media roles a picture can be placed as, in their order.

	They are the roles that take a picture and nothing else: the main picture, another
	picture, the packaging, the product in use, a drawing with measurements, and whatever
	a PIM Manager adds. A flyer is a document.
	"""
	return frappe.get_all(
		"PIM Media Role",
		filters={"allows_image": 1, "allows_document": 0, "allows_video": 0, "enabled": 1},
		fields=["name", "role_name", "maximum_per_product"],
		order_by="sort_order asc, role_name asc",
	)


@frappe.whitelist()
def add_product_picture(product_model, file, media_role=PRIMARY_IMAGE_ROLE):
	"""Place one uploaded picture on a product in a single step.

	The product page uploads the file as an attachment of the product and then
	calls this. It creates the Media Asset and the Product Media placement that
	an editor otherwise makes by hand, under the caller's own permissions, in
	one transaction: if the placement is refused, no asset is left behind. It
	accepts only a file attached to this same product, so it cannot adopt a file
	that belongs to another record or person.
	"""
	kinds = {kind.name: kind.role_name for kind in picture_kinds()}
	if media_role not in kinds:
		frappe.throw(
			_("Choose what kind of picture this is: {0}.").format(", ".join(kinds.values())),
			frappe.ValidationError,
		)
	row = _checked_picture_file(product_model, file)
	if media_role == PRIMARY_IMAGE_ROLE and has_main_picture(product_model):
		frappe.throw(
			_("This product already has a main picture. Use Pictures > Replace main picture."),
			frappe.ValidationError,
		)
	return _place_picture(product_model, row, media_role)


def _checked_picture_file(product_model, file):
	"""The uploaded file's record, after every check that does not depend on the role."""
	return _checked_upload(
		product_model,
		file,
		PICTURE_FILE_TYPES,
		may_not=_("Your login may not add pictures to products. Ask a PIM Manager if it should."),
		not_uploaded=_("The picture was not uploaded. Try again."),
		other_record=_("Add the picture from this product's own page."),
		wrong_type=_("Choose a picture file: JPG, PNG, WebP or GIF."),
	)


def _checked_upload(product_model, file, file_types, may_not, not_uploaded, other_record, wrong_type):
	"""The uploaded file's record, for a picture or a document. The words are the caller's."""
	if not product_model or not frappe.db.exists("PIM Product Model", product_model):
		frappe.throw(_("This product does not exist any more. Reload the page."), frappe.ValidationError)
	if not frappe.has_permission("PIM Product Model", "read", doc=product_model):
		frappe.throw(
			_("Your login may not open this product. Ask a PIM Manager if it should."), frappe.PermissionError
		)
	for doctype in ("PIM Media Asset", "PIM Product Media"):
		if not frappe.has_permission(doctype, "create"):
			frappe.throw(may_not, frappe.PermissionError)
	hold_product(product_model)

	row = frappe.db.get_value(
		"File",
		file,
		[
			"name",
			"file_name",
			"file_type",
			"file_url",
			"is_folder",
			"attached_to_doctype",
			"attached_to_name",
		],
		as_dict=True,
	)
	if not row or int(row.is_folder or 0) or not row.file_url:
		frappe.throw(not_uploaded, frappe.ValidationError)
	if row.attached_to_doctype != "PIM Product Model" or row.attached_to_name != product_model:
		frappe.throw(other_record, frappe.ValidationError)
	file_type = (row.file_type or (row.file_name or "").rpartition(".")[2]).lower()
	if file_type not in file_types:
		frappe.throw(wrong_type, frappe.ValidationError)
	return row


def hold_product(product_model):
	"""Keep the product to this request until it is done.

	Placing a picture or a document writes the placement and then the product. Two such
	requests for one product at the same moment each waited for what the other held, and the
	database stopped one of them ("Deadlock Occurred", seen on 20 Nov 2026 with three pictures
	sent together). Taking the product first makes the second one wait its turn.

	It also refuses a product that is not open for work, as its fields are (0.18.3).
	"""
	state = frappe.db.get_value("PIM Product Model", product_model, "editorial_state", for_update=True)
	_require_open_product(state, product_model)


def product_is_open(product_model):
	"""True while a product's pictures, documents and videos may be changed: in Draft or Enrichment."""
	state = frappe.db.get_value("PIM Product Model", product_model, "editorial_state")
	return (state or "Draft") in EDITABLE_STATES


def _require_open_product(state, product=None):
	"""Refuse a change to a product's pictures, documents or videos outside Draft and Enrichment.

	The product's own fields lock once it is sent for review. Its pictures, documents and videos
	lock with them, so a Reviewer and an approver see what they approve (seen in the pilot on
	24 Nov 2026: the menus were still offered while the product waited for review).
	"""
	state = state or "Draft"
	if state in EDITABLE_STATES:
		return
	frappe.throw(closed_product_message(state, product), frappe.ValidationError)


def closed_product_message(state, product=None):
	"""Why a product's pictures, documents and videos cannot be changed at this stage, and who opens it.

	The person named is the one the workflow gives the step to (`workflows.py`): a PIM Reviewer
	sends the product back while it waits for review, a PIM Manager once it is reviewed, and a
	PIM Manager reopens it once it is approved. A person who may send it back at this stage is
	told to do so (W53, `review.may_send_back`; the product, when given, answers a step's
	condition). The cleaned copies window says the same.
	"""
	if state in ("Ready for Review", "Reviewed") and may_send_back(state, product):
		return _(
			"This product is at the stage {0}, so its pictures, documents and videos cannot be changed now. They can be changed while the product is in Draft or Enrichment. To change them, send it back with Actions > Request Changes."
		).format(_(state))
	if state in ("Ready for Review", "Reviewed"):
		return _(
			"This product is at the stage {0}, so its pictures, documents and videos cannot be changed now. They can be changed while the product is in Draft or Enrichment: ask {1} to send it back with Actions > Request Changes."
		).format(_(state), who_sends_back(state))
	return _(
		"This product is at the stage {0}, so its pictures, documents and videos cannot be changed now. They can be changed while the product is in Draft or Enrichment: a PIM Manager reopens it with Actions > Reopen."
	).format(_(state))


def file_has_permission(doc, ptype=None, user=None, debug=False):
	"""A file is added to or deleted from a product only while the product is open for work.

	Delete (0.20.2): the side panel's list of attachments kept its remove mark on the product's
	picture files after the product was sent for review (checker, 4 Dec 2026), and Frappe lets the
	person who uploaded a file delete it whatever the stage of the record it is on. The lock on
	pictures, documents and videos (0.18.3) did not cover that route.

	Add: the side panel's "+" took a new file on a product waiting for review or approved (found
	after 0.20.2), because Frappe asks only for the right to change the product, and an Editor
	keeps that right at every stage. Every route that makes a File as the person asks this hook
	with `create` before the file is written (`File.insert`, read in Frappe 16.52 and 16.60.2): the
	side panel's upload, a file dropped on the page and the uploader's web address and library
	(`frappe.handler.upload_file`), `frappe.client.attach_file`, `frappe.client.insert` and the
	REST API. A saved File moved onto or off a product, by changing what it is attached to, asks
	it with `write`; any other change to a File (its name, its folder) is not held back. Code that
	makes a File with permission checks off is not asked, so it is not held back either: the store
	app's take-in, a picture pasted into a comment, a cleaned copy (placed only in Draft or
	Enrichment).

	This is a `has_permission` hook, because Frappe asks it before anything is written or deleted.
	A hook on the File's `on_trash` runs after Frappe's own, and in Frappe 16.52 that one has already
	removed the file from the disk by then; a `before_insert` hook runs after Frappe has written the
	file. It only ever refuses. A product being deleted removes its files without asking for
	permission, so it is not held back; nor is Remove example products, a System Manager or the
	Administrator.
	"""
	products = _products_whose_files_change(doc, ptype)
	if not products:
		return True
	user = user or frappe.session.user
	if user == "Administrator" or "System Manager" in frappe.get_roles(user):
		return True
	from cetech_pim.services.examples import REMOVAL_FLAG

	if doc.flags.get(REMOVAL_FLAG):
		return True
	for product in products:
		state = frappe.db.get_value(PRODUCT, product, "editorial_state")
		if (state or "Draft") in EDITABLE_STATES:
			continue
		# The person adding or deleting is told why and what to do, if they may see the product.
		# Someone else, and a question about another login (Frappe's permission inspector), only
		# gets the refusal.
		if user == frappe.session.user and frappe.has_permission(PRODUCT, "read", doc=product, user=user):
			_require_open_product(state, product)
		return False
	return True


def _products_whose_files_change(doc, ptype):
	"""The products that would gain or lose this file, for the permission Frappe asks about."""
	attached = cstr(doc.get("attached_to_name")) if doc.get("attached_to_doctype") == PRODUCT else ""
	if ptype in ("create", "delete"):
		return [attached] if attached else []
	if ptype != "write" or not doc.get("name"):
		return []
	saved = frappe.db.get_value("File", doc.name, ["attached_to_doctype", "attached_to_name"], as_dict=True)
	if not saved:
		return []
	before = cstr(saved.attached_to_name) if saved.attached_to_doctype == PRODUCT else ""
	if before == attached:
		return []
	return [name for name in (attached, before) if name]


def add_item_picture(product_model, address):
	"""Make the picture an ERPNext Item shows the product's main picture. True when it was placed.

	A picture at a web address stays there and is linked: the PIM fetches nothing. A picture kept on
	this site is attached to the product as well, so that the people who work on the product may see
	it. Nothing is written to the Item. False when there is no picture, or not one the PIM can use.
	"""
	address = cstr(address).strip()
	if not address or has_main_picture(product_model):
		return False
	hold_product(product_model)
	if _http_url(address):
		_place_picture(product_model, None, PRIMARY_IMAGE_ROLE, address)
		return True
	held = frappe.db.get_value(
		"File", {"file_url": address, "is_folder": 0}, ["name", "file_name", "file_type"], as_dict=True
	)
	if not held:
		return False
	kind = (held.file_type or cstr(held.file_name).rpartition(".")[2]).lower()
	if kind not in PICTURE_FILE_TYPES:
		return False
	copy = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": held.file_name,
			"file_url": address,
			"is_private": int(address.startswith("/private/")),
			"attached_to_doctype": "PIM Product Model",
			"attached_to_name": product_model,
		}
	)
	# Catalogue staff may not open the Item's own private file; the picture is shown on the Item to
	# whoever added the product from it.
	copy.insert(ignore_permissions=True)
	_place_picture(product_model, copy, PRIMARY_IMAGE_ROLE)
	return True


def _after_the_others(product_model):
	"""A new picture comes last, whatever order the others were given."""
	last = frappe.get_all(
		"PIM Product Media",
		filters={"product_model": product_model, "enabled": 1},
		pluck="sort_order",
		order_by="sort_order desc",
		limit=1,
	)
	return (int(last[0] or 0) if last else 0) + 10


def _place_picture(product_model, row, media_role, web_address=None):
	product_name = frappe.db.get_value("PIM Product Model", product_model, "product_name") or product_model
	role_name = frappe.db.get_value("PIM Media Role", media_role, "role_name") or media_role
	asset = frappe.get_doc(
		{
			"doctype": "PIM Media Asset",
			"asset_code": _next_picture_code(product_model, media_role),
			"asset_name": f"{product_name} ({role_name})"[:140],
			"asset_kind": "Image",
			"source_type": SOURCE_EXTERNAL_URL if web_address else SOURCE_FRAPPE_FILE,
			"file": None if web_address else row.name,
			"external_url": web_address,
			"enabled": 1,
		}
	).insert()
	placement = frappe.get_doc(
		{
			"doctype": "PIM Product Media",
			"product_model": product_model,
			"media_asset": asset.name,
			"media_role": media_role,
			"enabled": 1,
			"sort_order": _after_the_others(product_model),
		}
	).insert()
	return {"media_asset": asset.name, "product_media": placement.name, "media_role": media_role}


@frappe.whitelist()
def replace_main_picture(product_model, file):
	"""Put a new main picture in the place of the current one, in one step.

	The new file is checked first. Then the current main picture is taken off the
	product (its placement is disabled, not deleted) and the new one is placed.
	Everything happens under the caller's own permissions and in one transaction.
	"""
	row = _checked_picture_file(product_model, file)
	replaced = []
	for name in frappe.get_all(
		"PIM Product Media",
		filters={"product_model": product_model, "media_role": PRIMARY_IMAGE_ROLE, "enabled": 1},
		pluck="name",
	):
		_disable_placement(frappe.get_doc("PIM Product Media", name))
		replaced.append(name)
	result = _place_picture(product_model, row, PRIMARY_IMAGE_ROLE)
	result["replaced"] = replaced
	return result


@frappe.whitelist()
def remove_product_picture(product_media):
	"""Take one picture off its product.

	The placement is disabled, not deleted: the record and the file stay, so
	the history stays. Removing the main picture leaves the product without
	one, and the product then says so.
	"""
	if not product_media or not frappe.db.exists("PIM Product Media", product_media):
		frappe.throw(_("This picture is no longer on the product. Reload the page."), frappe.ValidationError)
	doc = frappe.get_doc("PIM Product Media", product_media)
	if frappe.db.get_value("PIM Media Asset", doc.media_asset, "asset_kind") != "Image":
		frappe.throw(
			_(
				"Only a picture can be removed here. A document or a video is removed under the product's documents and videos."
			),
			frappe.ValidationError,
		)
	if int(doc.enabled or 0):
		_disable_placement(doc)
	return {"product_media": doc.name, "product_model": doc.product_model, "media_role": doc.media_role}


@frappe.whitelist(methods=["POST"])
def describe_picture(product_media, text=None):
	"""Say in words what one picture shows. An empty text takes the words away."""
	if not product_media or not frappe.db.exists("PIM Product Media", product_media):
		frappe.throw(_("This picture is no longer on the product. Reload the page."), frappe.ValidationError)
	doc = frappe.get_doc("PIM Product Media", product_media)
	if not frappe.has_permission("PIM Product Media", "write", doc=doc):
		frappe.throw(
			_("Your login may not change the pictures of this product. Ask a PIM Manager if it should."),
			frappe.PermissionError,
		)
	text = cstr(text).strip()
	if len(text) > LONGEST_DESCRIPTION:
		frappe.throw(
			_("That is too long. Say what the picture shows in one sentence."), frappe.ValidationError
		)
	hold_product(doc.product_model)
	doc.alt_text = text
	doc.save()
	return {"product_media": doc.name, "alt_text": doc.alt_text or ""}


def picture_descriptions(product_model):
	"""``{asset_code: words}`` for the pictures of an approved product that were described.

	For other apps (`cetech_pim.api`), to put beside each picture in a shop. In the catalogue's main
	language. Empty while the product is not approved as it stands, since the words are checked with
	the product. A picture without words is left out: the shop then uses the product's title.
	"""
	if not frappe.db.get_value("PIM Product Model", product_model, "approval_current"):
		return {}
	rows = frappe.get_all(
		"PIM Product Media",
		filters={"product_model": product_model, "enabled": 1, "alt_text": ["is", "set"]},
		fields=["media_asset", "alt_text"],
		order_by="sort_order asc, creation asc",
	)
	codes = dict(
		frappe.get_all(
			"PIM Media Asset",
			filters={
				"name": ["in", [row.media_asset for row in rows] or [""]],
				"asset_kind": "Image",
				"enabled": 1,
			},
			fields=["name", "asset_code"],
			as_list=True,
		)
	)
	return {codes[row.media_asset]: row.alt_text for row in rows if row.media_asset in codes}


def _disable_placement(doc):
	if not frappe.has_permission("PIM Product Media", "write", doc=doc):
		frappe.throw(
			_("Your login may not change the pictures of this product. Ask a PIM Manager if it should."),
			frappe.PermissionError,
		)
	hold_product(doc.product_model)
	doc.enabled = 0
	doc.save()


@frappe.whitelist()
def product_pictures(product_model):
	"""The pictures on a product, main picture first, for the strip on the product page.

	Read-only. A private file is shown by Frappe only to someone who may read the
	record it is attached to, which is this product.
	"""
	if not product_model or not frappe.db.exists("PIM Product Model", product_model):
		frappe.throw(_("This product does not exist any more. Reload the page."), frappe.ValidationError)
	if not frappe.has_permission("PIM Product Model", "read", doc=product_model):
		frappe.throw(
			_("Your login may not open this product. Ask a PIM Manager if it should."), frappe.PermissionError
		)
	from cetech_pim.services.version_pictures import shared_order

	if not frappe.has_permission("PIM Product Media", "read"):
		return {"pictures": [], "can_change": False}
	kinds = picture_kinds()
	names = {kind.name: kind.role_name for kind in kinds}
	placements = frappe.get_all(
		"PIM Product Media",
		filters={"product_model": product_model, "enabled": 1},
		fields=["name", "media_asset", "media_role", "sort_order", "alt_text"],
		order_by="sort_order asc, creation asc",
	)
	assets = {
		row.name: row
		for row in frappe.get_all(
			"PIM Media Asset",
			filters={"name": ["in", [p.media_asset for p in placements] or [""]], "asset_kind": "Image"},
			fields=[
				"name",
				"asset_code",
				"asset_name",
				"asset_kind",
				"enabled",
				"source_type",
				"file_url",
				"external_url",
				"made_with_ai",
			],
		)
	}
	pictures = []
	for placement in placements:
		asset = assets.get(placement.media_asset)
		if not asset or not int(asset.enabled or 0) or asset.asset_kind != "Image":
			continue
		url = asset.file_url if asset.source_type == SOURCE_FRAPPE_FILE else asset.external_url
		if not url:
			continue
		picture = {
			"product_media": placement.name,
			"media_role": placement.media_role,
			"is_main": placement.media_role == PRIMARY_IMAGE_ROLE,
			# Said under the picture where it is neither the main one nor just another one.
			"kind": ""
			if placement.media_role in PICTURE_ROLES
			else names.get(placement.media_role)
			or frappe.db.get_value("PIM Media Role", placement.media_role, "role_name")
			or placement.media_role,
			"label": asset.asset_name or asset.name,
			"alt_text": placement.alt_text or "",
			"url": url,
			# A picture the PIM's AI refined and a person kept (D78): the page says so.
			"made_with_ai": bool(int(asset.made_with_ai or 0)),
		}
		placement.asset_code = asset.asset_code
		pictures.append((shared_order(placement), picture))
	# In the order every shop shows them: the main one, then as staff arranged the others.
	pictures = [picture for _order, picture in sorted(pictures, key=lambda row: row[0])]
	return {
		"pictures": pictures,
		# What a picture can be added as, other than the main one and just another one.
		"kinds": [
			{"media_role": kind.name, "name": kind.role_name}
			for kind in kinds
			if kind.name not in PICTURE_ROLES
		],
		"can_change": bool(
			frappe.has_permission("PIM Product Media", "write")
			and frappe.has_permission("PIM Product Media", "create")
			and frappe.has_permission("PIM Media Asset", "create")
			and product_is_open(product_model)
		),
	}


def has_main_picture(product_model):
	return bool(
		frappe.db.exists(
			"PIM Product Media",
			{"product_model": product_model, "media_role": PRIMARY_IMAGE_ROLE, "enabled": 1},
		)
	)


def _next_picture_code(product_model, media_role):
	"""A stable asset code from the product code: `drill_main`, then `drill_picture`, `drill_picture_2`.

	A picture of another kind carries its kind: `drill_packaging_image`.
	"""
	return _next_asset_code(product_model, PICTURE_CODE_SUFFIX.get(media_role, media_role))


def _next_asset_code(product_model, suffix):
	base = f"{_code_stem(product_model)[:110]}_{suffix}"
	code = base
	number = 1
	while frappe.db.exists("PIM Media Asset", code):
		number += 1
		code = f"{base}_{number}"
	return code


def _code_stem(product_model):
	"""The product's code in the letters an asset code may have.

	A code the PIM gives a product (PIM-PM-00002) has capitals and hyphens. An asset code is
	small letters, digits and underscores and starts with a letter: pim_pm_00002. Until this
	was done, a picture or a document was refused on every product with a code from the PIM.
	"""
	stem = re.sub(r"[^a-z0-9_]+", "_", cstr(product_model).lower()).strip("_")
	return stem if stem[:1].isalpha() else f"p_{stem}"


# ---------------------------------------------------------------- documents in one step
#
# A manual, a datasheet, a safety data sheet or a certificate is placed on a product the way a
# picture is: one upload from the product's page, and the PIM makes the Media Asset and the
# placement. The kinds offered are the media roles that take a document, so a kind a PIM
# Manager adds is offered too. A document the PIM already holds goes on one more product
# without a second upload (`use_product_document`). A video is not uploaded: its web address
# is given, and it is listed with the documents (`add_product_video`).

DOCUMENT_FILE_TYPES = frozenset({"pdf"})
# What the product page lists under its documents and videos.
LISTED_WITH_DOCUMENTS = ("Document", "Video")


def document_kinds():
	"""The media roles a document can be placed as, in their order."""
	return frappe.get_all(
		"PIM Media Role",
		filters={"allows_document": 1, "enabled": 1},
		fields=["name", "role_name", "maximum_per_product"],
		order_by="sort_order asc, role_name asc",
	)


def _may_change_documents():
	return bool(
		frappe.has_permission("PIM Product Media", "write")
		and frappe.has_permission("PIM Product Media", "create")
		and frappe.has_permission("PIM Media Asset", "create")
	)


@frappe.whitelist()
def add_product_document(product_model, file, media_role):
	"""Place one uploaded PDF on a product as a manual, datasheet or other kind, in a single step.

	As `add_product_picture`: under the caller's own permissions, in one transaction, and only
	for a file attached to this same product.
	"""
	kinds = {kind.name: kind for kind in document_kinds()}
	if media_role not in kinds:
		frappe.throw(
			_("Choose what kind of document this is: {0}.").format(
				", ".join(kind.role_name for kind in kinds.values())
			),
			frappe.ValidationError,
		)
	row = _checked_upload(
		product_model,
		file,
		DOCUMENT_FILE_TYPES,
		may_not=_("Your login may not add documents to products. Ask a PIM Manager if it should."),
		not_uploaded=_("The document was not uploaded. Try again."),
		other_record=_("Add the document from this product's own page."),
		wrong_type=_("Choose a PDF file. A Word or Excel file has to be saved as a PDF first."),
	)
	product_name = frappe.db.get_value("PIM Product Model", product_model, "product_name") or product_model
	kind = kinds[media_role]
	asset = frappe.get_doc(
		{
			"doctype": "PIM Media Asset",
			"asset_code": _next_asset_code(product_model, media_role),
			"asset_name": f"{product_name} ({kind.role_name})"[:140],
			"asset_kind": "Document",
			"source_type": SOURCE_FRAPPE_FILE,
			"file": row.name,
			"enabled": 1,
		}
	).insert()
	placement = frappe.get_doc(
		{
			"doctype": "PIM Product Media",
			"product_model": product_model,
			"media_asset": asset.name,
			"media_role": media_role,
			"enabled": 1,
		}
	).insert()
	return {"media_asset": asset.name, "product_media": placement.name, "media_role": media_role}


@frappe.whitelist()
def use_product_document(product_model, media_asset, media_role):
	"""Place a document the PIM already holds on one more product, in a single step.

	One manual often belongs to several products. Nothing is uploaded again: the same Media
	Asset gets one more placement, under the caller's own permissions. A placement that was
	removed from this product earlier is switched on again.
	"""
	kinds = {kind.name: kind for kind in document_kinds()}
	if media_role not in kinds:
		frappe.throw(
			_("Choose what kind of document this is: {0}.").format(
				", ".join(kind.role_name for kind in kinds.values())
			),
			frappe.ValidationError,
		)
	if not product_model or not frappe.db.exists("PIM Product Model", product_model):
		frappe.throw(_("This product does not exist any more. Reload the page."), frappe.ValidationError)
	if not frappe.has_permission("PIM Product Model", "read", doc=product_model):
		frappe.throw(
			_("Your login may not open this product. Ask a PIM Manager if it should."), frappe.PermissionError
		)
	may_not = _("Your login may not add documents to products. Ask a PIM Manager if it should.")
	if not frappe.has_permission("PIM Product Media", "create"):
		frappe.throw(may_not, frappe.PermissionError)
	hold_product(product_model)
	asset = None
	if media_asset:
		asset = frappe.db.get_value(
			"PIM Media Asset", media_asset, ["name", "asset_kind", "enabled"], as_dict=True
		)
	if (
		not asset
		or asset.asset_kind != "Document"
		or not int(asset.enabled or 0)
		or not frappe.has_permission("PIM Media Asset", "read", doc=asset.name)
	):
		frappe.throw(
			_("Choose a document that is already in the PIM and switched on."), frappe.ValidationError
		)
	placement = _placed(
		product_model,
		asset.name,
		media_role,
		may_not,
		already=_("This document is already on this product as its {0}.").format(kinds[media_role].role_name),
	)
	return {"media_asset": asset.name, "product_media": placement.name, "media_role": media_role}


def _placed(product_model, media_asset, media_role, may_not, already):
	"""Put an asset the PIM holds on a product. A placement removed earlier is switched on again."""
	earlier = frappe.db.get_value(
		"PIM Product Media",
		{"product_model": product_model, "media_asset": media_asset, "media_role": media_role},
		["name", "enabled"],
		as_dict=True,
	)
	if earlier and int(earlier.enabled or 0):
		frappe.throw(already, frappe.ValidationError)
	if earlier:
		placement = frappe.get_doc("PIM Product Media", earlier.name)
		if not frappe.has_permission("PIM Product Media", "write", doc=placement):
			frappe.throw(may_not, frappe.PermissionError)
		placement.enabled = 1
		placement.save()
		return placement
	return frappe.get_doc(
		{
			"doctype": "PIM Product Media",
			"product_model": product_model,
			"media_asset": media_asset,
			"media_role": media_role,
			"enabled": 1,
		}
	).insert()


def video_kinds():
	"""The media roles a video can be placed as, in their order."""
	return frappe.get_all(
		"PIM Media Role",
		filters={"allows_video": 1, "enabled": 1},
		fields=["name", "role_name"],
		order_by="sort_order asc, role_name asc",
	)


@frappe.whitelist()
def add_product_video(product_model, web_address):
	"""Place a video on a product by its web address, in a single step.

	Nothing is uploaded and nothing is fetched: the PIM keeps the address. A video the PIM
	already holds under that address is used again, so one video on several products is one
	record. Under the caller's own permissions, in one transaction.
	"""
	kinds = video_kinds()
	if not kinds:
		frappe.throw(
			_(
				"A video cannot be added, because the kind Video is switched off. A PIM Manager switches it on under Media Role in the menu."
			),
			frappe.ValidationError,
		)
	role = kinds[0]
	if not product_model or not frappe.db.exists("PIM Product Model", product_model):
		frappe.throw(_("This product does not exist any more. Reload the page."), frappe.ValidationError)
	if not frappe.has_permission("PIM Product Model", "read", doc=product_model):
		frappe.throw(
			_("Your login may not open this product. Ask a PIM Manager if it should."), frappe.PermissionError
		)
	may_not = _("Your login may not add videos to products. Ask a PIM Manager if it should.")
	for doctype in ("PIM Media Asset", "PIM Product Media"):
		if not frappe.has_permission(doctype, "create"):
			frappe.throw(may_not, frappe.PermissionError)
	hold_product(product_model)
	address = cstr(web_address).strip()
	if not _http_url(address):
		frappe.throw(
			_(
				"Give the web address of the video in full, starting with https://, as the browser shows it on the video's own page."
			),
			frappe.ValidationError,
		)
	held = frappe.db.get_value(
		"PIM Media Asset",
		{"asset_kind": "Video", "source_type": SOURCE_EXTERNAL_URL, "external_url": address, "enabled": 1},
		"name",
	)
	if held and not frappe.has_permission("PIM Media Asset", "read", doc=held):
		held = None
	if not held:
		product_name = (
			frappe.db.get_value("PIM Product Model", product_model, "product_name") or product_model
		)
		held = (
			frappe.get_doc(
				{
					"doctype": "PIM Media Asset",
					"asset_code": _next_asset_code(product_model, role.name),
					"asset_name": f"{product_name} ({role.role_name})"[:140],
					"asset_kind": "Video",
					"source_type": SOURCE_EXTERNAL_URL,
					"external_url": address,
					"enabled": 1,
				}
			)
			.insert()
			.name
		)
	placement = _placed(
		product_model, held, role.name, may_not, already=_("This video is already on this product.")
	)
	return {"media_asset": held, "product_media": placement.name, "media_role": role.name}


@frappe.whitelist()
def remove_product_document(product_media):
	"""Take one document or video off its product. The placement is disabled, not deleted, as for a picture."""
	if not product_media or not frappe.db.exists("PIM Product Media", product_media):
		frappe.throw(_("This document is no longer on the product. Reload the page."), frappe.ValidationError)
	doc = frappe.get_doc("PIM Product Media", product_media)
	kind = frappe.db.get_value("PIM Media Asset", doc.media_asset, "asset_kind")
	if kind not in LISTED_WITH_DOCUMENTS:
		frappe.throw(
			_(
				"Only a document or a video can be removed here. A picture is removed under the product's pictures."
			),
			frappe.ValidationError,
		)
	if int(doc.enabled or 0):
		if not frappe.has_permission("PIM Product Media", "write", doc=doc):
			frappe.throw(
				_(
					"Your login may not change the documents and videos of this product. Ask a PIM Manager if it should."
				),
				frappe.PermissionError,
			)
		hold_product(doc.product_model)
		doc.enabled = 0
		doc.save()
	return {
		"product_media": doc.name,
		"product_model": doc.product_model,
		"media_role": doc.media_role,
		"is_video": kind == "Video",
	}


@frappe.whitelist()
def product_documents(product_model):
	"""The documents and videos on a product and what can be added, for the product page. Read-only."""
	if not product_model or not frappe.db.exists("PIM Product Model", product_model):
		frappe.throw(_("This product does not exist any more. Reload the page."), frappe.ValidationError)
	if not frappe.has_permission("PIM Product Model", "read", doc=product_model):
		frappe.throw(
			_("Your login may not open this product. Ask a PIM Manager if it should."), frappe.PermissionError
		)
	if not frappe.has_permission("PIM Product Media", "read"):
		return {"documents": [], "kinds": [], "can_add_video": False, "can_change": False}
	kinds = document_kinds()
	names = {kind.name: kind.role_name for kind in kinds}
	placements = frappe.get_all(
		"PIM Product Media",
		filters={"product_model": product_model, "enabled": 1},
		fields=["name", "media_asset", "media_role", "sort_order"],
		order_by="sort_order asc, creation asc",
	)
	assets = {
		row.name: row
		for row in frappe.get_all(
			"PIM Media Asset",
			filters={
				"name": ["in", [p.media_asset for p in placements] or [""]],
				"asset_kind": ["in", LISTED_WITH_DOCUMENTS],
			},
			fields=[
				"name",
				"asset_name",
				"asset_kind",
				"enabled",
				"source_type",
				"file_url",
				"file_name",
				"external_url",
			],
		)
	}
	documents = []
	for placement in placements:
		asset = assets.get(placement.media_asset)
		if not asset or not int(asset.enabled or 0):
			continue
		url = asset.file_url if asset.source_type == SOURCE_FRAPPE_FILE else asset.external_url
		if not url:
			continue
		documents.append(
			{
				"product_media": placement.name,
				"media_role": placement.media_role,
				"kind": names.get(placement.media_role)
				or frappe.db.get_value("PIM Media Role", placement.media_role, "role_name")
				or placement.media_role,
				# A video is known by its address; a document by its file.
				"label": url
				if asset.asset_kind == "Video"
				else asset.file_name or asset.asset_name or asset.name,
				"url": url,
				"is_video": asset.asset_kind == "Video",
			}
		)
	order = {kind.name: index for index, kind in enumerate(kinds)}
	documents.sort(key=lambda document: order.get(document["media_role"], len(order)))
	return {
		"documents": documents,
		"kinds": [{"media_role": kind.name, "name": kind.role_name} for kind in kinds],
		"can_add_video": bool(video_kinds()),
		"can_change": _may_change_documents() and product_is_open(product_model),
	}
