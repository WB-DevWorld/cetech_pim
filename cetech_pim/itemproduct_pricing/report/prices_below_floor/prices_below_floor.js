// Copyright (c) 2026, CETECH Ghana
// License: MIT. See license.txt

frappe.query_reports["Prices Below Floor"] = pimReports.settings({
	filters: [
		{ fieldname: "price_list", label: __("Price List"), fieldtype: "Link", options: "Price List" },
		{ fieldname: "item_code", label: __("Item"), fieldtype: "Link", options: "Item" },
		{ fieldname: "company", label: __("Owning Business"), fieldtype: "Link", options: "Company" },
		{ fieldname: "show_without_floor", label: __("Show Items With No Lowest Price"), fieldtype: "Check" },
	],
	links: {
		item_name: function (row) {
			return ["Item", row.item_code];
		},
	},
	plain: ["note"],
});
