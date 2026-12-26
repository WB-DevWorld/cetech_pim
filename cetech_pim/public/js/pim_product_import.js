// Product list: "Import products from a sheet".
//
// One dialog. Choose the family, download the sheet made for it, fill it, upload it.
// "Check the sheet" reports what an import would do and saves nothing. Only after a check
// is "Import" offered, and it saves the products whose lines are all in order.
// The check also lists the new products that the PIM may have already under another spelling
// (D73). That list is for a person to read: "Import" is offered all the same.
// The server does all the work (cetech_pim.services.product_import); this file only shows it.
//
// "Download products as a sheet" hands a family's products out with the same headings, for
// anyone who may read products (cetech_pim.services.product_export). Nothing is saved by it.
//
// The same list has "Example products" for a PIM Manager: load two ready-made products to show
// or try the PIM, and remove them again (cetech_pim.services.examples).

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) {
		module.exports = api;
	}
	root.pimProductImport = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	var TEMPLATE_METHOD = "cetech_pim.services.product_import.import_template";
	var TEMPLATE_FILE_METHOD = "cetech_pim.services.product_import.template_file";
	var STATE_METHOD = "cetech_pim.services.long_sheets.long_sheet_state";
	// How often the page asks how far a long sheet is.
	var FOLLOW_EVERY = 2000;
	// A report of more products than this lists only the ones there is something to say about.
	var LIST_ALL_UP_TO = 20;
	var EXCEL_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
	var CHECK_METHOD = "cetech_pim.services.product_import.check_sheet";
	var IMPORT_METHOD = "cetech_pim.services.product_import.import_sheet";
	var MENU_LABEL = "Import products from a sheet";
	var EXPORT_METHOD = "cetech_pim.services.product_export.export_sheet";
	var EXPORT_LABEL = "Download products as a sheet";
	var EXAMPLES_LABEL = "Example products";
	var STATUS_METHOD = "cetech_pim.services.examples.example_status";
	var LOAD_METHOD = "cetech_pim.services.examples.load_examples";
	var REMOVE_METHOD = "cetech_pim.services.examples.remove_examples";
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
			confirm: function (message, yes) {
				frappe.confirm(message, yes);
			},
			alert: function (message) {
				frappe.show_alert({ message: message, indicator: "green" });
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
			// An Excel file from the server: its bytes arrive as base64 text.
			downloadFile: function (filename, content) {
				var binary = scope.atob(content);
				var bytes = new Uint8Array(binary.length);
				for (var index = 0; index < binary.length; index++) bytes[index] = binary.charCodeAt(index);
				var address = scope.URL.createObjectURL(new Blob([bytes], { type: EXCEL_TYPE }));
				var link = scope.document.createElement("a");
				link.href = address;
				link.download = filename;
				scope.document.body.appendChild(link);
				link.click();
				scope.document.body.removeChild(link);
				scope.setTimeout(function () {
					scope.URL.revokeObjectURL(address);
				}, 1000);
			},
			// Take the cursor out of the field it stands in, so that its list of choices closes.
			unfocus: function () {
				var active = scope.document.activeElement;
				if (active && typeof active.blur === "function") active.blur();
			},
			later: function (work, wait) {
				return scope.setTimeout(work, wait);
			},
		};
	}

	// How a filled sheet looks: the family's own headings with two made-up lines.
	function exampleTableHtml(template) {
		var rows = template.example_rows || [];
		if (!rows.length) return "";
		// Where the PIM makes Items the made-up lines leave the Item empty, so there is no code to explain.
		var hasCode = rows.some(function (row) {
			return (row || []).indexOf("ITEM-CODE-1") !== -1;
		});
		var html =
			"<p class='small text-muted' style='margin-bottom:4px'>" +
			escapeHtml(
				translate(
					hasCode
						? "A filled sheet looks like this. ITEM-CODE-1 stands for a real Item code."
						: "A filled sheet looks like this."
				)
			) +
			"</p><div style='overflow-x:auto'><table class='table table-bordered small' style='white-space:nowrap'><thead><tr>";
		(template.headings || []).forEach(function (heading) {
			html += "<th>" + escapeHtml(heading) + "</th>";
		});
		html += "</tr></thead><tbody>";
		rows.forEach(function (row) {
			html += "<tr>";
			row.forEach(function (cell) {
				html += "<td>" + escapeHtml(cell) + "</td>";
			});
			html += "</tr>";
		});
		return html + "</tbody></table></div>";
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

	// "1 item", "2 items": the number with the right form of the word.
	function counted(number, one, many) {
		number = number || 0;
		return number + " " + translate(number === 1 ? one : many);
	}

	function summaryText(result) {
		var counts = result.counts || {};
		var saved = !!result.saved;
		var parts = [];
		if (!counts.products) return "";
		parts.push(
			(saved ? translate("Saved") : translate("Ready to import")) +
				": " +
				(counts.products_in_order || 0) +
				" " +
				translate("of") +
				" " +
				counted(counts.products, "product", "products") +
				" (" +
				(counts.new_products || 0) +
				" " +
				translate("new") +
				// Only where the sheet was asked to change products the PIM already has.
				(result.change
					? ", " +
						(counts.changed_products || 0) +
						" " +
						(saved ? translate("changed") : translate("to change"))
					: "") +
				", " +
				counted(counts.items, "item", "items") +
				", " +
				counted(counts.offers, "offer", "offers") +
				")."
		);
		var problems = counts.products_with_problems || 0;
		if (problems === 1) {
			parts.push(
				saved
					? translate("1 product has a problem and was left out. Nothing of it was saved.")
					: translate("1 product has a problem and would be left out.")
			);
		} else if (problems) {
			parts.push(
				problems +
					" " +
					(saved
						? translate("products have problems and were left out. Nothing of them was saved.")
						: translate("products have problems and would be left out."))
			);
		}
		if (!saved) parts.push(translate("Nothing has been saved yet."));
		return parts.join(" ");
	}

	// A product the report has something to say about: left out, or with a remark on it or on a line.
	function hasRemark(product) {
		return (
			!product.ok ||
			!!product.message ||
			(product.lines || []).some(function (line) {
				return !line.ok || line.message;
			})
		);
	}

	function quietText(count, saved) {
		if (count === 1) {
			return saved
				? translate("1 product was saved without a remark and is not listed.")
				: translate("1 product is ready without a remark and is not listed.");
		}
		return (
			count +
			" " +
			(saved
				? translate("products were saved without a remark and are not listed.")
				: translate("products are ready without a remark and are not listed."))
		);
	}

	// What the sheet changes on one product the PIM already has: the new value, and what it was.
	function changesHtml(changes) {
		if (!changes || !changes.length) return "";
		var html = "<ul class='small pim-import-changes' style='padding-left:18px;margin-bottom:0'>";
		changes.forEach(function (change) {
			html +=
				"<li>" +
				escapeHtml(change.label) +
				": " +
				escapeHtml(change.after) +
				" <span class='text-muted'>(" +
				escapeHtml(
					change.before ? translate("was") + " " + change.before : translate("was empty")
				) +
				")</span></li>";
		});
		return html + "</ul>";
	}

	// The same product twice (D73): what one new product of the sheet looks like. A product the PIM
	// has opens in a new tab, so that the report stays where it is; underlined, because a link in a
	// dialog otherwise looks like the words around it.
	function twinHtml(twin) {
		var why = [twin.why, twin.kind].filter(Boolean).join(", ");
		var tail = why ? " (" + escapeHtml(why) + ")" : "";
		if (!twin.product) {
			return escapeHtml(translate("line {0} of this sheet").replace("{0}", twin.line) + ", " + twin.label) + tail;
		}
		return (
			"<a href='/desk/pim-product-model/" +
			encodeURIComponent(twin.product) +
			"' target='_blank' rel='noopener' style='text-decoration:underline'>" +
			escapeHtml([twin.code, twin.label].filter(Boolean).join(", ")) +
			"</a>" +
			escapeHtml(translate(", which the PIM has")) +
			tail
		);
	}

	// Listed for a person to look at. Nothing is left out because of it.
	function twinsHtml(twins) {
		if (!twins || !twins.length) return "";
		var html =
			"<div class='pim-import-twins'><p><b>" +
			escapeHtml(
				twins.length === 1
					? translate("1 new product may be in the PIM already, or twice in this sheet. Look at it before you import.")
					: twins.length +
							" " +
							translate("new products may be in the PIM already, or twice in this sheet. Look at them before you import.")
			) +
			"</b></p><ul class='small' style='padding-left:18px;margin-bottom:4px'>";
		twins.forEach(function (row) {
			html +=
				"<li>" +
				escapeHtml(translate("Line")) +
				" " +
				escapeHtml(row.line) +
				", " +
				escapeHtml(row.product_name) +
				": " +
				escapeHtml(translate("looks like")) +
				" " +
				(row.looks_like || []).map(twinHtml).join("; ") +
				"</li>";
		});
		return (
			html +
			"</ul><p class='small text-muted'>" +
			escapeHtml(
				translate(
					"If it is the same product, write its name in the sheet exactly as it stands here and check again: its lines are then added to that product, and no second one is made. If it is a different product, import as it is. Nothing is left out because of this list."
				)
			) +
			"</p></div>"
		);
	}

	function reportHtml(result) {
		if (!result) return "";
		var html = "";
		(result.problems || []).forEach(function (problem) {
			html += "<p class='text-danger'>" + escapeHtml(problem) + "</p>";
		});
		var summary = summaryText(result);
		if (summary) html += "<p><b>" + escapeHtml(summary) + "</b></p>";
		html += twinsHtml(result.twins);
		var products = result.products || [];
		var brief = products.length > LIST_ALL_UP_TO;
		var listedProducts = products.filter(function (product) {
			return !brief || hasRemark(product);
		});
		var quiet = products.length - listedProducts.length;
		if (quiet) html += "<p class='small text-muted'>" + escapeHtml(quietText(quiet, !!result.saved)) + "</p>";
		listedProducts.forEach(function (product) {
			var title = escapeHtml(product.product_name || product.product_code);
			var state = product.ok
				? "<span class='indicator-pill green'>" +
					escapeHtml(result.saved ? translate("Saved") : translate("Ready")) +
					"</span>"
				: "<span class='indicator-pill red'>" + escapeHtml(translate("Left out")) + "</span>";
			html += "<div style='margin-top:10px'>" + state + " " + title + "</div>";
			if (product.message) {
				html += "<div class='small text-muted'>" + escapeHtml(product.message) + "</div>";
			}
			html += changesHtml(product.changes);
			var listed = (product.lines || []).filter(function (line) {
				// A product refused as a whole says why once: its lines have nothing to add.
				return line.message || (!line.ok && !product.message);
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

	// ---- A long sheet, worked on in the background -----------------------------------------

	function isWorking(state) {
		return !!state && (state.state === "waiting" || state.state === "running");
	}

	function progressHtml(state) {
		var text;
		if (state.state === "waiting") {
			text = translate(
				"This sheet has {0} lines, so the PIM works on it in the background. It has not started yet."
			).replace("{0}", state.lines || 0);
		} else if (!state.total) {
			text = translate(
				"This sheet has {0} lines, so the PIM works on it in the background. It is reading the sheet."
			).replace("{0}", state.lines || 0);
		} else {
			text =
				(state.saved ? translate("Importing in the background") : translate("Checking in the background")) +
				": " +
				(state.done || 0) +
				" " +
				translate("of") +
				" " +
				counted(state.total, "product", "products") +
				" " +
				translate("done") +
				".";
		}
		return (
			"<p><b>" +
			escapeHtml(text) +
			"</b></p><p class='small text-muted'>" +
			escapeHtml(
				translate(
					"You can close this window. The work goes on, and its report is shown here the next time you open the import."
				)
			) +
			"</p>"
		);
	}

	function canImport(services) {
		return NEEDED.every(function (doctype) {
			return services.canCreate(doctype);
		});
	}

	function open(listview, services) {
		var template = null;
		var working = false;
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
				{
					fieldname: "change",
					fieldtype: "Check",
					label: translate("Also change products that are already in the PIM"),
					description: translate(
						"Without this tick a product the PIM already has is left as it is, and the sheet only adds items to it. With it, Brand, Manufacturer model, Category, Title, Short description and the specifications are taken from the sheet wherever their cell is filled. An empty cell changes nothing. Check the sheet first: the check lists every change."
					),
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
							"</button> <button type='button' class='btn btn-default btn-sm pim-import-example'>" +
							escapeHtml(translate("Download a filled example")) +
							"</button></p>" +
							exampleTableHtml(template) +
							notesHtml(template)
					);
					var wrapper = dialog.fields_dict.how.$wrapper;
					if (wrapper && typeof wrapper.find === "function") {
						wrapper.find(".pim-import-download").on("click", function () {
							saveSheet(template.product_family, 0);
						});
						wrapper.find(".pim-import-example").on("click", function () {
							saveSheet(template.product_family, 1);
						});
					}
				},
			});
		}

		// The sheet for a family is an Excel file made by the server, every cell as text.
		function saveSheet(family, example) {
			services.call({
				method: TEMPLATE_FILE_METHOD,
				args: { product_family: family, example: example },
				callback: function (response) {
					var file = response && response.message;
					if (file && file.content) services.downloadFile(file.filename, file.content);
				},
			});
		}

		// `source` is the sheet a long check was made of; without it the dialog's own sheet is used.
		function run(method, source) {
			if (working) {
				services.message(
					translate("A long sheet of yours is still being worked on. Wait until it has finished.")
				);
				return;
			}
			var sheet = source;
			if (!sheet) {
				var values = dialog.get_values();
				if (!values) return;
				if (!values.sheet) {
					services.message(translate("Upload the filled sheet first."));
					return;
				}
				sheet = { product_family: values.product_family, file_url: values.sheet, change: !!values.change };
			}
			var args = { product_family: sheet.product_family, file_url: sheet.file_url };
			// The import of a checked sheet is asked for with the same choice as its check.
			if (sheet.change) args.change = 1;
			services.call({
				method: method,
				args: args,
				freeze: true,
				freeze_message: method === IMPORT_METHOD ? translate("Importing") : translate("Checking"),
				callback: function (response) {
					var result = response && response.message;
					if (!result) return;
					// A long sheet answers with where it stands, not with its report.
					if (result.job) follow(result, "");
					else show(result, sheet, "");
				},
			});
		}

		function show(result, sheet, note) {
			setHtml("report", (note ? "<p class='text-muted'>" + escapeHtml(note) + "</p>" : "") + reportHtml(result));
			var ready = !result.saved && (result.counts || {}).products_in_order > 0;
			if (ready && typeof dialog.set_secondary_action === "function") {
				dialog.set_secondary_action(function () {
					run(IMPORT_METHOD, sheet);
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
		}

		// Show where a long sheet stands and ask again in a moment, until it is finished.
		function follow(state, note) {
			if (!state || !state.job) {
				working = false;
				return;
			}
			if (isWorking(state)) {
				working = true;
				clearSecondary();
				setHtml("report", progressHtml(state));
				services.later(function () {
					// A closed window stops asking. The work itself goes on.
					if (dialog.display === false) return;
					services.call({
						method: STATE_METHOD,
						args: { job: state.job },
						callback: function (response) {
							follow(response && response.message, note);
						},
					});
				}, FOLLOW_EVERY);
				return;
			}
			working = false;
			if (state.state === "failed") {
				clearSecondary();
				setHtml("report", "<p class='text-danger'>" + escapeHtml(state.message) + "</p>");
				return;
			}
			if (state.result) {
				show(
					state.result,
					{ product_family: state.product_family, file_url: state.file_url, change: !!state.change },
					note
				);
				// On opening, the cursor stands in the family box and its list would cover the report.
				if (note && typeof services.unfocus === "function") services.unfocus();
			}
		}

		function clearSecondary() {
			if (dialog.get_secondary_btn) dialog.get_secondary_btn().addClass("hide");
		}

		dialog.show();
		// A long sheet started earlier: still being worked on, or finished while the window was closed.
		services.call({
			method: STATE_METHOD,
			args: {},
			callback: function (response) {
				follow(response && response.message, translate("This is the report of the long sheet you started earlier."));
			},
		});
		return dialog;
	}

	// ---- Download products as a sheet ----------------------------------------------------

	function exportSummary(result) {
		var counts = (result && result.counts) || {};
		if (!counts.products) {
			return translate("This family has no products yet, so there is nothing to download.");
		}
		var text =
			counted(counts.products, "product", "products") +
			", " +
			counted(counts.items, "item", "items") +
			", " +
			counted(counts.lines, "line", "lines") +
			" " +
			translate("downloaded") +
			".";
		if (result.max_lines && counts.lines > result.max_lines) {
			text +=
				" " +
				translate(
					"An import takes at most {0} lines in one sheet. To bring lines back in, copy them into smaller sheets, each with the headings."
				).replace("{0}", result.max_lines);
		}
		return text;
	}

	function openExport(listview, services) {
		var dialog = services.dialog({
			title: translate(EXPORT_LABEL),
			fields: [
				{
					fieldname: "product_family",
					fieldtype: "Link",
					options: "PIM Product Family",
					label: translate("Product Family"),
					reqd: 1,
					description: translate(
						"One sheet holds the products of one family, one line for each way an item is sold. It has the headings of the import sheet, so lines can be added to it and brought back in. Products, items and offers that are switched off are left out. The sheet is an Excel file."
					),
				},
				{ fieldname: "report", fieldtype: "HTML" },
			],
			primary_action_label: translate("Download"),
			primary_action: function (values) {
				if (!values || !values.product_family) return;
				services.call({
					method: EXPORT_METHOD,
					args: { product_family: values.product_family },
					freeze: true,
					freeze_message: translate("Reading the products"),
					callback: function (response) {
						var result = response && response.message;
						if (!result) return;
						if (result.content) services.downloadFile(result.filename, result.content);
						var field = dialog.fields_dict && dialog.fields_dict.report;
						if (field && field.$wrapper && typeof field.$wrapper.html === "function") {
							field.$wrapper.html("<p>" + escapeHtml(exportSummary(result)) + "</p>");
						}
					},
				});
			},
		});
		dialog.show();
		return dialog;
	}

	// ---- Example products (PIM Manager) ----------------------------------------------------

	function examplesHtml(status) {
		var html = "";
		if (status.loaded) {
			html +=
				"<p><b>" +
				escapeHtml(translate("The example products are loaded.")) +
				"</b> " +
				escapeHtml(
					translate(
						"They are drafts with codes from PIM-990001 up, so real codes are not touched. Open them from the list, try any step, and remove them when you are done."
					)
				) +
				"</p><ul class='small' style='padding-left:18px'>";
			(status.product_names || status.products || []).forEach(function (product) {
				html += "<li>" + escapeHtml(product) + "</li>";
			});
			html +=
				"</ul><p class='small text-muted'>" +
				escapeHtml(
					translate(
						"Removing deletes the example products and everything made from them (listings, plans). The four example Items stay in ERPNext."
					)
				) +
				"</p><p><button type='button' class='btn btn-danger btn-sm pim-examples-remove'>" +
				escapeHtml(translate("Remove example products")) +
				"</button></p>";
			return html;
		}
		html +=
			"<p>" +
			escapeHtml(
				translate(
					"Two small products with a family, items, offers, text and a picture, for showing or trying the PIM. They can be removed again with one click."
				)
			) +
			"</p>";
		if ((status.missing_items || []).length) {
			html +=
				"<p class='text-danger'>" +
				escapeHtml(translate("First, these example Items have to be in ERPNext:")) +
				" " +
				escapeHtml(status.missing_items.join(", ")) +
				"</p><p class='small'>" +
				escapeHtml(
					translate(
						"The PIM does not create Items. Download the file and give it to whoever looks after ERPNext: Data Import, Item, Insert New Records. It is done once."
					)
				) +
				"</p><p><button type='button' class='btn btn-default btn-sm pim-examples-items'>" +
				escapeHtml(translate("Download the example Items file")) +
				"</button></p>";
			return html;
		}
		return (
			html +
			"<p><button type='button' class='btn btn-primary btn-sm pim-examples-load'>" +
			escapeHtml(translate("Load example products")) +
			"</button></p>"
		);
	}

	function openExamples(listview, services) {
		var dialog = services.dialog({
			title: translate(EXAMPLES_LABEL),
			fields: [{ fieldname: "body", fieldtype: "HTML" }],
		});

		function show(status) {
			var wrapper = dialog.fields_dict.body.$wrapper;
			wrapper.html(examplesHtml(status));
			if (typeof wrapper.find !== "function") return;
			wrapper.find(".pim-examples-items").on("click", function () {
				services.download(status.items_filename, status.items_csv);
			});
			wrapper.find(".pim-examples-load").on("click", function () {
				change(LOAD_METHOD, "Example products loaded", function (message) {
					return message;
				});
			});
			wrapper.find(".pim-examples-remove").on("click", function () {
				services.confirm(
					translate("Remove the example products and everything made from them?"),
					function () {
						change(REMOVE_METHOD, "Example products removed", function (message) {
							return message.status;
						});
					}
				);
			});
		}

		function change(method, done, statusOf) {
			services.call({
				method: method,
				freeze: true,
				callback: function (response) {
					if (!response || !response.message) return;
					services.alert(translate(done));
					show(statusOf(response.message));
					if (listview && typeof listview.refresh === "function") listview.refresh();
				},
			});
		}

		services.call({
			method: STATUS_METHOD,
			callback: function (response) {
				if (response && response.message) show(response.message);
			},
		});
		dialog.show();
		return dialog;
	}

	function mount(listview, services) {
		services = services || desk(root);
		if (!listview || !listview.page || typeof listview.page.add_menu_item !== "function") return false;
		var mounted = false;
		if (canImport(services)) {
			listview.page.add_menu_item(translate(MENU_LABEL), function () {
				open(listview, services);
			});
			mounted = true;
		}
		// Whoever sees the list may read products, and so may download them.
		listview.page.add_menu_item(translate(EXPORT_LABEL), function () {
			openExport(listview, services);
		});
		mounted = true;
		// Whoever may create a family is a PIM Manager; the server checks the role again.
		if (services.canCreate("PIM Product Family")) {
			listview.page.add_menu_item(translate(EXAMPLES_LABEL), function () {
				openExamples(listview, services);
			});
			mounted = true;
		}
		return mounted;
	}

	return {
		templateMethod: TEMPLATE_METHOD,
		templateFileMethod: TEMPLATE_FILE_METHOD,
		stateMethod: STATE_METHOD,
		progressHtml: progressHtml,
		changesHtml: changesHtml,
		twinsHtml: twinsHtml,
		checkMethod: CHECK_METHOD,
		importMethod: IMPORT_METHOD,
		menuLabel: MENU_LABEL,
		examplesLabel: EXAMPLES_LABEL,
		exportMethod: EXPORT_METHOD,
		exportLabel: EXPORT_LABEL,
		exportSummary: exportSummary,
		openExport: openExport,
		statusMethod: STATUS_METHOD,
		loadMethod: LOAD_METHOD,
		removeMethod: REMOVE_METHOD,
		exampleTableHtml: exampleTableHtml,
		examplesHtml: examplesHtml,
		openExamples: openExamples,
		notesHtml: notesHtml,
		summaryText: summaryText,
		counted: counted,
		reportHtml: reportHtml,
		canImport: canImport,
		open: open,
		mount: mount,
		desk: desk,
	};
});
