// PIM AI Settings: choosing the other provider puts in its suggested low-cost model and its
// prices, unless a model of one's own was typed. The server checks everything on save.

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) {
		module.exports = api;
	}
	if (root.frappe && root.frappe.ui && root.frappe.ui.form) {
		root.frappe.ui.form.on("PIM AI Settings", {
			provider: function (frm) {
				api.applyDefaults(frm);
			},
		});
	}
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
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

	return { defaults: DEFAULTS, applyDefaults: applyDefaults };
});
