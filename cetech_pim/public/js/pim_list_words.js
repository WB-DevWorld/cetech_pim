// Lists in staff words (checker's W47 and W49, 4 Dec 2026).
//
// Frappe titles an empty list, and its Add button, with the record type's name: "No PIM AI Run
// created", "No PIM Name Translation found", "Add PIM Name Translation" (`list_view.js`,
// `get_no_result_message` and `set_primary_action`). For the lists named here, those words are
// put in staff words. Only the words change: the button still does what Frappe's does, and the
// line under the title is still the record type's description, or Frappe's "Clear the filters".
//
// 0.20.4: the product list's empty list and Add button too, and the page title over these lists
// in staff words (B2, readiness note of 5 Dec 2026).
// Frappe titles a list with the record type's name ("PIM Product Model") and keeps it in the list's
// `page_title`, which it writes as the title (the last crumb) and the browser tab (`base_list.js`,
// `set_breadcrumbs` and `set_title`, the same in Frappe 16.52 and 16.60.2). The record types keep
// their names: only the words over the list change. A form's crumb and "New ..." title stay Frappe's.

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) {
		module.exports = api;
	}
	root.pimListWords = api;
	if (root.frappe) {
		root.frappe.listview_settings = root.frappe.listview_settings || {};
		// The runs list has no other list script; the names list dresses itself
		// (public/js/pim_name_translations.js).
		if (!root.frappe.listview_settings[api.runs]) {
			root.frappe.listview_settings[api.runs] = { onload: api.dress, refresh: api.dress };
		}
	}
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	var RUNS = "PIM AI Run";
	var WORDS = {
		// 0.20.4: the product list (readiness note of 5 Dec 2026, item 10).
		"PIM Product Model": {
			created: "No product yet",
			found: "No product found",
			add: "Add a product",
		},
		"PIM AI Run": {
			created: "No write-up run yet",
			found: "No write-up run found",
		},
		"PIM Name Translation": {
			created: "No name in another language yet",
			found: "No name in another language yet",
			add: "Add a name in another language",
		},
	};
	// The title over the list, in the words staff use for what it lists.
	var TITLES = {
		"PIM Product Model": "Products",
		"PIM AI Run": "Write-up Runs",
		"PIM Name Translation": "Names in Another Language",
	};

	function translate(text, args, context) {
		if (typeof root.__ === "function") return root.__(text, args, context);
		return String(text).replace(/\{(\d+)\}/g, function (all, index) {
			return args && args[index] !== undefined ? args[index] : all;
		});
	}

	// Text as a browser writes it inside an element (`outerHTML`): only &, < and > are changed.
	function escapeText(value) {
		return String(value == null ? "" : value)
			.replace(/&/g, "&amp;")
			.replace(/</g, "&lt;")
			.replace(/>/g, "&gt;");
	}

	// Frappe's titles for an empty list, as it writes them.
	function frappeTitles(doctype) {
		return {
			created: translate("No {0} created", [translate(doctype)]),
			found: translate("No {0} found", [translate(doctype)]),
		};
	}

	// The empty list's markup with Frappe's title put in staff words. Frappe writes the title as the
	// whole text of one element, so it is found between ">" and "<"; nothing else is touched.
	function retitle(html, doctype) {
		var words = WORDS[doctype];
		if (!words || typeof html !== "string") return html;
		var frappe = frappeTitles(doctype);
		["created", "found"].forEach(function (kind) {
			html = html
				.split(">" + escapeText(frappe[kind]) + "<")
				.join(">" + escapeText(translate(words[kind])) + "<");
		});
		return html;
	}

	// The Add button over the list, in staff words. Frappe writes its label as the whole text of
	// one element inside the button; that element is found by its text.
	function relabelAdd(listview, doctype) {
		var words = WORDS[doctype];
		var button = listview && listview.page && listview.page.btn_primary;
		if (!words || !words.add || !button || typeof button.find !== "function") return false;
		var frappeLabel = translate("Add {0}", [translate(doctype)], "Primary action in list view");
		var label = translate(words.add);
		var changed = false;
		button.find("*").each(function () {
			if (String(this.textContent || "").trim() !== frappeLabel) return;
			var inner = this.children || [];
			for (var i = 0; i < inner.length; i++) {
				if (String(inner[i].textContent || "").trim() === frappeLabel) return;
			}
			this.textContent = label;
			changed = true;
		});
		if (changed && typeof button.attr === "function") button.attr("data-label", label);
		return changed;
	}

	// The title over the list and in the browser tab. Frappe writes both from `page_title` once, when
	// the list is set up, and again only through these two methods; so they are called here, once.
	function retitlePage(listview) {
		var title = TITLES[listview && listview.doctype];
		if (!title) return false;
		title = translate(title);
		if (listview.page_title === title) return true;
		listview.page_title = title;
		if (typeof listview.set_breadcrumbs === "function") listview.set_breadcrumbs();
		if (typeof listview.set_title === "function") listview.set_title();
		return true;
	}

	// Once per list: Frappe draws the empty list again after every refresh, and the Add button
	// again when a selection is cleared, each time through these two methods of the list.
	function dress(listview) {
		var doctype = listview && listview.doctype;
		var titled = retitlePage(listview);
		if (!WORDS[doctype]) return titled;
		if (!listview.__pim_words) {
			listview.__pim_words = true;
			if (typeof listview.get_no_result_message === "function") {
				var frappeMessage = listview.get_no_result_message;
				listview.get_no_result_message = function () {
					return retitle(frappeMessage.apply(this, arguments), doctype);
				};
			}
			if (typeof listview.set_primary_action === "function") {
				var frappeAction = listview.set_primary_action;
				listview.set_primary_action = function () {
					var out = frappeAction.apply(this, arguments);
					relabelAdd(this, doctype);
					return out;
				};
			}
		}
		relabelAdd(listview, doctype);
		return true;
	}

	return {
		runs: RUNS,
		words: WORDS,
		titles: TITLES,
		retitle: retitle,
		retitlePage: retitlePage,
		relabelAdd: relabelAdd,
		dress: dress,
	};
});
