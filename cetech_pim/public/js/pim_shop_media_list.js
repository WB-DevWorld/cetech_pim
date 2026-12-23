// Product list: what one shop shows of the ticked products (D42).
//
// The same choice on many products at once: the shared pictures, or what the shop already has. An own
// choice of pictures is made on each product's page, where the pictures can be seen.

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) module.exports = api;
	root.pimShopMediaList = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	var METHOD = "cetech_pim.services.shop_media.";
	var LABEL = "Pictures in a shop";
	var AT_ONCE = 500;
	var CHOOSERS = ["PIM Editor", "PIM Manager", "System Manager"];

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

	function mayChoose(frappe) {
		if (frappe.session && frappe.session.user === "Administrator") return true;
		return CHOOSERS.some(function (role) {
			return (frappe.user_roles || []).indexOf(role) !== -1;
		});
	}

	function modes(shop) {
		var list = [
			{ value: "", label: t("Do not change") },
			{ value: "Shop's Usual", label: t("As usual for this shop") },
			{ value: "Shared", label: t("The shared ones") },
		];
		if (shop && shop.may_keep) list.push({ value: "Kept in the Shop", label: t("Left as the shop has them") });
		return list;
	}

	function resultHtml(result) {
		var html = "<p>" + esc(result.changed === 1 ? t("1 product was changed.") : t("{0} products were changed.", [result.changed])) + "</p>";
		if (!result.refused.length) return html;
		return (
			html +
			"<p>" +
			esc(t("Not changed:")) +
			"</p><ul>" +
			result.refused
				.map(function (row) {
					return "<li>" + esc(row.product) + ": " + esc(row.reason) + "</li>";
				})
				.join("") +
			"</ul>"
		);
	}

	function start(listview) {
		var frappe = root.frappe;
		var names = listview.get_checked_items(true) || [];
		if (!names.length || names.length > AT_ONCE) {
			frappe.msgprint({ title: t(LABEL), message: esc(names.length ? t("Tick at most {0} products.", [AT_ONCE]) : t("Tick the products first.")) });
			return;
		}
		frappe.call({
			method: METHOD + "shops_to_choose",
			callback: function (response) {
				ask(listview, names, response.message || []);
			},
		});
	}

	function ask(listview, names, shops) {
		var frappe = root.frappe;
		if (!shops.length) {
			frappe.msgprint({ title: t(LABEL), message: esc(t("There is no shop yet. A PIM Manager adds one under Channels > Sales Surface.")) });
			return;
		}
		var dialog = new frappe.ui.Dialog({
			title: names.length === 1 ? t("Pictures in a shop, for 1 product") : t("Pictures in a shop, for {0} products", [names.length]),
			fields: [
				{
					fieldname: "surface",
					fieldtype: "Select",
					label: t("Shop"),
					reqd: 1,
					options: shops,
					default: shops[0].value,
					onchange: function () {
						offer(dialog, shops);
					},
				},
				{ fieldname: "pictures", fieldtype: "Select", label: t("Pictures"), options: modes(shops[0]) },
				{ fieldname: "videos_and_documents", fieldtype: "Select", label: t("Videos and documents"), options: modes(shops[0]) },
				{
					fieldname: "help",
					fieldtype: "HTML",
					options: '<p class="text-muted">' + esc(t("To choose single pictures for a shop, open the product and use Pictures in each shop.")) + "</p>",
				},
			],
			primary_action_label: t("Change"),
			primary_action: function (values) {
				if (!values.pictures && !values.videos_and_documents) {
					frappe.show_alert({ message: t("Choose what the shop shows."), indicator: "orange" });
					return;
				}
				frappe.call({
					method: METHOD + "choose_for_products",
					type: "POST",
					args: {
						products: JSON.stringify(names),
						surface: values.surface,
						pictures: values.pictures || null,
						videos_and_documents: values.videos_and_documents || null,
					},
					freeze: true,
					callback: function (response) {
						dialog.hide();
						frappe.msgprint({ title: t(LABEL), message: resultHtml(response.message) });
						if (listview.clear_checked_items) listview.clear_checked_items();
					},
				});
			},
		});
		dialog.show();
	}

	function offer(dialog, shops) {
		var shop = shops.filter(function (row) {
			return row.value === dialog.get_value("surface");
		})[0];
		["pictures", "videos_and_documents"].forEach(function (field) {
			dialog.set_df_property(field, "options", modes(shop));
		});
	}

	function mount(listview) {
		if (!mayChoose(root.frappe)) return false;
		listview.page.add_actions_menu_item(
			t(LABEL),
			function () {
				start(listview);
			},
			false
		);
		return true;
	}

	return { label: LABEL, modes: modes, resultHtml: resultHtml, mount: mount };
});
