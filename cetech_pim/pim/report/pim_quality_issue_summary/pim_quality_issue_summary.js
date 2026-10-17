frappe.query_reports["PIM Quality Issue Summary"] = {
	filters: [
		{
			fieldname: "entity_doctype",
			label: __("Entity Type"),
			fieldtype: "Select",
			options: "\nPIM Product Model\nPIM Listing",
		},
		{
			fieldname: "quality_rule",
			label: __("Rule"),
			fieldtype: "Link",
			options: "PIM Quality Rule",
		},
		{
			fieldname: "severity",
			label: __("Severity"),
			fieldtype: "Select",
			options: "\nInfo\nWarning\nError\nBlocking",
		},
		{
			fieldname: "status",
			label: __("Status"),
			fieldtype: "Select",
			options: "\nOpen\nResolved",
		},
		{
			fieldname: "blocks_readiness",
			label: __("Blocks Readiness"),
			fieldtype: "Select",
			options: "\n1\n0",
		},
	],
};
