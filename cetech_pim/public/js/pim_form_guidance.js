// Read-only guidance for product specifications, review actions, and listing status.
// This script does not save, does not add attribute rows, and does not set field values.

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) {
		module.exports = api;
	}
	root.pimFormGuidance = api;
	if (root.frappe && root.frappe.ui && root.frappe.ui.form) {
		root.frappe.ui.form.on("PIM Product Model", {
			refresh: function (frm) {
				api.scheduleProduct(frm);
			},
			product_family: function (frm) {
				api.scheduleProduct(frm);
			},
		});
		var childEvents = {
			attribute_values_add: function (frm) {
				api.scheduleProduct(frm);
			},
			attribute_values_remove: function (frm) {
				api.scheduleProduct(frm);
			},
		};
		api.valueEventFields.forEach(function (fieldname) {
			childEvents[fieldname] = function (frm) {
				api.scheduleProduct(frm);
			};
		});
		root.frappe.ui.form.on("PIM Product Attribute Value", childEvents);
		root.frappe.ui.form.on("PIM Listing", {
			refresh: function (frm) {
				api.attachListing(frm);
			},
		});
	}
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	var SPEC_METHOD = "cetech_pim.services.form_guidance.read_specification_guidance";
	var REVIEW_METHOD = "cetech_pim.services.form_guidance.read_review_guidance";
	var LISTING_METHOD = "cetech_pim.services.form_guidance.read_listing_status";
	var ATTRIBUTE_QUERY = "cetech_pim.services.form_guidance.family_attribute_query";
	var DEBOUNCE_MS = 200;
	var SPEC_FAILED =
		"Specification guidance could not be loaded. Values already on the form stay here. This does not say that every required specification is answered.";
	var SPEC_PARTIAL =
		"Some specification definitions could not be read. This does not say that every required specification was assessed.";
	var REVIEW_FAILED =
		"Review guidance could not be loaded. Values already on the form stay here.";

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

	function valueRows(doc) {
		return (doc.attribute_values || []).map(function (row) {
			return {
				attribute: row.attribute,
				value_text: row.value_text,
				value_long_text: row.value_long_text,
				value_integer: row.value_integer,
				value_decimal: row.value_decimal,
				value_boolean: row.value_boolean,
				value_date: row.value_date,
				value_option: row.value_option,
				measurement_value: row.measurement_value,
				measurement_uom: row.measurement_uom,
				value_link_name: row.value_link_name,
				value_url: row.value_url,
			};
		});
	}

	function renderLines(lines) {
		return (lines || [])
			.map(function (line) {
				return "<p>" + escapeHtml(translate(line)) + "</p>";
			})
			.join("");
	}

	function failed(text) {
		return "<p>" + escapeHtml(translate(text)) + "</p>";
	}

	function renderMissing(message) {
		var missing = message && message.missing;
		if (!Array.isArray(missing)) {
			return failed(SPEC_FAILED);
		}
		var parts = [
			"<p>" +
				escapeHtml(
					translate(
						"Changing the family does not remove specification rows already on this product. A new row can only use an enabled attribute from the selected family. Saving still rejects an attribute the family does not include."
					)
				) +
				"</p>",
		];
		var partial = message.assessed === false;
		if (!missing.length && !partial) {
			parts.push(
				"<p>" +
					escapeHtml(
						translate(
							"No required family specification is unanswered. That is not the same as catalogue readiness or editorial approval."
						)
					) +
					"</p>"
			);
		} else if (missing.length) {
			parts.push("<p>" + escapeHtml(translate("Required specifications still unanswered:")) + "</p><ul>");
			missing.forEach(function (row) {
				var label = row.attribute_name || row.attribute;
				var extra = row.enabled ? row.data_type : row.data_type + ", disabled";
				parts.push("<li>" + escapeHtml(label + " (" + extra + ")") + "</li>");
			});
			parts.push("</ul>");
		}
		if (partial) {
			parts.push("<p>" + escapeHtml(translate(SPEC_PARTIAL)) + "</p>");
		}
		if (message && message.reason) {
			parts.push("<p>" + escapeHtml(translate(message.reason)) + "</p>");
		}
		return parts.join("");
	}

	function desk() {
		return {
			call: function (options) {
				return root.frappe.call(options);
			},
		};
	}

	function productContext(frm) {
		return JSON.stringify({
			name: (frm.doc && frm.doc.name) || "",
			family: (frm.doc && frm.doc.product_family) || "",
			state: (frm.doc && frm.doc.editorial_state) || "Draft",
			rows: valueRows(frm.doc || {}),
		});
	}

	function current(frm, token, context) {
		return frm._pimGuidanceToken === token && productContext(frm) === context;
	}

	function chooseFamily() {
		return renderLines([
			"Choose a product family to see which specifications it requires.",
			"Rows already entered stay on the form when the family changes.",
		]);
	}

	function showPending(frm) {
		if (!frm.doc || !frm.doc.product_family) {
			frm.set_intro(chooseFamily());
			return;
		}
		frm.set_intro(
			renderLines([
				"Checking specifications for the family and values currently on this form.",
			])
		);
	}

	function reviewArgs(frm, kind) {
		var args = {
			editorial_state: (frm.doc && frm.doc.editorial_state) || "Draft",
			record_kind: kind,
			is_new: frm.is_new && frm.is_new() ? 1 : 0,
		};
		var dirty = frm.is_dirty && frm.is_dirty();
		if (frm.doc && frm.doc.name && !args.is_new && !dirty) {
			args.name = frm.doc.name;
		}
		return args;
	}

	function scheduleProduct(frm) {
		var token = (frm._pimGuidanceToken || 0) + 1;
		frm._pimGuidanceToken = token;
		var context = productContext(frm);
		if (frm._pimGuidanceTimer) {
			root.clearTimeout(frm._pimGuidanceTimer);
		}
		showPending(frm);
		frm._pimGuidanceTimer = root.setTimeout(function () {
			frm._pimGuidanceTimer = null;
			attachProduct(frm, null, context, token);
		}, DEBOUNCE_MS);
		return token;
	}

	function attachProduct(frm, services, expectedContext, token) {
		services = services || desk();
		var context = expectedContext || productContext(frm);
		if (token == null) {
			token = (frm._pimGuidanceToken || 0) + 1;
			frm._pimGuidanceToken = token;
		}
		if (!current(frm, token, context)) {
			return;
		}
		frm.set_df_property(
			"product_model_code",
			"description",
			translate(
				"Stable lowercase identifier such as gsb_18v_50. This code is the record name. One Save writes this product only."
			)
		);
		frm.set_df_property(
			"lifecycle_status",
			"description",
			translate(
				"Catalogue life: Draft, Active, Discontinued, or Archived. This is not the editorial review state."
			)
		);
		frm.set_query("attribute", "attribute_values", function (doc) {
			return {
				query: ATTRIBUTE_QUERY,
				filters: { product_family: doc.product_family || "" },
			};
		});
		frm.set_query("value_option", "attribute_values", function (doc, cdt, cdn) {
			var row = root.locals && root.locals[cdt] ? root.locals[cdt][cdn] : null;
			var attribute = row && row.attribute ? row.attribute : "";
			return { filters: { attribute: attribute, enabled: 1 } };
		});
		if (!frm.doc.product_family) {
			frm.set_intro(chooseFamily());
			return;
		}
		services.call({
			method: SPEC_METHOD,
			args: {
				product_family: frm.doc.product_family,
				value_rows: JSON.stringify(valueRows(frm.doc)),
			},
			callback: function (response) {
				if (!current(frm, token, context)) {
					return;
				}
				var message = response && response.message;
				if (!message || !Array.isArray(message.missing)) {
					frm.set_intro(failed(SPEC_FAILED));
					return;
				}
				var spec = renderMissing(message);
				services.call({
					method: REVIEW_METHOD,
					args: reviewArgs(frm, "product"),
					callback: function (review) {
						if (!current(frm, token, context)) {
							return;
						}
						var lines = review && review.message && review.message.lines;
						if (!Array.isArray(lines)) {
							frm.set_intro(spec + failed(REVIEW_FAILED));
							return;
						}
						frm.set_intro(spec + renderLines(lines));
					},
					error: function () {
						if (!current(frm, token, context)) {
							return;
						}
						frm.set_intro(spec + failed(REVIEW_FAILED));
					},
				});
			},
			error: function () {
				if (!current(frm, token, context)) {
					return;
				}
				frm.set_intro(failed(SPEC_FAILED));
			},
		});
	}

	function attachListing(frm, services) {
		services = services || desk();
		frm.set_df_property(
			"locale",
			"description",
			translate(
				"Content locale for this listing. It is not the Desk language, not the audience, and not the sales surface."
			)
		);
		frm.set_df_property(
			"approval_current",
			"description",
			translate(
				"Whether this listing's own approval still matches its revision and listing checks. It does not speak for the product."
			)
		);
		var token = (frm._pimListingGuidanceToken || 0) + 1;
		frm._pimListingGuidanceToken = token;
		var context = JSON.stringify({
			name: (frm.doc && frm.doc.name) || "",
			state: (frm.doc && frm.doc.editorial_state) || "Draft",
			local: frm.is_new && frm.is_new() ? 1 : 0,
		});
		services.call({
			method: REVIEW_METHOD,
			args: reviewArgs(frm, "listing"),
			callback: function (review) {
				if (frm._pimListingGuidanceToken !== token) {
					return;
				}
				var lines = review && review.message && review.message.lines;
				if (!Array.isArray(lines)) {
					frm.set_intro(failed(REVIEW_FAILED));
					return;
				}
				if (frm.is_new && frm.is_new()) {
					frm.set_intro(renderLines(lines));
					return;
				}
				if (!frm.doc || !frm.doc.name) {
					frm.set_intro(renderLines(lines));
					return;
				}
				services.call({
					method: LISTING_METHOD,
					args: { name: frm.doc.name },
					callback: function (status) {
						if (frm._pimListingGuidanceToken !== token) {
							return;
						}
						var statusLines = status && status.message && status.message.lines;
						if (!Array.isArray(statusLines)) {
							frm.set_intro(renderLines(lines) + failed(REVIEW_FAILED));
							return;
						}
						frm.set_intro(renderLines(lines.concat(statusLines)));
					},
					error: function () {
						if (frm._pimListingGuidanceToken !== token) {
							return;
						}
						frm.set_intro(renderLines(lines) + failed(REVIEW_FAILED));
					},
				});
			},
			error: function () {
				if (frm._pimListingGuidanceToken !== token) {
					return;
				}
				frm.set_intro(failed(REVIEW_FAILED));
			},
		});
		return context;
	}

	return {
		escapeHtml: escapeHtml,
		renderLines: renderLines,
		renderMissing: renderMissing,
		valueRows: valueRows,
		scheduleProduct: scheduleProduct,
		attachProduct: attachProduct,
		attachListing: attachListing,
		attributeQuery: ATTRIBUTE_QUERY,
		debounceMs: DEBOUNCE_MS,
		valueEventFields: [
			"attribute",
			"value_text",
			"value_long_text",
			"value_integer",
			"value_decimal",
			"value_boolean",
			"value_date",
			"value_option",
			"measurement_value",
			"measurement_uom",
			"value_link_name",
			"value_url",
		],
	};
});
