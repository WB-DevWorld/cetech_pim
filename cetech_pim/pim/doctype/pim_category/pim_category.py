# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

from frappe.utils.nestedset import NestedSet

from cetech_pim.services.taxonomy import refresh_products_using_category, validate_category


class PIMCategory(NestedSet):
	def validate(self):
		validate_category(self)
		from cetech_pim.services.google_categories import validate_category_map

		validate_category_map(self)

	def on_update(self):
		from cetech_pim.services.google_categories import apply_category_map_change
		from cetech_pim.services.review import bump_products, products_using_category, values_changed

		previous = self.get_doc_before_save()
		was_enabled = int(previous.enabled) if previous else 1
		label_changed = bool(previous) and values_changed(self, previous, ("category_name", "description"))
		super().on_update()
		enabled_now = int(self.enabled or 0)
		if was_enabled and not enabled_now:
			refresh_products_using_category(self.name)
		if label_changed:
			bump_products(products_using_category(self.name))
		# The category map: products of this category that only the map spoke for follow it.
		apply_category_map_change(self)
