// Product Family form: "Compare with the newest list", on a family added from a ready-made kind (D56).
//
// Shows what the newest list asks beside what the family asks. Nothing is saved. The server
// compares and checks the role (cetech_pim.services.product_kinds.compare_with_newest).

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) {
		module.exports = api;
	}
	if (root.frappe && root.frappe.ui && root.frappe.ui.form) {
		root.frappe.ui.form.on("PIM Product Family", {
			refresh: function (frm) {
				api.mount(frm, root.frappe);
			},
		});
	}
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	var BUTTON = "Compare with the newest list";
	var METHOD = "cetech_pim.services.product_kinds.compare_with_newest";
	var PARTS = [
		["must_have", "The newest list also asks for these, and they must be filled in"],
		["good_to_have", "The newest list also asks for these. They are good to have"],
		["now_must_have", "Only good to have here. In the newest list they must be filled in"],
		["now_good_to_have", "Must be filled in here. In the newest list they are only good to have"],
		["not_asked", "Asked for here and not in the newest list. Some may be your own"],
		["stays_text", "Typed as text here. In the newest list they are picked from choices. Here they stay a text"],
	];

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

	function line(text, args) {
		return "<p>" + escapeHtml(translate(text, args)) + "</p>";
	}

	function resultHtml(result) {
		if (result.state === "same") {
			return line("There is no newer list. This family was added from the list of {0}.", [result.newest]);
		}
		if (result.state === "gone") {
			return line("This kind is not in the newest list, of {0}. Your family stays as it is.", [
				result.newest,
			]);
		}
		var html = line("This family was added from the list of {0}. The newest list is of {1}.", [
			result.added_from,
			result.newest,
		]);
		var parts = PARTS.filter(function (part) {
			return (result[part[0]] || []).length;
		});
		if (!parts.length) return html + line("Both ask for the same details.");
		parts.forEach(function (part) {
			html +=
				"<h6>" +
				escapeHtml(translate(part[1])) +
				"</h6><ul>" +
				result[part[0]]
					.map(function (name) {
						return "<li>" + escapeHtml(name) + "</li>";
					})
					.join("") +
				"</ul>";
		});
		return html + line("Nothing was changed. To use any of it, change the Family Attributes yourself.");
	}

	function mount(frm, frappe) {
		if (!frm.doc.ready_made_kind || frm.is_new()) return false;
		// Whoever may create a family is a PIM Manager; the server checks the role again.
		if (!frappe.model.can_create(frm.doctype)) return false;
		frm.add_custom_button(translate(BUTTON), function () {
			frappe.call({
				method: METHOD,
				args: { family: frm.doc.name },
				callback: function (response) {
					if (!response || !response.message) return;
					frappe.msgprint({ title: translate(BUTTON), message: resultHtml(response.message) });
				},
			});
		});
		return true;
	}

	return { button: BUTTON, mount: mount, resultHtml: resultHtml };
});
