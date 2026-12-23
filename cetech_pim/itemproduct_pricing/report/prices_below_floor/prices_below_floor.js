// Copyright (c) 2026, CETECH Ghana
// License: MIT. See license.txt

frappe.query_reports["Prices Below Floor"] = {
	filters: [
		{ fieldname: "company", label: __("Owning Business"), fieldtype: "Link", options: "Company" },
		{ fieldname: "price_list", label: __("Price List"), fieldtype: "Link", options: "Price List" },
		{ fieldname: "item_code", label: __("Item"), fieldtype: "Link", options: "Item" },
		{ fieldname: "show_without_floor", label: __("Show Items With No Floor"), fieldtype: "Check" },
	],
};
