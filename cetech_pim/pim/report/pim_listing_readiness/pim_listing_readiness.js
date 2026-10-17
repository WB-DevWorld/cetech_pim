frappe.query_reports["PIM Listing Readiness"] = {
	filters: [
		{
			fieldname: "environment",
			label: __("Environment"),
			fieldtype: "Select",
			options: "\nDevelopment\nStaging\nProduction",
		},
		{
			fieldname: "external_system",
			label: __("External System"),
			fieldtype: "Link",
			options: "PIM External System",
		},
		{
			fieldname: "external_instance",
			label: __("Instance"),
			fieldtype: "Link",
			options: "PIM External Instance",
		},
		{
			fieldname: "sales_surface",
			label: __("Surface"),
			fieldtype: "Link",
			options: "PIM Sales Surface",
		},
		{
			fieldname: "locale",
			label: __("Locale"),
			fieldtype: "Link",
			options: "Language",
		},
		{
			fieldname: "listing_readiness",
			label: __("Readiness"),
			fieldtype: "Select",
			options: "\nReady\nNot Ready",
		},
		{
			fieldname: "editorial_state",
			label: __("Editorial State"),
			fieldtype: "Select",
			options: "\nDraft\nEnrichment\nReady for Review\nReviewed\nApproved",
		},
		{
			fieldname: "approval_current",
			label: __("Approval Current"),
			fieldtype: "Select",
			options: "\n1\n0",
		},
	],
};
