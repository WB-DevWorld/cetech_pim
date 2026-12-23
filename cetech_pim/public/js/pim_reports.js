// What the five PIM reports share: the filters most people use in sight and the others behind
// "More filters", Yes and No for a tick, and a product's or listing's name that opens it. The
// report files keep their own filters and columns; their titles are in pim_pages.js.

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) module.exports = api;
	root.pimReports = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	var PHONE = 768;
	var NAME_WIDTH = 180;

	function translate(text, args) {
		if (typeof root.__ === "function") return root.__(text, args);
		return String(text);
	}

	function escapeHtml(value) {
		return String(value === undefined || value === null ? "" : value)
			.replace(/&/g, "&amp;")
			.replace(/</g, "&lt;")
			.replace(/>/g, "&gt;")
			.replace(/"/g, "&quot;")
			.replace(/'/g, "&#39;");
	}

	function yesNo() {
		return [
			{ value: "", label: "" },
			{ value: "1", label: translate("Yes") },
			{ value: "0", label: translate("No") },
		];
	}

	// The staff word for a record type that a report can be about.
	function kindWord(doctype) {
		if (doctype === "PIM Product Model") return translate("Product");
		if (doctype === "PIM Listing") return translate("Listing");
		return doctype || "";
	}

	function address(doctype, name) {
		return "/desk/" + doctype.toLowerCase().replace(/ /g, "-") + "/" + encodeURIComponent(name);
	}

	// `links`: {column: function (row) -> [record type, name]}. The column's text opens that record.
	function format(options, value, row, column, data, standard) {
		var name = column && column.fieldname;
		var link = data && options.links && options.links[name] ? options.links[name](data) : null;
		if (link && link[0] && link[1]) {
			return '<a class="pim-report-link" style="text-decoration: underline" href="' + escapeHtml(address(link[0], link[1])) + '">' + escapeHtml(value || link[1]) + "</a>";
		}
		if (data && options.words && options.words[name]) return escapeHtml(options.words[name](value, data));
		if (data && (options.yes_no || []).indexOf(name) !== -1) {
			return escapeHtml(translate(Number(value) ? "Yes" : "No"));
		}
		if ((options.plain || []).indexOf(name) !== -1) return escapeHtml(value);
		return standard(value, row, column, data);
	}

	function hasValue(filter) {
		var value = typeof filter.get_value === "function" ? filter.get_value() : null;
		return Array.isArray(value) ? value.length > 0 : value !== undefined && value !== null && value !== "";
	}

	// A filter in use is always in sight: what narrows the rows must not be hidden.
	function showFilters(report, options) {
		var hidden = 0;
		(report.filters || []).forEach(function (filter) {
			if ((options.more || []).indexOf(filter.df.fieldname) === -1) return;
			var show = report.pim_all_filters || hasValue(filter);
			filter.$wrapper.toggleClass("hide", !show);
			if (!show) hidden += 1;
		});
		if (report.pim_more_button) report.pim_more_button.toggleClass("hide", !hidden);
	}

	function dress(report, options) {
		var form = report.page.page_form;
		form.find(".pim-more-filters").remove();
		report.pim_all_filters = false;
		report.pim_more_button = null;
		if ((options.more || []).length) {
			report.pim_more_button = root
				.$('<button type="button" class="btn btn-default btn-sm pim-more-filters" style="height: 28px; margin: 0 8px 8px"></button>')
				.text(translate("More filters"))
				.on("click", function () {
					report.pim_all_filters = true;
					showFilters(report, options);
				})
				.appendTo(form);
		}
		showFilters(report, options);
	}

	// Frappe's settings of one report, from the short description its file gives.
	function settings(options) {
		return {
			filters: options.filters,
			onload: function (report) {
				dress(report, options);
			},
			after_refresh: function (report) {
				showFilters(report, options);
			},
			formatter: function (value, row, column, data, standard) {
				return format(options, value, row, column, data, standard);
			},
			// A phone has no room for search boxes over the columns, or for a name as wide as the
			// screen: what comes after the name must be seen too. A computer keeps both.
			get_datatable_options: function (table) {
				if (root.innerWidth && root.innerWidth < PHONE) {
					table.inlineFilters = false;
					if (table.columns && table.columns[0]) {
						table.columns[0].width = Math.min(table.columns[0].width || NAME_WIDTH, NAME_WIDTH);
					}
				}
				return table;
			},
		};
	}

	return {
		settings: settings,
		yesNo: yesNo,
		kindWord: kindWord,
		format: format,
		showFilters: showFilters,
	};
});
