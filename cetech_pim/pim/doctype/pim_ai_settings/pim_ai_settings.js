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
			provider: function (frm) {
				api.applyDefaults(frm);
			},
		});
	}
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	function translate(text) {
		return typeof root.__ === "function" ? root.__(text) : text;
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

	return { defaults: DEFAULTS, applyDefaults: applyDefaults, indicator: indicator };
});
