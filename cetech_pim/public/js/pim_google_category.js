// Google category of a product: confirm it, on the product and for ticked products in the
// list, and propose it from the category map for every product that has none.
//
// Proposals come from the category map (the Google category a PIM Category gives its
// products) and from the AI write-up. A PIM Editor or a PIM Manager confirms them. The server
// decides everything (cetech_pim.services.google_categories); this file only offers the steps
// and says what the server answered. On the product and on the category it also shows the chosen
// Google category's path in French under the box.

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) {
		module.exports = api;
	}
	root.pimGoogleCategory = api;
	// The file is loaded by the product list and by the product form; the form step is bound once.
	if (root.frappe && root.frappe.ui && root.frappe.ui.form && !root.pimGoogleCategoryFormBound) {
		root.pimGoogleCategoryFormBound = true;
		root.frappe.ui.form.on("PIM Product Model", {
			setup: function (frm) {
				root.pimGoogleCategory.offerEndCategories(frm);
			},
			refresh: function (frm) {
				root.pimGoogleCategory.mountForm(frm);
				root.pimGoogleCategory.mountChooser(frm);
				root.pimGoogleCategory.showFrenchPath(frm);
			},
			google_category: function (frm) {
				root.pimGoogleCategory.showFrenchPath(frm);
			},
		});
		// The category map: the same box on a category, with its French path under it.
		root.frappe.ui.form.on("PIM Category", {
			setup: function (frm) {
				root.pimGoogleCategory.offerEndCategories(frm);
			},
			refresh: function (frm) {
				root.pimGoogleCategory.mountMapChooser(frm);
				root.pimGoogleCategory.showFrenchPath(frm);
			},
			google_category: function (frm) {
				root.pimGoogleCategory.showFrenchPath(frm);
			},
		});
	}
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	var CONFIRM_METHOD = "cetech_pim.services.google_categories.confirm_google_category";
	var CONFIRM_MANY_METHOD = "cetech_pim.services.google_categories.confirm_google_categories";
	var PROPOSE_METHOD = "cetech_pim.services.google_categories.propose_from_category_map";
	var CHOOSE_METHOD = "cetech_pim.services.google_categories.choose_google_category";
	var SEND_BACK_METHOD = "cetech_pim.services.google_categories.send_back_google_category";
	var CONFIRM_LABEL = "Confirm Google category";
	var CHOOSE_LABEL = "Choose Google category";
	var SEND_BACK_LABEL = "Send back Google category";
	var CONFIRM_MANY_LABEL = "Confirm Google categories";
	var PROPOSE_LABEL = "Propose Google categories from the category map";
	var CONFIRM_ROLES = ["PIM Editor", "PIM Manager", "System Manager"];
	// A category with others below it is an exception (D58): a PIM Manager decides on it.
	var EXCEPTION_ROLES = ["PIM Manager", "System Manager"];
	var BROADER = "Broader";
	var AT_ONCE = 100;
	var GOOGLE_DOCTYPE = "PIM Google Category";
	var GOOGLE_FIELD = "google_category";

	function translate(text) {
		return typeof root.__ === "function" ? root.__(text) : text;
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
		var frappe = root.frappe;
		return {
			user: function () {
				return { name: frappe.session.user, roles: frappe.user_roles || [] };
			},
			// The line under the box as the record type defines it, before this file adds to it.
			baseDescription: function (doctype, fieldname) {
				var meta = frappe.get_meta && frappe.get_meta(doctype);
				var fields = (meta && meta.fields) || [];
				for (var i = 0; i < fields.length; i++) {
					if (fields[i].fieldname === fieldname) return fields[i].description || "";
				}
				return "";
			},
			frenchPath: function (category, done) {
				return frappe.db.get_value(GOOGLE_DOCTYPE, category, "path_fr").then(function (response) {
					var row = response && response.message;
					done((row && row.path_fr) || "");
				});
			},
			call: function (options) {
				return frappe.call(options);
			},
			msgprint: function (options) {
				return frappe.msgprint(options);
			},
			confirm: function (message, yes) {
				return frappe.confirm(message, yes);
			},
			choose: function (options) {
				return root.pimGoogleChooser.open(options);
			},
			prompt: function (field, done, title, press) {
				return frappe.prompt([field], done, title, press);
			},
			alert: function (message) {
				frappe.show_alert({ message: message, indicator: "green" });
			},
		};
	}

	function mayConfirm(user) {
		return hasOne(user, CONFIRM_ROLES);
	}

	function hasOne(user, wanted) {
		if (!user || !user.name) return false;
		if (user.name === "Administrator") return true;
		var roles = user.roles || [];
		return wanted.some(function (role) {
			return roles.indexOf(role) !== -1;
		});
	}

	// The button is offered on a saved product whose Google category is proposed, to a person who may confirm it.
	function confirmWanted(doc, user, isNew) {
		if (!doc || isNew) return false;
		if (!doc.google_category || doc.google_category_state !== "Proposed") return false;
		return doc.google_category_fit === BROADER ? hasOne(user, EXCEPTION_ROLES) : mayConfirm(user);
	}

	// The box offers end categories of Google's current list, and our own that are not groups.
	function offerEndCategories(frm) {
		frm.set_query(GOOGLE_FIELD, function () {
			return { filters: { has_children: 0, in_current_list: 1 } };
		});
		if (frm.doctype !== "PIM Product Model") return;
		var inside = function () {
			return { filters: { is_group: 0, enabled: 1 } };
		};
		frm.set_query("primary_category", inside);
		frm.set_query("category", "additional_categories", inside);
	}

	function unsaved(frm, services, words) {
		if (typeof frm.is_dirty !== "function" || !frm.is_dirty()) return false;
		services.msgprint({ message: translate(words) });
		return true;
	}

	function saveStep(frm, services, method, args, done) {
		return services.call({
			method: method,
			type: "POST",
			args: Object.assign({ product: frm.doc.name }, args),
			freeze: true,
			callback: function () {
				services.alert(translate(done));
				if (typeof frm.reload_doc === "function") frm.reload_doc();
			},
		});
	}

	// Choose Google category, for whoever may; and Send back, for a Manager who does not take a broad one.
	function mountChooser(frm, services) {
		services = services || desk();
		var doc = frm.doc || {};
		var isNew = typeof frm.is_new === "function" ? frm.is_new() : !!doc.__islocal;
		var draft = !doc.editorial_state || doc.editorial_state === "Draft" || doc.editorial_state === "Enrichment";
		if (isNew || !mayConfirm(services.user())) return false;
		if (confirmWanted(doc, services.user(), isNew) && doc.google_category_fit === BROADER) {
			frm.add_custom_button(translate(SEND_BACK_LABEL), function () {
				if (unsaved(frm, services, "Save the product first.")) return;
				services.prompt(
					{ fieldtype: "Data", fieldname: "note", label: translate("What to choose instead"), length: 200, reqd: 1 },
					function (values) {
						saveStep(frm, services, SEND_BACK_METHOD, { note: values.note }, "Sent back.");
					},
					translate(SEND_BACK_LABEL),
					translate("Send back")
				);
			});
		}
		if (!draft) return false;
		frm.add_custom_button(translate(CHOOSE_LABEL), function () {
			if (unsaved(frm, services, "Save the product first, then choose its Google category.")) return;
			var note = doc.google_category_state === "Sent back" ? doc.google_category_note : "";
			services.choose({ product: doc.name, exceptions: true, note: note }).then(function (choice) {
				if (!choice) return;
				saveStep(
					frm,
					services,
					CHOOSE_METHOD,
					{ category: choice.category, reason: choice.reason, note: choice.note, none_fits: choice.none_fits },
					choice.reason ? "Saved. A PIM Manager checks a broad category." : "Saved."
				);
			});
		});
		return true;
	}

	// On the category map there are no exceptions: a category gives its products an exact one or none.
	function mountMapChooser(frm, services) {
		services = services || desk();
		if (frm.perm && frm.perm[0] && !frm.perm[0].write) return false;
		frm.add_custom_button(translate(CHOOSE_LABEL), function () {
			services.choose({ exceptions: false }).then(function (choice) {
				if (choice) frm.set_value(GOOGLE_FIELD, choice.category);
			});
		});
		return true;
	}

	function mountForm(frm, services) {
		services = services || desk();
		var isNew = typeof frm.is_new === "function" ? frm.is_new() : !!(frm.doc && frm.doc.__islocal);
		if (!confirmWanted(frm.doc, services.user(), isNew)) return false;
		frm.add_custom_button(translate(CONFIRM_LABEL), function () {
			confirmOne(frm, services);
		});
		return true;
	}

	// Once a Google category is chosen, the box shows only its English path; the French one goes
	// into the catalogue snapshot of a French listing and could not be checked (checker's W31,
	// 30 Nov 2026). It is put in the line under the box, above that line's own words.
	function frenchPathLine(path) {
		return translate("In French:") + " " + path;
	}

	function showFrenchPath(frm, services) {
		services = services || desk();
		if (!frm || !frm.doc || typeof frm.set_df_property !== "function") return false;
		var base = services.baseDescription(frm.doctype, GOOGLE_FIELD);
		var category = frm.doc[GOOGLE_FIELD];
		if (!category) {
			frm.set_df_property(GOOGLE_FIELD, "description", base);
			return false;
		}
		services.frenchPath(category, function (path) {
			// The box may have changed while the path was being read.
			if (!frm.doc || frm.doc[GOOGLE_FIELD] !== category) return;
			frm.set_df_property(
				GOOGLE_FIELD,
				"description",
				path ? escapeHtml(frenchPathLine(path)) + (base ? "<br>" + base : "") : base
			);
		});
		return true;
	}

	function confirmOne(frm, services) {
		services = services || desk();
		if (typeof frm.is_dirty === "function" && frm.is_dirty()) {
			services.msgprint({ message: translate("Save the product first, then confirm its Google category.") });
			return;
		}
		services.call({
			method: CONFIRM_METHOD,
			type: "POST",
			args: { product: frm.doc.name },
			freeze: true,
			callback: function (response) {
				// Nothing is said to be confirmed before the server has answered.
				if (!response || !response.message) return;
				services.alert(translate("Google category confirmed."));
				if (typeof frm.reload_doc === "function") frm.reload_doc();
			},
		});
	}

	// What was done, in sentences whose numbers agree with their words.
	function confirmSummary(counts) {
		counts = counts || {};
		var lines = [];
		var done = counts.confirmed || 0;
		var already = counts.already_confirmed || 0;
		var out = counts.left_out || 0;
		if (done === 1) lines.push(translate("1 Google category was confirmed."));
		else if (done) lines.push(done + " " + translate("Google categories were confirmed."));
		if (already === 1) lines.push(translate("1 product's Google category was already confirmed."));
		else if (already) lines.push(already + " " + translate("products' Google categories were already confirmed."));
		if (out === 1) lines.push(translate("1 product was left out:"));
		else if (out) lines.push(out + " " + translate("products were left out:"));
		if (!lines.length) lines.push(translate("Nothing was confirmed."));
		return lines;
	}

	function confirmResultHtml(result) {
		if (!result) return "";
		var html = "<p>" + confirmSummary(result.counts).map(escapeHtml).join(" ") + "</p>";
		var refused = (result.rows || []).filter(function (row) {
			return !row.ok;
		});
		if (refused.length) {
			html += "<ul>";
			refused.forEach(function (row) {
				html += "<li>" + escapeHtml(row.title || row.product) + ": " + escapeHtml(row.message) + "</li>";
			});
			html += "</ul>";
		}
		return html;
	}

	function proposeSummary(result) {
		result = result || {};
		var lines = [];
		var proposed = result.proposed || 0;
		var without = result.without || 0;
		if (proposed === 1) lines.push(translate("1 product was given a Google category from the category map, as a proposal."));
		else if (proposed) lines.push(proposed + " " + translate("products were given a Google category from the category map, as a proposal."));
		else lines.push(translate("No product was given a Google category: every product that the category map covers has one already."));
		if (without === 1) lines.push(translate("1 product still has no Google category."));
		else if (without) lines.push(without + " " + translate("products still have no Google category."));
		if (without) {
			lines.push(
				translate(
					"Their primary category has no Google category in the category map, or they have no primary category. Give the category one under Setup > Category, or choose one on the product."
				)
			);
		}
		if (proposed) lines.push(translate("A person still confirms each proposal on the product, or with Actions > Confirm Google categories in this list."));
		return lines;
	}

	function checkedNames(listview) {
		var rows = listview && typeof listview.get_checked_items === "function" ? listview.get_checked_items() : [];
		return (rows || [])
			.map(function (row) {
				return row && row.name;
			})
			.filter(function (name) {
				return typeof name === "string" && name;
			});
	}

	function confirmTicked(listview, services) {
		services = services || desk();
		var names = checkedNames(listview);
		if (!names.length) {
			services.msgprint({ message: translate("Tick the products whose Google category to confirm first.") });
			return;
		}
		if (names.length > AT_ONCE) {
			services.msgprint({
				message:
					translate("Confirm at most") + " " + AT_ONCE + " " + translate("products in one step.") + " " +
					names.length + " " + translate("are ticked."),
			});
			return;
		}
		services.call({
			method: CONFIRM_MANY_METHOD,
			type: "POST",
			args: { products: names },
			freeze: true,
			callback: function (response) {
				var result = response && response.message;
				if (!result) return;
				services.msgprint({ title: translate(CONFIRM_MANY_LABEL), message: confirmResultHtml(result) });
				if (typeof listview.clear_checked_items === "function") listview.clear_checked_items();
				if (typeof listview.refresh === "function") listview.refresh();
			},
		});
	}

	function proposeFromMap(listview, services) {
		services = services || desk();
		services.confirm(
			translate(
				"Every product that has no Google category yet is given the Google category of its primary category in the category map, as a proposal. Nothing that a person confirmed is changed. Go ahead?"
			),
			function () {
				services.call({
					method: PROPOSE_METHOD,
					type: "POST",
					freeze: true,
					callback: function (response) {
						var result = response && response.message;
						if (!result) return;
						services.msgprint({
							title: translate(PROPOSE_LABEL),
							message: "<p>" + proposeSummary(result).map(escapeHtml).join(" ") + "</p>",
						});
						if (listview && typeof listview.refresh === "function") listview.refresh();
					},
				});
			}
		);
	}

	function mountList(listview, services) {
		services = services || desk();
		if (!listview || !listview.page) return false;
		if (!mayConfirm(services.user())) return false;
		if (typeof listview.page.add_actions_menu_item === "function") {
			listview.page.add_actions_menu_item(
				translate(CONFIRM_MANY_LABEL),
				function () {
					confirmTicked(listview, services);
				},
				false
			);
		}
		if (typeof listview.page.add_menu_item === "function") {
			listview.page.add_menu_item(translate(PROPOSE_LABEL), function () {
				proposeFromMap(listview, services);
			});
		}
		return true;
	}

	return {
		confirmMethod: CONFIRM_METHOD,
		confirmManyMethod: CONFIRM_MANY_METHOD,
		proposeMethod: PROPOSE_METHOD,
		confirmLabel: CONFIRM_LABEL,
		confirmManyLabel: CONFIRM_MANY_LABEL,
		proposeLabel: PROPOSE_LABEL,
		atOnce: AT_ONCE,
		mayConfirm: mayConfirm,
		confirmWanted: confirmWanted,
		mountForm: mountForm,
		mountChooser: mountChooser,
		mountMapChooser: mountMapChooser,
		offerEndCategories: offerEndCategories,
		chooseLabel: CHOOSE_LABEL,
		sendBackLabel: SEND_BACK_LABEL,
		frenchPathLine: frenchPathLine,
		showFrenchPath: showFrenchPath,
		confirmOne: confirmOne,
		confirmSummary: confirmSummary,
		confirmResultHtml: confirmResultHtml,
		proposeSummary: proposeSummary,
		confirmTicked: confirmTicked,
		proposeFromMap: proposeFromMap,
		mountList: mountList,
		desk: desk,
	};
});
