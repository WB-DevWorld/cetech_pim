# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Fill slug_key for content saved before the unique slug index existed."""


def execute():
	import frappe

	if not frappe.db.table_exists("PIM Localized Content"):
		return
	if not frappe.db.has_column("PIM Localized Content", "slug_key"):
		return
	from cetech_pim.services.content import slug_key_for

	rows = frappe.get_all("PIM Localized Content", fields=["name", "locale", "slug", "slug_key"])
	for row in rows:
		key = slug_key_for(row.locale, row.slug)
		if row.slug_key == key:
			continue
		frappe.db.sql(
			"update `tabPIM Localized Content` set slug_key=%s where name=%s",
			(key, row.name),
		)
