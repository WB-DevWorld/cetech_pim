frappe.query_reports["PIM Listing Readiness"] = pimReports.settings({
	more: ["approval_current", "locale", "environment", "external_system", "external_instance"],
	filters: [
		{
			fieldname: "listing_readiness",
			label: __("Ready"),
			fieldtype: "Select",
			options: "\nReady\nNot Ready",
		},
		{
			fieldname: "sales_surface",
			label: __("Shop"),
			fieldtype: "Link",
			options: "PIM Sales Surface",
		},
		{
			fieldname: "editorial_state",
			label: __("Stage"),
			fieldtype: "Select",
			options: "\nDraft\nEnrichment\nReady for Review\nReviewed\nApproved",
		},
		{
			fieldname: "approval_current",
			label: __("Approval Still Good"),
			fieldtype: "Select",
			options: pimReports.yesNo(),
		},
		{
			fieldname: "locale",
			label: __("Language"),
			fieldtype: "Link",
			options: "Language",
		},
		{
			fieldname: "environment",
			label: __("Live or Practice"),
			fieldtype: "Select",
			options: "\nDevelopment\nStaging\nProduction",
		},
		{
			fieldname: "external_system",
			label: __("Shop System"),
			fieldtype: "Link",
			options: "PIM External System",
		},
		{
			fieldname: "external_instance",
			label: __("Store"),
			fieldtype: "Link",
			options: "PIM External Instance",
		},
	],
	links: {
		listing_title: function (row) {
			return ["PIM Listing", row.name];
		},
	},
	yes_no: ["approval_current"],
	plain: ["readiness_summary"],
});
