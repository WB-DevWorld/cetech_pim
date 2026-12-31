# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from cetech_pim.services.health import refresh_product
from cetech_pim.services.lasting_ids import keep_lasting_id
from cetech_pim.services.same_moment import back_to
from cetech_pim.services.sku import copy_item_snapshot, validate_sku


class PIMSKU(Document):
	def _validate_links(self):
		# Frappe checks links before `validate` runs. Until 0.8.2 the three Item fields used
		# `fetch_from`, which replaced a submitted value at this point. Catalogue staff can no
		# longer read Items, so the fetch is gone from the form and is done here instead.
		copy_item_snapshot(self)
		super()._validate_links()

	def validate(self):
		keep_lasting_id(self)
		validate_sku(self)

	def insert(self, *args, **kwargs):
		"""A SKU saved without an Item may have its Item made by the PIM (services/items.py).

		The Item and the SKU are one change: a savepoint makes sure that a SKU refused after the
		Item was made takes the Item and its PIM code back with it, also when the caller catches
		the error and carries on.
		"""
		# Not `is_new()`: Frappe marks the record new only once `insert` has started.
		if (self.get("erp_item") or "").strip():
			return super().insert(*args, **kwargs)
		point = f"pim_sku_item_{frappe.generate_hash(length=10)}"
		frappe.db.savepoint(point)
		try:
			return super().insert(*args, **kwargs)
		except Exception as exc:
			back_to(point, exc)
			raise

	def db_insert(self, *args, **kwargs):
		self._one_active_sku_per_item(super().db_insert, *args, **kwargs)

	def db_update(self, *args, **kwargs):
		self._one_active_sku_per_item(super().db_update, *args, **kwargs)

	def _one_active_sku_per_item(self, write, *args, **kwargs):
		"""Turn the database's refusal of a second enabled SKU into the message staff already know."""
		try:
			return write(*args, **kwargs)
		except (frappe.DuplicateEntryError, frappe.UniqueValidationError) as exc:
			text = str(exc)
			if "active_item_key" in text:
				# Frappe has already queued "Active Item Key must be unique"; staff should see one message.
				frappe.clear_last_message()
				frappe.throw(
					_(
						"ERPNext Item {0} is already linked to an active PIM SKU. Use that item, or choose another ERPNext Item."
					).format(self.erp_item),
					frappe.ValidationError,
				)
			if "sku_code" in text:
				frappe.clear_last_message()
				frappe.throw(
					_(
						"The PIM code {0} is already on another SKU. Save again to receive the next code."
					).format(self.sku_code),
					frappe.ValidationError,
				)
			if "variant_key" in text:
				frappe.clear_last_message()
				frappe.throw(
					_(
						"Another item of this product already has {0}. Two items of one product cannot have the same variant values."
					).format(self.variant_label or _("these values")),
					frappe.ValidationError,
				)
			raise

	def on_update(self):
		# Do not bump the product timestamp. The caller may still be saving it.
		products = self._affected_products()
		for product in products:
			refresh_product(product, update_modified=False)
		from cetech_pim.services.review import bump_products, sku_relationship_is_material

		if sku_relationship_is_material(self):
			bump_products(products)

	def after_delete(self):
		refresh_product(self.product_model, update_modified=False)
		from cetech_pim.services.review import bump_product_revision

		bump_product_revision(self.product_model)

	def _affected_products(self):
		products = {self.product_model} if self.product_model else set()
		previous = self.get_doc_before_save()
		if previous and previous.product_model:
			products.add(previous.product_model)
		return products
