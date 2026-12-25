frappe.query_reports["PIM Items Without Batches"] = pimReports.settings({
	yes_no: ["stock_moved"],
	links: {
		product_name: (row) => ["PIM Product Model", row.product],
	},
	filters: [
		{
			fieldname: "stock_moved",
			label: __("Stock Moved"),
			fieldtype: "Select",
			options: pimReports.yesNo(),
		},
	],
});
