// Product list: the AI suggests words for one place or shop, for the ticked products (D60).
//
// Nothing is filled in. Each suggestion waits on My Work of the person who asked, and they use it or
// leave it out on the product's page.

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) module.exports = api;
	root.pimLocalWordsList = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	var METHOD = "cetech_pim.services.local_words_many.";
	var LABEL = "Words for a place";
	var WRITERS = ["PIM Editor", "PIM Manager", "System Manager"];

	function t(text, values) {
		var out = typeof root.__ === "function" ? root.__(text) : text;
		(values || []).forEach(function (value, index) {
			out = out.split("{" + index + "}").join(value);
		});
		return out;
	}

	function esc(text) {
		return String(text === undefined || text === null ? "" : text)
			.replace(/&/g, "&amp;")
			.replace(/</g, "&lt;")
			.replace(/>/g, "&gt;")
			.replace(/"/g, "&quot;")
			.replace(/'/g, "&#39;");
	}

	function mayWrite(frappe) {
		if (frappe.session && frappe.session.user === "Administrator") return true;
		return WRITERS.some(function (role) {
			return (frappe.user_roles || []).indexOf(role) !== -1;
		});
	}

	function resultHtml(result) {
		var left = result.left_out || [];
		var html = "";
		if (result.products) {
			html +=
				"<p>" +
				esc(result.products === 1 ? t("The AI is writing for 1 product.") : t("The AI is writing for {0} products.", [result.products])) +
				" " +
				esc(t("Each suggestion comes to My Work, under Words for a place. You may close this page.")) +
				"</p>";
		}
		if (!left.length) return html;
		return (
			html +
			"<p>" +
			esc(t("Not asked for:")) +
			"</p><ul>" +
			left
				.map(function (row) {
					return "<li>" + esc(row.product) + ": " + esc(row.reason) + "</li>";
				})
				.join("") +
			"</ul>"
		);
	}

	function say(message) {
		root.frappe.msgprint({ title: t(LABEL), message: message });
	}

	function start(listview) {
		var names = listview.get_checked_items(true) || [];
		if (!names.length) return say(esc(t("Tick the products first.")));
		root.frappe.call({
			method: METHOD + "offer",
			callback: function (response) {
				var offer = response.message;
				if (!offer) return;
				if (!offer.on) return say(esc(offer.message));
				if (names.length > offer.most) return say(esc(t("Tick at most {0} products. Somebody has to read each suggestion afterwards.", [offer.most])));
				ask(listview, names, offer);
			},
		});
	}

	function ask(listview, names, offer) {
		var frappe = root.frappe;
		var fields = [
			{
				fieldname: "where",
				fieldtype: "Select",
				label: t("Place and language"),
				reqd: 1,
				options: offer.places.map(function (row, index) {
					return { value: String(index), label: row.label };
				}),
				default: "0",
			},
		];
		if (offer.shops.length) {
			fields.push({
				fieldname: "shop",
				fieldtype: "Select",
				label: t("Shop"),
				options: [{ value: "", label: t("Every shop") }].concat(offer.shops),
			});
		}
		fields.push({
			fieldname: "help",
			fieldtype: "HTML",
			options:
				'<p class="text-muted">' +
				esc(t("The AI reads each product's main text and what the PIM knows about the place. This costs money, within the limits in AI Settings. Nothing is used until a person presses Use.")) +
				"</p>",
		});
		var dialog = new frappe.ui.Dialog({
			title: names.length === 1 ? t("Words for a place, for 1 product") : t("Words for a place, for {0} products", [names.length]),
			fields: fields,
			primary_action_label: t("Ask the AI"),
			primary_action: function (values) {
				var where = offer.places[Number(values.where)];
				if (!where.place && !values.shop) {
					frappe.show_alert({ message: esc(t("Choose a shop as well. Everywhere in every shop is the main text.")), indicator: "orange" });
					return;
				}
				frappe.call({
					method: METHOD + "start",
					type: "POST",
					args: { products: JSON.stringify(names), locale: where.locale, place: where.place, shop: values.shop || "" },
					freeze: true,
					callback: function (response) {
						if (!response.message) return;
						dialog.hide();
						say(resultHtml(response.message));
						if (listview.clear_checked_items) listview.clear_checked_items();
					},
				});
			},
		});
		dialog.show();
	}

	function mount(listview) {
		if (!listview.page || !mayWrite(root.frappe)) return false;
		listview.page.add_actions_menu_item(
			t(LABEL),
			function () {
				start(listview);
			},
			false
		);
		return true;
	}

	return { label: LABEL, resultHtml: resultHtml, mount: mount };
});
