// Copyright (c) 2026, CETECH Ghana
// License: MIT. See license.txt

frappe.query_reports["Prices for Each Country"] = pimReports.settings({
	filters: [
		{ fieldname: "company", label: __("Owning Business"), fieldtype: "Link", options: "Company", reqd: 1 },
		{ fieldname: "country", label: __("Country"), fieldtype: "Link", options: "Country" },
		{ fieldname: "item_code", label: __("Item"), fieldtype: "Link", options: "Item" },
		{ fieldname: "only_missing", label: __("Only Where Something Is Missing"), fieldtype: "Check" },
	],
	links: {
		item_name: function (row) {
			return ["Item", row.item_code];
		},
	},
	plain: ["missing"],
});
