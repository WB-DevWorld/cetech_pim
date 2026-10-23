# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.model.document import Document

from cetech_pim.services.media import refresh_products_using_asset, validate_media_asset


class PIMMediaAsset(Document):
	def validate(self):
		validate_media_asset(self)

	def on_update(self):
		from cetech_pim.services.review import asset_source_is_material, bump_products, products_using_asset

		_link_unattached_file(self)
		refresh_products_using_asset(self.name)
		if asset_source_is_material(self):
			bump_products(products_using_asset(self.name))

	def on_trash(self):
		from cetech_pim.services.review import bump_products, products_using_asset

		products = products_using_asset(self.name)
		refresh_products_using_asset(self.name)
		bump_products(products)


def _link_unattached_file(doc):
	"""Record the asset as the File parent when the file has no parent yet.

	Frappe allows a private file to be read by someone who can read its parent.
	This does not change the file bytes or its privacy, and it does not replace
	a parent that is already set.
	"""
	import frappe

	if doc.source_type != "Frappe File" or not doc.file or not doc.name:
		return
	current = frappe.db.get_value(
		"File",
		doc.file,
		["attached_to_doctype", "attached_to_name"],
		as_dict=True,
	)
	if not current or current.attached_to_doctype or current.attached_to_name:
		return
	frappe.db.set_value(
		"File",
		doc.file,
		{
			"attached_to_doctype": "PIM Media Asset",
			"attached_to_name": doc.name,
			"attached_to_field": "file",
		},
		update_modified=False,
	)
