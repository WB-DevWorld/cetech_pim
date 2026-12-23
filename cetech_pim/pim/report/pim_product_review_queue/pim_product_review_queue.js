frappe.query_reports["PIM Product Review Queue"] = pimReports.settings({
	filters: [
		{
			fieldname: "queue",
			label: __("Waiting For"),
			fieldtype: "Select",
			options: [
				{ value: "All review work", label: __("Anything") },
				{ value: "Needs Enrichment", label: __("An Editor to finish it") },
				{ value: "Ready for Review", label: __("A Reviewer to check it") },
				{ value: "Reviewed Awaiting Approval", label: __("A Manager to approve it") },
				{ value: "Approved but Stale", label: __("Approval again, after a change") },
			],
			default: "All review work",
		},
		{
			fieldname: "product_family",
			label: __("Family"),
			fieldtype: "Link",
			options: "PIM Product Family",
		},
	],
	links: {
		product_name: function (row) {
			return ["PIM Product Model", row.name];
		},
	},
	yes_no: ["approval_current"],
});
