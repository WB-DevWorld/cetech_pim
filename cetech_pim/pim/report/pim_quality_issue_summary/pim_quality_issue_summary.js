frappe.query_reports["PIM Quality Issue Summary"] = pimReports.settings({
	more: ["severity", "quality_rule"],
	filters: [
		{
			fieldname: "blocks_readiness",
			label: __("Must Be Fixed"),
			fieldtype: "Select",
			options: pimReports.yesNo(),
		},
		{
			fieldname: "entity_doctype",
			label: __("About"),
			fieldtype: "Select",
			options: [
				{ value: "", label: "" },
				{ value: "PIM Product Model", label: pimReports.kindWord("PIM Product Model") },
				{ value: "PIM Listing", label: pimReports.kindWord("PIM Listing") },
			],
		},
		{
			fieldname: "status",
			label: __("Status"),
			fieldtype: "Select",
			options: "\nOpen\nResolved",
		},
		{
			fieldname: "severity",
			label: __("How Serious"),
			fieldtype: "Select",
			options: "\nInfo\nWarning\nError\nBlocking",
		},
		{
			fieldname: "quality_rule",
			label: __("Rule"),
			fieldtype: "Link",
			options: "PIM Quality Rule",
		},
	],
	words: { entity_doctype: pimReports.kindWord },
	yes_no: ["blocks_readiness"],
});
