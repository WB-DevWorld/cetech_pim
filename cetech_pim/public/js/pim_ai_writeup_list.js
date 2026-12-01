// Product list: "Write proposals" for the ticked products, in the background.
//
// The server starts one run for all of them, within the spending limits, and says which were
// left out and why. The run goes on after the page is closed; each proposal is listed under
// the product's Write-up > Proposals when it is ready. Nothing on a product changes until a
// person accepts a value.

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) {
		module.exports = api;
	}
	root.pimAiWriteupList = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	var METHOD = "cetech_pim.services.ai.proposals.start_write_ups";
	var STATE_METHOD = "cetech_pim.services.ai.proposals.write_up_state";
	var LABEL = "Write proposals";
	var AT_ONCE = 100;
	var STARTERS = ["PIM Editor", "PIM Manager", "System Manager"];

	function translate(text) {
		return typeof root.__ === "function" ? root.__(text) : text;
	}

	function format(text, values) {
		return translate(text).replace(/\{(\d+)\}/g, function (match, index) {
			return values[index] === undefined ? match : values[index];
		});
	}

	function escapeHtml(value) {
		return String(value === null || value === undefined ? "" : value)
			.replace(/&/g, "&amp;")
			.replace(/</g, "&lt;")
			.replace(/>/g, "&gt;")
			.replace(/"/g, "&quot;")
			.replace(/'/g, "&#39;");
	}

	function desk() {
		return {
			roles: function () {
				if (root.frappe.session && root.frappe.session.user === "Administrator") return ["System Manager"];
				return root.frappe.user_roles || [];
			},
			call: function (options) {
				return root.frappe.call(options);
			},
			msgprint: function (options) {
				return root.frappe.msgprint(options);
			},
			confirm: function (message, yes) {
				root.frappe.confirm(message, yes);
			},
		};
	}

	function mayStart(services) {
		var roles = services.roles() || [];
		return STARTERS.some(function (role) {
			return roles.indexOf(role) !== -1;
		});
	}

	function products(count) {
		return count === 1 ? translate("1 product") : format("{0} products", [count]);
	}

	// What the server said, in sentences whose numbers agree with their words.
	function resultHtml(result) {
		var started = (result && result.products) || 0;
		var leftOut = (result && result.left_out) || [];
		var html =
			"<p>" +
			escapeHtml(
				format(
					"Writing proposals has started for {0}. Each is listed under the product's Write-up > Proposals when it is ready. The run stops by itself before a spending limit would be passed.",
					[products(started)]
				)
			) +
			"</p>";
		if (leftOut.length) {
			html +=
				"<p>" +
				escapeHtml(
					leftOut.length === 1
						? translate("1 product was left out:")
						: format("{0} products were left out:", [leftOut.length])
				) +
				"</p><ul>";
			leftOut.forEach(function (item) {
				html += "<li>" + escapeHtml(item.product) + ": " + escapeHtml(item.reason) + "</li>";
			});
			html += "</ul>";
		}
		return html;
	}

	function start(listview, services) {
		var names = (listview.get_checked_items ? listview.get_checked_items(true) : []) || [];
		if (!names.length) {
			services.msgprint({ title: translate(LABEL), message: escapeHtml(translate("Tick the products first.")) });
			return false;
		}
		if (names.length > AT_ONCE) {
			services.msgprint({
				title: translate(LABEL),
				message: escapeHtml(
					format("At most {0} products can be written in one run; {1} are ticked.", [AT_ONCE, names.length])
				),
			});
			return false;
		}
		// The question is asked only while write-ups are switched on; while they are off, the
		// screen says so and who switches them on, as the server would after a Yes.
		services.call({
			method: STATE_METHOD,
			args: {},
			callback: function (response) {
				var state = response && response.message;
				if (!state) return;
				if (!state.switched_on) {
					services.msgprint({ title: translate(LABEL), message: escapeHtml(state.message) });
					return;
				}
				ask(listview, services, names);
			},
		});
		return true;
	}

	function ask(listview, services, names) {
		services.confirm(
			escapeHtml(
				format(
					"Write proposals for {0}? The AI provider reads each product's ticked evidence and proposes values, each naming its evidence. This costs money, within the limits in PIM AI Settings. Nothing on a product changes until a value is accepted.",
					[products(names.length)]
				)
			),
			function () {
				services.call({
					method: METHOD,
					args: { products: names },
					freeze: true,
					freeze_message: translate("Starting"),
					callback: function (response) {
						var result = response && response.message;
						// Nothing is said to have started before the server has answered.
						if (!result || !result.run) return;
						services.msgprint({ title: translate(LABEL), message: resultHtml(result) });
						if (typeof listview.clear_checked_items === "function") listview.clear_checked_items();
					},
				});
			}
		);
	}

	// The entry is in the list's Actions menu, which shows once rows are ticked.
	function mount(listview, services) {
		services = services || desk();
		if (!listview || !listview.page || typeof listview.page.add_actions_menu_item !== "function") return false;
		if (!mayStart(services)) return false;
		listview.page.add_actions_menu_item(
			translate(LABEL),
			function () {
				start(listview, services);
			},
			false
		);
		return true;
	}

	return { method: METHOD, label: LABEL, mayStart: mayStart, resultHtml: resultHtml, start: start, mount: mount };
});
