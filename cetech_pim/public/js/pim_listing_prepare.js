// Listing list: "Prepare catalogue snapshots" for the ticked listings, in one step.
//
// A store plan needs the sealed copy of every listing in it. Until now each was prepared on
// its own page (Local preparation > Prepare catalogue snapshot), and both pilot teams left
// some out (25 Nov 2026). This asks the server to do the ticked ones, each on its own, and
// says which were left out and why. It is local preparation: nothing is approved or sent.

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) {
		module.exports = api;
	}
	root.pimListingPrepare = api;
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	var METHOD = "cetech_pim.publication.snapshots.prepare_listing_snapshots";
	var LABEL = "Prepare catalogue snapshots";
	var AT_ONCE = 100;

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

	function isPreparer(user) {
		if (!user || !user.name) return false;
		if (user.name === "Administrator") return true;
		var roles = user.roles || [];
		return roles.indexOf("PIM Manager") !== -1 || roles.indexOf("System Manager") !== -1;
	}

	function desk() {
		return {
			user: function () {
				return { name: root.frappe.session.user, roles: root.frappe.user_roles || [] };
			},
			call: function (options) {
				return root.frappe.call(options);
			},
			msgprint: function (options) {
				return root.frappe.msgprint(options);
			},
		};
	}

	// What was done, in sentences whose numbers agree with their words.
	function summaryLines(counts) {
		counts = counts || {};
		var lines = [];
		var prepared = counts.prepared || 0;
		var already = counts.already_prepared || 0;
		var out = counts.left_out || 0;
		// The words of the button and the menu, "catalogue snapshot"; the staff guide says once
		// that it is the sealed copy of what was approved.
		if (prepared === 1) lines.push(translate("1 catalogue snapshot was prepared."));
		else if (prepared) lines.push(prepared + " " + translate("catalogue snapshots were prepared."));
		if (already === 1) lines.push(translate("1 listing already had its catalogue snapshot, which is still current."));
		else if (already) lines.push(already + " " + translate("listings already had their catalogue snapshot, which is still current."));
		if (out === 1) lines.push(translate("1 listing was left out:"));
		else if (out) lines.push(out + " " + translate("listings were left out:"));
		if (!lines.length) lines.push(translate("Nothing was prepared."));
		return lines;
	}

	function resultHtml(result) {
		if (!result) return "";
		var html = "<p>" + summaryLines(result.counts).map(escapeHtml).join(" ") + "</p>";
		var refused = (result.rows || []).filter(function (row) {
			return !row.ok;
		});
		if (refused.length) {
			html += "<ul>";
			refused.forEach(function (row) {
				html +=
					"<li>" +
					escapeHtml(row.title || row.listing) +
					": " +
					escapeHtml(row.message || translate("not prepared")) +
					"</li>";
			});
			html += "</ul>";
		}
		return html;
	}

	function prepare(listview, services) {
		services = services || desk();
		var rows = listview && typeof listview.get_checked_items === "function" ? listview.get_checked_items() : [];
		var names = (rows || [])
			.map(function (row) {
				return row && row.name;
			})
			.filter(function (name) {
				return typeof name === "string" && name;
			});
		if (!names.length) {
			services.msgprint({ message: translate("First tick the approved listings you want to prepare.") });
			return;
		}
		if (names.length > AT_ONCE) {
			services.msgprint({
				message:
					translate("Prepare at most") + " " + AT_ONCE + " " + translate("listings in one step.") + " " +
					names.length + " " + translate("are ticked."),
			});
			return;
		}
		if (listview._pimPreparing) return;
		listview._pimPreparing = true;
		services.call({
			method: METHOD,
			type: "POST",
			args: { listings: names },
			freeze: true,
			freeze_message: translate("Preparing"),
			callback: function (response) {
				listview._pimPreparing = false;
				var result = response && response.message;
				// Nothing is said to be prepared before the server has answered.
				if (!result) return;
				services.msgprint({ title: translate(LABEL), message: resultHtml(result) });
				if (typeof listview.clear_checked_items === "function") listview.clear_checked_items();
				if (typeof listview.refresh === "function") listview.refresh();
			},
			error: function () {
				listview._pimPreparing = false;
			},
		});
	}

	// The entry is in the list's Actions menu, which shows once rows are ticked.
	function mount(listview, services) {
		services = services || desk();
		if (!listview || !listview.page || typeof listview.page.add_actions_menu_item !== "function") return false;
		if (!isPreparer(services.user())) return false;
		listview.page.add_actions_menu_item(
			translate(LABEL),
			function () {
				prepare(listview, services);
			},
			false
		);
		return true;
	}

	return {
		method: METHOD,
		label: LABEL,
		atOnce: AT_ONCE,
		isPreparer: isPreparer,
		summaryLines: summaryLines,
		resultHtml: resultHtml,
		prepare: prepare,
		mount: mount,
	};
});
