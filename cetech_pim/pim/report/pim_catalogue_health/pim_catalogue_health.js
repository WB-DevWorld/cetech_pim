frappe.query_reports["PIM Catalogue Health"] = pimReports.settings({
	more: ["editorial_state", "google_category_state", "completeness_state", "approval_current"],
	filters: [
		{
			fieldname: "base_publication_readiness",
			label: __("Ready for Checking"),
			fieldtype: "Select",
			options: "\nReady\nNot Ready",
		},
		{
			fieldname: "product_family",
			label: __("Family"),
			fieldtype: "Link",
			options: "PIM Product Family",
		},
		{
			fieldname: "primary_category",
			label: __("Category"),
			fieldtype: "Link",
			options: "PIM Category",
		},
		{
			fieldname: "editorial_state",
			label: __("Stage"),
			fieldtype: "Select",
			options: "\nDraft\nEnrichment\nReady for Review\nReviewed\nApproved",
		},
		{
			fieldname: "google_category_state",
			label: __("Google Category"),
			fieldtype: "Select",
			options:
				"\nNot chosen\nProposed\nConfirmed\nNo category fits\nBroad, waiting for a Manager\nBroad, confirmed\nBroad, with no reason\nTaken out of Google's list",
		},
		{
			fieldname: "completeness_state",
			label: __("Everything Filled In"),
			fieldtype: "Select",
			options: "\nComplete\nIncomplete",
		},
		{
			fieldname: "approval_current",
			label: __("Approval Still Good"),
			fieldtype: "Select",
			options: pimReports.yesNo(),
		},
	],
	links: {
		product_name: function (row) {
			return ["PIM Product Model", row.name];
		},
	},
	yes_no: ["approval_current"],
});
