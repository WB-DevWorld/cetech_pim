# Copyright (c) 2026, CETECH Ghana
# License: MIT. See license.txt

"""Call the two search boxes by their names on the product text form, in the quality rules too.

The product text form calls its two search boxes Search Title and Search Description (the
checker's W34, 30 Nov 2026: "SEO" and "meta" are not staff words). The two rules that warn when
they are empty are renamed to match, where a Manager has not renamed them already. Nothing
else of the rules changes, `modified` is not touched, and running it again changes nothing.
"""

RENAMED = {
	"missing_seo_title": (
		("SEO Title Missing", "Search Title Missing"),
		(
			"Warns when a required-locale content record exists without an SEO title. It does not block base readiness.",
			"Warns when a required-locale content record exists without a search title. It does not block base readiness.",
		),
	),
	"missing_meta_description": (
		("Meta Description Missing", "Search Description Missing"),
		(
			"Warns when a required-locale content record exists without a meta description. It does not block base readiness.",
			"Warns when a required-locale content record exists without a search description. It does not block base readiness.",
		),
	),
}


def execute():
	import frappe

	for rule, ((old_name, new_name), (old_text, new_text)) in RENAMED.items():
		row = frappe.db.get_value("PIM Quality Rule", rule, ["rule_name", "description"], as_dict=True)
		if not row:
			continue
		if row.rule_name == old_name:
			frappe.db.set_value("PIM Quality Rule", rule, "rule_name", new_name, update_modified=False)
		if row.description == old_text:
			frappe.db.set_value("PIM Quality Rule", rule, "description", new_text, update_modified=False)
