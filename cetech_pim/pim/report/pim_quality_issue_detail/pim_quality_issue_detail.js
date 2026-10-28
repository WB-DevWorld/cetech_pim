frappe.query_reports["PIM Quality Issue Detail"] = {
	formatter: function (value, row, column, data, default_formatter) {
		if (column.fieldname === "message") {
			return frappe.utils.escape_html(value == null ? "" : String(value));
		}
		return default_formatter(value, row, column, data);
	},
	filters: [
		{
			fieldname: "entity_doctype",
			label: __("Entity Type"),
			fieldtype: "Select",
			options: "\nPIM Product Model\nPIM Listing",
		},
		{
			fieldname: "entity_name",
			label: __("Entity"),
			fieldtype: "Data",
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
			default: "Open",
		},
		{
			fieldname: "blocks_readiness",
			label: __("Blocks Readiness"),
			fieldtype: "Select",
			options: "\n1\n0",
		},
	],
};
