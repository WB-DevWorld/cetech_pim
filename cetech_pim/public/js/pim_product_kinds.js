// Product Families list: "Ready-made kinds of product" (D52).
//
// One dialog. Search a kind, look at what staff would be asked for, press Add. Nothing is saved
// before Add. The server decides everything (cetech_pim.services.product_kinds) and checks the
// role again; this file only shows it.

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) {
		module.exports = api;
	}
	root.pimProductKinds = api;
	if (root.frappe) {
		root.frappe.listview_settings = root.frappe.listview_settings || {};
		var settings = root.frappe.listview_settings[api.doctype] || {};
		var before = settings.onload;
		settings.onload = function (listview) {
			if (typeof before === "function") before.call(this, listview);
			api.mount(listview);
		};
		root.frappe.listview_settings[api.doctype] = settings;
	}
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	var DOCTYPE = "PIM Product Family";
	var BUTTON = "Ready-made kinds";
	var METHODS = "cetech_pim.services.product_kinds.";
	var SEARCH_WAIT = 300;

	function translate(text, args) {
		if (typeof root.__ === "function") return root.__(text, args);
		return String(text).replace(/\{(\d+)\}/g, function (all, index) {
			return args && args[index] !== undefined ? args[index] : all;
		});
	}

	function escapeHtml(value) {
		return String(value === undefined || value === null ? "" : value)
			.replace(/&/g, "&amp;")
			.replace(/</g, "&lt;")
			.replace(/>/g, "&gt;")
			.replace(/"/g, "&quot;")
			.replace(/'/g, "&#39;");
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
			alert: function (message) {
				frappe.show_alert({ message: message, indicator: "green" });
			},
			open: function (name) {
				frappe.set_route("Form", DOCTYPE, name);
			},
		};
	}

	function listHtml(kinds) {
		if (!kinds.length) {
			return (
				"<p class='text-muted'>" +
				escapeHtml(translate("Nothing fits these words. Try one word, such as shoes, pump or paint.")) +
				"</p>"
			);
		}
		return (
			"<div style='max-height:45vh;overflow:auto'>" +
			kinds
				.map(function (kind) {
					return (
						"<button type='button' class='btn btn-default btn-block text-left pim-kind' data-kind='" +
						escapeHtml(kind.code) +
						"'>" +
						escapeHtml(kind.name) +
						(kind.added
							? " <span class='text-muted small'>" + escapeHtml(translate("Here already")) + "</span>"
							: "") +
						"</button>"
					);
				})
				.join("") +
			"</div>"
		);
	}

	function detailsHtml(title, rows) {
		if (!rows.length) return "";
		return (
			"<h6 style='margin-top:12px'>" +
			escapeHtml(title) +
			"</h6><ul class='small' style='padding-left:18px'>" +
			rows
				.map(function (row) {
					return (
						"<li><b>" +
						escapeHtml(row.label) +
						"</b> <span class='text-muted'>" +
						escapeHtml(row.help) +
						(row.stays_text
							? " " + escapeHtml(translate("Is here already as a text, and stays a text: staff type it."))
							: "") +
						(row.adds && row.adds.length
							? " " + escapeHtml(translate("Is here already; this adds: {0}.", [row.adds.join(", ")]))
							: "") +
						"</span></li>"
					);
				})
				.join("") +
			"</ul>"
		);
	}

	function previewHtml(kind) {
		var needed = [];
		var versions = [];
		var good = [];
		(kind.details || []).forEach(function (row) {
			(row.variant_dimension ? versions : row.required ? needed : good).push(row);
		});
		var html =
			"<p><button type='button' class='btn btn-default btn-xs pim-kind-back'>" +
			escapeHtml(translate("Back to the list")) +
			"</button></p><h5>" +
			escapeHtml(kind.name) +
			"</h5>";
		if (kind.note) html += "<p>" + escapeHtml(kind.note) + "</p>";
		html += detailsHtml(translate("Must be filled in"), needed);
		html += detailsHtml(translate("Versions can differ by"), versions);
		html += detailsHtml(translate("Good to have"), good);
		if ((kind.photos || []).length) {
			html +=
				"<p class='small'>" +
				escapeHtml(translate("Also photograph: {0}.", [kind.photos.join("; ")])) +
				"</p>";
		}
		if ((kind.left_out || []).length) {
			html +=
				"<p class='small text-danger'>" +
				escapeHtml(translate("Left out, because they are set up differently here:")) +
				" " +
				kind.left_out
					.map(function (row) {
						return escapeHtml(row.label) + " (" + escapeHtml(row.reason) + ")";
					})
					.join(" ") +
				"</p>";
		}
		if ((kind.missing_units || []).length) {
			html +=
				"<p class='small text-danger'>" +
				escapeHtml(
					translate("These units are not in ERPNext, so staff cannot choose them: {0}.", [
						kind.missing_units.join(", "),
					])
				) +
				"</p>";
		}
		if (kind.added) {
			return (
				html +
				"<p>" +
				escapeHtml(translate("This kind is here already.")) +
				" <button type='button' class='btn btn-default btn-sm pim-kind-open'>" +
				escapeHtml(translate("Open it")) +
				"</button></p>"
			);
		}
		if (kind.can_be_used) {
			html +=
				"<p><label><input type='checkbox' class='pim-kind-used'" +
				(kind.used ? " checked" : "") +
				"> " +
				escapeHtml(translate("We also sell these used or refurbished")) +
				"</label><br><span class='small text-muted'>" +
				escapeHtml(translate("Staff then also say the condition, the marks and the faults.")) +
				"</span></p>";
		}
		return (
			html +
			"<p><button type='button' class='btn btn-primary btn-sm pim-kind-add'>" +
			escapeHtml(translate("Add this kind")) +
			"</button><br><span class='small text-muted'>" +
			escapeHtml(translate("You can change everything afterwards. No product changes.")) +
			"</span></p>"
		);
	}

	function open(listview, services) {
		var timer = null;
		var latest = 0;
		var words = "";
		var dialog = services.dialog({
			title: translate("Ready-made kinds of product"),
			fields: [
				{
					fieldname: "words",
					fieldtype: "Data",
					label: translate("What do you sell?"),
					description: translate("Such as drill, rice, wig or phone. Leave it empty to see every kind."),
				},
				{ fieldname: "body", fieldtype: "HTML" },
			],
		});
		var body = dialog.fields_dict.body.$wrapper;

		// Only the newest answer is shown: an older one may arrive after it.
		function ask(method, args, show) {
			var asked = ++latest;
			services.call({
				method: METHODS + method,
				args: args,
				callback: function (response) {
					if (asked === latest && response && response.message) show(response.message);
				},
			});
		}

		function search() {
			ask("search_kinds", { text: words }, function (kinds) {
				body.html(listHtml(kinds));
				body.find(".pim-kind").on("click", function () {
					preview(this.getAttribute("data-kind"), false);
				});
			});
		}

		function preview(code, used) {
			ask("preview_kind", { kind: code, used: used ? 1 : 0 }, function (kind) {
				kind.used = used;
				body.html(previewHtml(kind));
				body.find(".pim-kind-back").on("click", search);
				body.find(".pim-kind-used").on("change", function () {
					preview(code, this.checked);
				});
				body.find(".pim-kind-open").on("click", function () {
					dialog.hide();
					services.open(code);
				});
				body.find(".pim-kind-add").on("click", function () {
					add(code, used);
				});
			});
		}

		function add(code, used) {
			services.call({
				method: METHODS + "add_kind",
				args: { kind: code, used: used ? 1 : 0 },
				type: "POST",
				freeze: true,
				callback: function (response) {
					if (!response || !response.message) return;
					services.alert(translate("{0} added.", [escapeHtml(response.message.name)]));
					if (listview && typeof listview.refresh === "function") listview.refresh();
					dialog.hide();
					services.open(response.message.family);
				},
			});
		}

		dialog.fields_dict.words.$input.on("input", function () {
			words = this.value;
			root.clearTimeout(timer);
			timer = root.setTimeout(search, SEARCH_WAIT);
		});
		search();
		dialog.show();
		return dialog;
	}

	function mount(listview, services) {
		services = services || desk(root);
		if (!listview || !listview.page || typeof listview.page.add_inner_button !== "function") return false;
		// Whoever may create a family is a PIM Manager; the server checks the role again.
		if (!services.canCreate(DOCTYPE)) return false;
		listview.page.add_inner_button(translate(BUTTON), function () {
			open(listview, services);
		});
		return true;
	}

	return {
		doctype: DOCTYPE,
		button: BUTTON,
		listHtml: listHtml,
		previewHtml: previewHtml,
		open: open,
		mount: mount,
	};
});
