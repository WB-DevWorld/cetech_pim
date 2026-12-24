// Open quality findings for a saved product.
// The reader does not recalculate quality. This script does not save the form.

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) {
		module.exports = api;
	}
	if (root.frappe && root.frappe.ui && root.frappe.ui.form) {
		root.frappe.ui.form.on("PIM Product Model", {
			refresh: function (frm) {
				api.mount(frm);
			},
		});
	}
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	var METHOD = "cetech_pim.services.quality_findings.get_open_product_findings";
	var REPORT = "PIM Quality Issue Detail";
	var DESTINATIONS = {
		"PIM Localized Content": ["product_model", "locale"],
		"PIM Product Media": ["product_model", "media_role"],
		"PIM Media Asset": [],
		"PIM Media Role": [],
		"PIM SKU": ["product_model", "sku"],
		"PIM Sellable Offer": ["sku"],
		"PIM Category": [],
		"PIM Application": [],
	};

	function translate(text) {
		return typeof root.__ === "function" ? root.__(text) : text;
	}

	function escapeHtml(value) {
		return String(value == null ? "" : value)
			.replace(/&/g, "&amp;")
			.replace(/</g, "&lt;")
			.replace(/>/g, "&gt;")
			.replace(/"/g, "&quot;")
			.replace(/'/g, "&#39;");
	}

	function safeName(value) {
		if (typeof value !== "string") {
			return "";
		}
		var text = value.trim();
		if (!text || text.length > 140 || /[\u0000-\u001f<>"'\\]/.test(text)) {
			return "";
		}
		return text;
	}

	function safeLocale(value) {
		return typeof value === "string" && /^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8})?$/.test(value) ? value : "";
	}

	function safeRole(value) {
		return typeof value === "string" && /^[a-z0-9_]{1,64}$/.test(value) ? value : "";
	}

	function cleanMap(values, allowed) {
		var cleaned = {};
		if (!values || !allowed) {
			return cleaned;
		}
		allowed.forEach(function (key) {
			var value = values[key];
			if (key === "locale") {
				value = safeLocale(value);
			} else if (key === "media_role") {
				value = safeRole(value);
			} else {
				value = safeName(value);
			}
			if (value) {
				cleaned[key] = value;
			}
		});
		return cleaned;
	}

	function saved(frm) {
		if (!frm || !frm.doc || !frm.doc.name) {
			return false;
		}
		if (typeof frm.is_new === "function" && frm.is_new()) {
			return false;
		}
		if (frm.doc.__islocal) {
			return false;
		}
		return true;
	}

	function renderFindings(payload) {
		var findings = payload && Array.isArray(payload.findings) ? payload.findings : [];
		var parts = [
			'<div class="pim-quality-findings" role="region" aria-label="' +
				escapeHtml(translate("Open quality findings")) +
				'">',
		];
		if (!findings.length) {
			parts.push("<p>" + escapeHtml(translate("No open quality findings for this product.")) + "</p>");
		} else {
			parts.push("<ul>");
			findings.forEach(function (finding, index) {
				parts.push("<li><strong>" + escapeHtml(finding.severity || "") + ".</strong> ");
				var message = String(finding.message || "").trim();
				parts.push(escapeHtml(message && !/[.!?]$/.test(message) ? message + "." : message));
				if (finding.blocks_readiness) {
					parts.push(escapeHtml(translate(" Needed before checking.")));
				}
				var destination = finding.destination || {};
				if (destination.kind && destination.kind !== "here" && destination.label) {
					parts.push(
						' <button type="button" class="btn btn-link pim-quality-go" style="min-height:24px;min-width:24px" data-index="' +
							String(index) +
							'">' +
							escapeHtml(destination.label) +
							"</button>"
					);
				} else if (destination.label) {
					parts.push(" <span>" + escapeHtml(destination.label) + "</span>");
				}
				parts.push("</li>");
			});
			parts.push("</ul>");
		}
		if (payload && payload.truncated) {
			parts.push(
				'<p><button type="button" class="btn btn-link pim-quality-report" style="min-height:24px;min-width:24px">' +
					escapeHtml(translate("Additional open findings exist. Open the finding list.")) +
					"</button></p>"
			);
		} else if (findings.length) {
			parts.push(
				'<p><button type="button" class="btn btn-link pim-quality-report" style="min-height:24px;min-width:24px">' +
					escapeHtml(translate("Open the finding list")) +
					"</button></p>"
			);
		}
		parts.push("</div>");
		return parts.join("");
	}

	function openDestination(destination, services, productName) {
		if (!destination || !services || destination.kind === "here") {
			return false;
		}
		if (destination.kind === "report") {
			return openReport(services, productName);
		}
		var allowed = DESTINATIONS[destination.doctype];
		if (!allowed) {
			return false;
		}
		if (destination.kind === "form") {
			var name = safeName(destination.name);
			if (!name || typeof services.route !== "function") {
				return false;
			}
			services.route("Form", destination.doctype, name);
			return true;
		}
		if (destination.kind === "list") {
			if (typeof services.routeOptions === "function") {
				services.routeOptions(cleanMap(destination.filters, allowed));
			}
			services.route("List", destination.doctype);
			return true;
		}
		if (destination.kind === "new") {
			if (typeof services.newDoc !== "function") {
				return false;
			}
			services.newDoc(destination.doctype, cleanMap(destination.defaults, allowed));
			return true;
		}
		return false;
	}

	function openReport(services, productName) {
		var name = safeName(productName);
		if (!name || typeof services.route !== "function") {
			return false;
		}
		if (typeof services.routeOptions === "function") {
			services.routeOptions({
				entity_doctype: "PIM Product Model",
				entity_name: name,
				status: "Open",
			});
		}
		services.route("query-report", REPORT);
		return true;
	}

	function bind(frm, services) {
		var field = frm.get_field && frm.get_field("open_quality_findings");
		if (!field || !field.$wrapper || typeof field.$wrapper.on !== "function") {
			return;
		}
		if (typeof field.$wrapper.off === "function") {
			field.$wrapper.off("click.pimQuality");
		}
		field.$wrapper.on("click.pimQuality", ".pim-quality-go, .pim-quality-report", function (event) {
			if (event && typeof event.preventDefault === "function") {
				event.preventDefault();
			}
			if (this.classList && this.classList.contains("pim-quality-report")) {
				openReport(services, frm.doc && frm.doc.name);
				return;
			}
			var index = Number(this.getAttribute("data-index"));
			var findings = (frm._pimQualityPayload && frm._pimQualityPayload.findings) || [];
			var finding = findings[index];
			openDestination(finding && finding.destination, services, frm.doc && frm.doc.name);
		});
	}

	function paint(frm, payload, services) {
		if (!frm || typeof frm.set_df_property !== "function") {
			return;
		}
		frm._pimQualityPayload = payload || { findings: [] };
		var html;
		if (payload && payload.unsaved) {
			html =
				"<p>" +
				escapeHtml(translate("Save this product before open quality findings can be shown.")) +
				"</p>";
		} else if (payload && payload.unavailable) {
			html = "<p>" + escapeHtml(translate("Open quality findings could not be loaded.")) + "</p>";
		} else {
			html = renderFindings(frm._pimQualityPayload);
			if (saved(frm) && typeof frm.is_dirty === "function" && frm.is_dirty()) {
				html = "<p>" + escapeHtml(translate("These findings are from the last save.")) + "</p>" + html;
			}
		}
		frm.set_df_property("open_quality_findings", "options", html);
		bind(frm, services);
	}

	function deskServices() {
		return {
			call: root.frappe.call,
			route: root.frappe.set_route,
			routeOptions: function (options) {
				root.frappe.route_options = options;
			},
			newDoc: function (doctype, defaults) {
				return root.frappe.new_doc(doctype, defaults);
			},
		};
	}

	function mount(frm, services) {
		services = services || deskServices();
		frm._pimQualityGeneration = (frm._pimQualityGeneration || 0) + 1;
		if (!saved(frm)) {
			paint(frm, { findings: [], unsaved: true }, services);
			return;
		}
		var generation = frm._pimQualityGeneration;
		var productName = frm.doc.name;
		services.call({
			method: METHOD,
			type: "GET",
			args: { product_model: productName },
			callback: function (response) {
				if (generation !== frm._pimQualityGeneration) {
					return;
				}
				if (!frm.doc || frm.doc.name !== productName) {
					return;
				}
				var message = response && response.message;
				if (!message || !Array.isArray(message.findings)) {
					paint(frm, { findings: [], unavailable: true }, services);
					return;
				}
				paint(frm, message, services);
			},
			error: function () {
				if (generation !== frm._pimQualityGeneration) {
					return;
				}
				paint(frm, { findings: [], unavailable: true }, services);
			},
		});
	}

	return {
		method: METHOD,
		escapeHtml: escapeHtml,
		renderFindings: renderFindings,
		openDestination: openDestination,
		openReport: openReport,
		mount: mount,
		paint: paint,
	};
});
