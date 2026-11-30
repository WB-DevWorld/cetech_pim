frappe.query_reports["PIM Catalogue Health"] = {
	filters: [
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
			fieldname: "completeness_state",
			label: __("Completeness State"),
			fieldtype: "Select",
			options: "\nComplete\nIncomplete",
		},
		{
			fieldname: "base_publication_readiness",
			label: __("Base Readiness"),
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
		{
			fieldname: "google_category_state",
			label: __("Google Category"),
			fieldtype: "Select",
			options: "\nNot chosen\nProposed\nConfirmed",
		},
	],
};
