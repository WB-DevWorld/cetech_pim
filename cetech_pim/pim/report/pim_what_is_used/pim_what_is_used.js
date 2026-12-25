// The staff words of a list, form or report, as its own page has them (pim_pages.js).
function pim_staff_words(value, row, shown_in) {
	const pages = (window.pimEveryPage && window.pimEveryPage.pages) || {};
	const words = pages[row.record] && pages[row.record].title;
	const named = shown_in === "place" ? row.kind === "Button" || row.kind === "Switch" : ["List", "Form", "Report"].includes(row.kind);
	return words && named ? __(words) : value;
}

frappe.query_reports["PIM What Is Used"] = pimReports.settings({
	words: {
		what: (value, row) => pim_staff_words(value, row, "what"),
		place: (value, row) => pim_staff_words(value, row, "place"),
		kind: (value) => __(value),
	},
	filters: [
		{
			fieldname: "from_date",
			label: __("From"),
			fieldtype: "Date",
			default: frappe.datetime.add_days(frappe.datetime.get_today(), -90),
		},
		{
			fieldname: "to_date",
			label: __("To"),
			fieldtype: "Date",
		},
		{
			fieldname: "kind",
			label: __("Kind"),
			fieldtype: "Select",
			options: "\nPage\nList\nForm\nReport\nButton\nSwitch",
		},
		{
			fieldname: "not_used",
			label: __("Only What Nobody Used"),
			fieldtype: "Check",
		},
	],
});
