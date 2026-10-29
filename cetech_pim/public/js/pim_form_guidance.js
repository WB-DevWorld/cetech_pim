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
				api.attachProduct(frm);
			},
		});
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

	function renderMissing(message) {
		var missing = (message && message.missing) || [];
		var parts = [
			"<p>" +
				escapeHtml(
					translate(
						"Changing the family does not remove specification rows already on this product. A new row can only use an enabled attribute from the selected family. Saving still rejects an attribute the family does not include."
					)
				) +
				"</p>",
		];
		if (!missing.length) {
			parts.push(
				"<p>" +
					escapeHtml(
						translate(
							"No required family specification is unanswered. That is not the same as catalogue readiness or editorial approval."
						)
					) +
					"</p>"
			);
		} else {
			parts.push("<p>" + escapeHtml(translate("Required specifications still unanswered:")) + "</p><ul>");
			missing.forEach(function (row) {
				var label = row.attribute_name || row.attribute;
				var extra = row.enabled ? row.data_type : row.data_type + ", disabled";
				parts.push("<li>" + escapeHtml(label + " (" + extra + ")") + "</li>");
			});
			parts.push("</ul>");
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

	function attachProduct(frm, services) {
		services = services || desk();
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
		var generation = (frm._pimGuidanceGeneration || 0) + 1;
		frm._pimGuidanceGeneration = generation;
		if (!frm.doc.product_family) {
			frm.set_intro(
				renderLines([
					"Choose a product family to see which specifications it requires.",
					"Rows already entered stay on the form when the family changes.",
				])
			);
			return;
		}
		services.call({
			method: SPEC_METHOD,
			args: {
				product_family: frm.doc.product_family,
				value_rows: JSON.stringify(valueRows(frm.doc)),
			},
			callback: function (response) {
				if (generation !== frm._pimGuidanceGeneration) {
					return;
				}
				var spec = renderMissing(response && response.message);
				services.call({
					method: REVIEW_METHOD,
					args: { editorial_state: frm.doc.editorial_state || "Draft" },
					callback: function (review) {
						if (generation !== frm._pimGuidanceGeneration) {
							return;
						}
						var lines = (review && review.message && review.message.lines) || [];
						frm.set_intro(spec + renderLines(lines));
					},
				});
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
		var generation = (frm._pimListingGuidanceGeneration || 0) + 1;
		frm._pimListingGuidanceGeneration = generation;
		services.call({
			method: REVIEW_METHOD,
			args: { editorial_state: frm.doc.editorial_state || "Draft" },
			callback: function (review) {
				if (generation !== frm._pimListingGuidanceGeneration) {
					return;
				}
				var lines = (review && review.message && review.message.lines) || [];
				if (frm.is_new && frm.is_new()) {
					frm.set_intro(renderLines(lines));
					return;
				}
				services.call({
					method: LISTING_METHOD,
					args: { name: frm.doc.name },
					callback: function (status) {
						if (generation !== frm._pimListingGuidanceGeneration) {
							return;
						}
						var statusLines = (status && status.message && status.message.lines) || [];
						frm.set_intro(renderLines(lines.concat(statusLines)));
					},
				});
			},
		});
	}

	return {
		escapeHtml: escapeHtml,
		renderLines: renderLines,
		renderMissing: renderMissing,
		valueRows: valueRows,
		attachProduct: attachProduct,
		attachListing: attachListing,
		attributeQuery: ATTRIBUTE_QUERY,
	};
});
