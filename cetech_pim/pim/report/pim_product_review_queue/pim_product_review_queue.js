frappe.query_reports["PIM Product Review Queue"] = {
	filters: [
		{
			fieldname: "queue",
			label: __("Queue"),
			fieldtype: "Select",
			options: [
				"All review work",
				"Needs Enrichment",
				"Ready for Review",
				"Reviewed Awaiting Approval",
				"Approved but Stale",
			].join("\n"),
			default: "All review work",
		},
		{
			fieldname: "product_family",
			label: __("Family"),
			fieldtype: "Link",
			options: "PIM Product Family",
		},
	],
};
