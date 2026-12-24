frappe.query_reports["PIM AI Answers"] = pimReports.settings({
	more: ["product_family"],
	filters: [
		{
			fieldname: "work",
			label: __("Work"),
			fieldtype: "Select",
			options: "\nRead from photos\nSuggested for the product",
		},
		{
			fieldname: "from_date",
			label: __("From"),
			fieldtype: "Date",
		},
		{
			fieldname: "to_date",
			label: __("To"),
			fieldtype: "Date",
		},
		{
			fieldname: "product_family",
			label: __("Family"),
			fieldtype: "Link",
			options: "PIM Product Family",
		},
	],
});
