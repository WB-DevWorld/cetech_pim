frappe.query_reports["PIM Quality Issue Detail"] = pimReports.settings({
	more: ["severity", "quality_rule", "entity_name"],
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
			default: "Open",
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
		{
			fieldname: "entity_name",
			label: __("Record Code"),
			fieldtype: "Data",
		},
	],
	links: {
		entity_title: function (row) {
			return [row.entity_doctype, row.entity_name];
		},
	},
	words: { entity_doctype: pimReports.kindWord },
	yes_no: ["blocks_readiness"],
	plain: ["message"],
});
