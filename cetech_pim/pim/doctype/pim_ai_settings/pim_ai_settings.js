// PIM AI Settings: choosing the other provider puts in its suggested low-cost model and its
// prices, unless a model of one's own was typed. The server checks everything on save.
//
// The status at the top uses the page's own words, Switched on or Switched off, as the box
// Switched On does; Frappe's own would read Enabled or Disabled for a box of this kind.

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) {
		module.exports = api;
	}
	if (root.frappe && root.frappe.listview_settings) {
		root.frappe.listview_settings["PIM AI Settings"] = Object.assign(
			root.frappe.listview_settings["PIM AI Settings"] || {},
			{ get_indicator: api.indicator }
		);
	}
	if (root.frappe && root.frappe.ui && root.frappe.ui.form) {
		root.frappe.ui.form.on("PIM AI Settings", {
			refresh: function (frm) {
				api.showSpending(frm);
				api.addCheck(frm);
			},
			provider: function (frm) {
				api.applyDefaults(frm);
			},
		});
	}
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	function translate(text, values) {
		return typeof root.__ === "function" ? root.__(text, values) : text;
	}

	function indicator(doc) {
		return Number(doc && doc.enabled)
			? [translate("Switched on"), "green", "enabled,=,1"]
			: [translate("Switched off"), "gray", "enabled,=,0"];
	}

	// Read on the providers' price pages on 28 Nov 2026; the server has the same list.
	var DEFAULTS = {
		Anthropic: { model: "claude-haiku-5-5", price_in: 0.1, price_out: 0.5 },
		OpenAI: { model: "gpt-6-luna", price_in: 0.1, price_out: 0.5 },
	};

	function suggested(model) {
		return Object.keys(DEFAULTS).some(function (provider) {
			return DEFAULTS[provider].model === model;
		});
	}

	function applyDefaults(frm) {
		var defaults = DEFAULTS[frm.doc.provider];
		if (!defaults) return false;
		if (frm.doc.model && !suggested(frm.doc.model)) return false;
		frm.set_value("model", defaults.model);
		frm.set_value("price_in", defaults.price_in);
		frm.set_value("price_out", defaults.price_out);
		return true;
	}

	// This month's cost for each kind of work.
	function spendingHtml(rows) {
		var esc = root.frappe.utils.escape_html;
		if (!rows.length) return '<p class="text-muted">' + esc(translate("The AI has done no work this month.")) + "</p>";
		return (
			'<table class="table table-bordered" style="max-width:32rem"><thead><tr><th>' + esc(translate("Work")) + '</th><th class="text-right">' + esc(translate("Times")) + '</th><th class="text-right">' + esc(translate("Cost (US$)")) + "</th></tr></thead><tbody>" +
			rows.map(function (row) {
				return "<tr><td>" + esc(row.use) + '</td><td class="text-right">' + esc(String(row.runs)) + '</td><td class="text-right">' + esc(row.cost) + "</td></tr>";
			}).join("") +
			"</tbody></table>"
		);
	}

	function showSpending(frm) {
		return root.frappe.call("cetech_pim.services.ai.settings.spending_by_use").then(function (answer) {
			frm.get_field("spending").$wrapper.html(spendingHtml(answer.message || []));
		});
	}

	function addCheck(frm) {
		frm.add_custom_button(translate("Check the key"), function () {
			checkKey(frm);
		});
	}

	// Asks the provider one short question with the saved key and model.
	function checkKey(frm) {
		if (frm.is_dirty()) {
			root.frappe.msgprint(translate("Save the settings first. The check uses the saved key and model."));
			return null;
		}
		return root.frappe.call({
			method: "cetech_pim.services.ai.key_check.check",
			type: "POST",
			freeze: true,
			freeze_message: translate("Asking the provider"),
		}).then(function (answer) {
			var result = answer.message;
			root.frappe.msgprint({
				title: result.works ? translate("The key works") : translate("The key does not work yet"),
				indicator: result.works ? "green" : "red",
				message: root.frappe.utils.escape_html(result.works ? translate("{0} answered with the model {1}. The check cost US${2}.", [result.provider, result.model, result.cost]) : result.message),
			});
			return frm.reload_doc();
		});
	}

	return { addCheck: addCheck, showSpending: showSpending, spendingHtml: spendingHtml, checkKey: checkKey, defaults: DEFAULTS, applyDefaults: applyDefaults, indicator: indicator };
});
