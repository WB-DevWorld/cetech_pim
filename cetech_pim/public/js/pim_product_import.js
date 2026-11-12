// Product list: "Import products from a sheet".
//
// One dialog. Choose the family, download the sheet made for it, fill it, upload it.
// "Check the sheet" reports what an import would do and saves nothing. Only after a check
// is "Import" offered, and it saves the products whose lines are all in order.
// The server does all the work (cetech_pim.services.product_import); this file only shows it.

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) {
		module.exports = api;
	}
	root.pimProductImport = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	var TEMPLATE_METHOD = "cetech_pim.services.product_import.import_template";
	var CHECK_METHOD = "cetech_pim.services.product_import.check_sheet";
	var IMPORT_METHOD = "cetech_pim.services.product_import.import_sheet";
	var MENU_LABEL = "Import products from a sheet";
	var NEEDED = ["PIM Product Model", "PIM SKU", "PIM Sellable Offer"];

	function translate(text) {
		return typeof root.__ === "function" ? root.__(text) : text;
	}

	function escapeHtml(text) {
		return String(text === undefined || text === null ? "" : text)
			.replace(/&/g, "&amp;")
			.replace(/</g, "&lt;")
			.replace(/>/g, "&gt;")
			.replace(/"/g, "&quot;");
	}

	function desk(scope) {
		var frappe = scope.frappe;
		return {
			canCreate: function (doctype) {
				return !!(frappe.model && frappe.model.can_create && frappe.model.can_create(doctype));
			},
			call: function (options) {
				return frappe.call(options);
			},
			dialog: function (options) {
				return new frappe.ui.Dialog(options);
			},
			message: function (message) {
				frappe.msgprint(message);
			},
			download: function (filename, text) {
				var link = scope.document.createElement("a");
				// The first character tells Excel the file is UTF-8.
				link.href = "data:text/csv;charset=utf-8," + encodeURIComponent("﻿" + text);
				link.download = filename;
				scope.document.body.appendChild(link);
				link.click();
				scope.document.body.removeChild(link);
			},
		};
	}

	function csvLine(cells) {
		return (cells || [])
			.map(function (cell) {
				var text = String(cell === undefined || cell === null ? "" : cell);
				return /[",\r\n]/.test(text) ? '"' + text.replace(/"/g, '""') + '"' : text;
			})
			.join(",");
	}

	function notesHtml(template) {
		var html = "<ul class='small' style='padding-left:18px'>";
		(template.notes || []).forEach(function (note) {
			html += "<li>" + escapeHtml(note) + "</li>";
		});
		if ((template.left_out || []).length) {
			html +=
				"<li>" +
				escapeHtml(translate("Not in the sheet, enter on the product afterwards:")) +
				" " +
				escapeHtml(template.left_out.join(", ")) +
				"</li>";
		}
		return html + "</ul>";
	}

	function summaryText(result) {
		var counts = result.counts || {};
		var saved = !!result.saved;
		var parts = [];
		if (!counts.products) return "";
		parts.push(
			(saved ? translate("Saved") : translate("In order")) +
				": " +
				(counts.products_in_order || 0) +
				" " +
				translate("of") +
				" " +
				counts.products +
				" " +
				translate("products") +
				" (" +
				(counts.new_products || 0) +
				" " +
				translate("new") +
				", " +
				(counts.items || 0) +
				" " +
				translate("items") +
				", " +
				(counts.offers || 0) +
				" " +
				translate("offers") +
				")."
		);
		if (counts.products_with_problems) {
			parts.push(
				counts.products_with_problems +
					" " +
					(saved
						? translate("with problems were left out. Nothing of them was saved.")
						: translate("with problems would be left out."))
			);
		}
		if (!saved) parts.push(translate("Nothing has been saved yet."));
		return parts.join(" ");
	}

	function reportHtml(result) {
		if (!result) return "";
		var html = "";
		(result.problems || []).forEach(function (problem) {
			html += "<p class='text-danger'>" + escapeHtml(problem) + "</p>";
		});
		var summary = summaryText(result);
		if (summary) html += "<p><b>" + escapeHtml(summary) + "</b></p>";
		(result.products || []).forEach(function (product) {
			var title = escapeHtml(product.product_name || product.product_code) +
				" <span class='text-muted'>(" + escapeHtml(product.product_code) + ")</span>";
			var state = product.ok
				? "<span class='indicator-pill green'>" +
					escapeHtml(result.saved ? translate("Saved") : translate("In order")) +
					"</span>"
				: "<span class='indicator-pill red'>" + escapeHtml(translate("Left out")) + "</span>";
			html += "<div style='margin-top:10px'>" + state + " " + title + "</div>";
			if (product.message) {
				html += "<div class='small text-muted'>" + escapeHtml(product.message) + "</div>";
			}
			var listed = (product.lines || []).filter(function (line) {
				return !line.ok || line.message;
			});
			if (listed.length) {
				html += "<ul class='small' style='padding-left:18px;margin-bottom:0'>";
				listed.forEach(function (line) {
					html +=
						"<li" +
						(line.ok ? "" : " class='text-danger'") +
						">" +
						escapeHtml(translate("Line")) +
						" " +
						escapeHtml(line.line) +
						(line.item ? " (" + escapeHtml(line.item) + ")" : "") +
						": " +
						escapeHtml(line.message || translate("not saved")) +
						"</li>";
				});
				html += "</ul>";
			}
		});
		return html;
	}

	function canImport(services) {
		return NEEDED.every(function (doctype) {
			return services.canCreate(doctype);
		});
	}

	function open(listview, services) {
		var template = null;
		var dialog = services.dialog({
			title: translate(MENU_LABEL),
			size: "large",
			fields: [
				{
					fieldname: "product_family",
					fieldtype: "Link",
					options: "PIM Product Family",
					label: translate("Product Family"),
					reqd: 1,
					description: translate("One sheet holds the products of one family."),
					onchange: function () {
						loadTemplate();
					},
				},
				{ fieldname: "how", fieldtype: "HTML" },
				{
					fieldname: "sheet",
					fieldtype: "Attach",
					label: translate("The filled sheet (CSV or Excel)"),
					onchange: function () {
						clearReport();
					},
				},
				{ fieldname: "report", fieldtype: "HTML" },
			],
			primary_action_label: translate("Check the sheet"),
			primary_action: function () {
				run(CHECK_METHOD);
			},
		});

		function setHtml(fieldname, html) {
			var field = dialog.fields_dict && dialog.fields_dict[fieldname];
			if (field && field.$wrapper && typeof field.$wrapper.html === "function") field.$wrapper.html(html);
		}

		function clearReport() {
			setHtml("report", "");
			if (typeof dialog.set_secondary_action_label === "function") {
				dialog.set_secondary_action_label("");
			}
			if (dialog.get_secondary_btn) dialog.get_secondary_btn().addClass("hide");
		}

		function loadTemplate() {
			var family = dialog.get_value("product_family");
			template = null;
			clearReport();
			if (!family) {
				setHtml("how", "");
				return;
			}
			services.call({
				method: TEMPLATE_METHOD,
				args: { product_family: family },
				callback: function (response) {
					template = response && response.message;
					if (!template) return;
					setHtml(
						"how",
						"<p><button type='button' class='btn btn-default btn-sm pim-import-download'>" +
							escapeHtml(translate("Download the sheet for this family")) +
							"</button></p>" +
							notesHtml(template)
					);
					var wrapper = dialog.fields_dict.how.$wrapper;
					if (wrapper && typeof wrapper.find === "function") {
						wrapper.find(".pim-import-download").on("click", function () {
							services.download(template.filename, csvLine(template.headings) + "\r\n");
						});
					}
				},
			});
		}

		function run(method) {
			var values = dialog.get_values();
			if (!values) return;
			if (!values.sheet) {
				services.message(translate("Upload the filled sheet first."));
				return;
			}
			services.call({
				method: method,
				args: { product_family: values.product_family, file_url: values.sheet },
				freeze: true,
				freeze_message: method === IMPORT_METHOD ? translate("Importing") : translate("Checking"),
				callback: function (response) {
					var result = response && response.message;
					if (!result) return;
					setHtml("report", reportHtml(result));
					var ready = !result.saved && (result.counts || {}).products_in_order > 0;
					if (ready && typeof dialog.set_secondary_action === "function") {
						dialog.set_secondary_action(function () {
							run(IMPORT_METHOD);
						});
						var count = result.counts.products_in_order;
						dialog.set_secondary_action_label(
							translate("Import") + " " + count + " " + translate(count === 1 ? "product" : "products")
						);
						if (dialog.get_secondary_btn) dialog.get_secondary_btn().removeClass("hide");
					} else {
						clearSecondary();
					}
					if (result.saved && listview && typeof listview.refresh === "function") listview.refresh();
				},
			});
		}

		function clearSecondary() {
			if (dialog.get_secondary_btn) dialog.get_secondary_btn().addClass("hide");
		}

		dialog.show();
		return dialog;
	}

	function mount(listview, services) {
		services = services || desk(root);
		if (!listview || !listview.page || typeof listview.page.add_menu_item !== "function") return false;
		if (!canImport(services)) return false;
		listview.page.add_menu_item(translate(MENU_LABEL), function () {
			open(listview, services);
		});
		return true;
	}

	return {
		templateMethod: TEMPLATE_METHOD,
		checkMethod: CHECK_METHOD,
		importMethod: IMPORT_METHOD,
		menuLabel: MENU_LABEL,
		csvLine: csvLine,
		notesHtml: notesHtml,
		summaryText: summaryText,
		reportHtml: reportHtml,
		canImport: canImport,
		open: open,
		mount: mount,
		desk: desk,
	};
});
