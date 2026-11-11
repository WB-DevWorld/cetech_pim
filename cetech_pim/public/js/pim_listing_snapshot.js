// Prepare a sealed catalogue snapshot from a saved Listing.
// This is local preparation. It does not approve a WooCommerce plan or publish anything.

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) {
		module.exports = api;
	}
	if (root.frappe && root.frappe.ui && root.frappe.ui.form) {
		root.frappe.ui.form.on("PIM Listing", {
			refresh: function (frm) {
				api.mount(frm);
			},
		});
	}
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	var METHOD = "cetech_pim.publication.snapshots.prepare_listing_snapshot";
	var HISTORY_DOCTYPES = ["PIM Publication Snapshot", "PIM Sync Log"];
	var PREPARATION_GROUP = "Local preparation";

	function translate(text) {
		return typeof root.__ === "function" ? root.__(text) : text;
	}

	function isPreparer(user) {
		if (!user || !user.name) {
			return false;
		}
		if (user.name === "Administrator") {
			return true;
		}
		var roles = user.roles || [];
		return roles.indexOf("PIM Manager") !== -1 || roles.indexOf("System Manager") !== -1;
	}

	function truthy(value) {
		return value === 1 || value === true || value === "1";
	}

	function canShow(frm, user) {
		if (!frm || !frm.doc || !frm.doc.name) {
			return false;
		}
		if (typeof frm.is_new === "function" && frm.is_new()) {
			return false;
		}
		if (typeof frm.is_dirty === "function" && frm.is_dirty()) {
			return false;
		}
		if (!isPreparer(user)) {
			return false;
		}
		if (frm.doc.listing_readiness !== "Ready") {
			return false;
		}
		if (frm.doc.editorial_state !== "Approved") {
			return false;
		}
		// The product behind the listing needs approval again: preparing would be refused.
		if (frm.doc.product_approval_current !== undefined && !truthy(frm.doc.product_approval_current)) {
			return false;
		}
		return truthy(frm.doc.approval_current);
	}

	function deskUser() {
		return {
			name: root.frappe.session.user,
			roles: root.frappe.user_roles || [],
		};
	}

	function onRequestingListing(listingName, services) {
		if (!services || typeof services.currentRoute !== "function") {
			return false;
		}
		var route = services.currentRoute() || [];
		return route[0] === "Form" && route[1] === "PIM Listing" && route[2] === listingName;
	}

	function requestSnapshot(frm, generation, listingName, services) {
		if (!frm || frm._pimSnapshotBusy || !services) {
			return;
		}
		if (generation !== frm._pimSnapshotGeneration) {
			return;
		}
		var actor = typeof services.user === "function" ? services.user() : null;
		if (!canShow(frm, actor)) {
			if (
				frm.doc &&
				frm.doc.name === listingName &&
				typeof frm.is_dirty === "function" &&
				frm.is_dirty() &&
				typeof services.msgprint === "function"
			) {
				services.msgprint(translate("Save the Listing before preparing a catalogue snapshot."));
			}
			return;
		}
		if (!frm.doc || frm.doc.name !== listingName || !onRequestingListing(listingName, services)) {
			return;
		}
		frm._pimSnapshotBusy = true;
		services.call({
			method: METHOD,
			type: "POST",
			args: { listing: listingName },
			callback: function (response) {
				frm._pimSnapshotBusy = false;
				if (generation !== frm._pimSnapshotGeneration) {
					return;
				}
				if (!frm.doc || frm.doc.name !== listingName || !onRequestingListing(listingName, services)) {
					return;
				}
				var name = response && response.message && response.message.name;
				if (name) {
					services.route("Form", "PIM Publication Snapshot", name);
				}
			},
			error: function () {
				frm._pimSnapshotBusy = false;
			},
		});
	}

	function deskServices() {
		return {
			user: deskUser,
			call: root.frappe.call,
			route: root.frappe.set_route,
			msgprint: root.frappe.msgprint,
			currentRoute: function () {
				return typeof root.frappe.get_route === "function" ? root.frappe.get_route() : [];
			},
		};
	}

	function suppressHistoryCreate(frm) {
		if (!frm || !frm.dashboard || !frm.dashboard.links_area || !frm.dashboard.links_area.body) {
			return;
		}
		var selector = HISTORY_DOCTYPES.map(function (doctype) {
			return '.btn-new[data-doctype="' + doctype + '"]';
		}).join(", ");
		var matches = frm.dashboard.links_area.body.find(selector);
		if (matches && typeof matches.remove === "function") {
			matches.remove();
		}
	}

	function guardHistoryCreate(frm) {
		if (!frm || !frm.dashboard || frm._pimHistoryGuard || typeof frm.dashboard.after_refresh !== "function") {
			return;
		}
		var dashboard = frm.dashboard;
		var original = dashboard.after_refresh;
		dashboard.after_refresh = function () {
			var result = original.apply(dashboard, arguments);
			suppressHistoryCreate(frm);
			return result;
		};
		frm._pimHistoryGuard = true;
	}

	function mount(frm) {
		frm._pimSnapshotGeneration = (frm._pimSnapshotGeneration || 0) + 1;
		suppressHistoryCreate(frm);
		guardHistoryCreate(frm);
		var services = deskServices();
		if (!canShow(frm, services.user())) {
			return;
		}
		var generation = frm._pimSnapshotGeneration;
		var listingName = frm.doc.name;
		frm.add_custom_button(
			translate("Prepare catalogue snapshot"),
			function () {
				requestSnapshot(frm, generation, listingName, services);
			},
			translate(PREPARATION_GROUP)
		);
	}

	return {
		method: METHOD,
		preparationGroup: PREPARATION_GROUP,
		historyDoctypes: HISTORY_DOCTYPES,
		isPreparer: isPreparer,
		canShow: canShow,
		suppressHistoryCreate: suppressHistoryCreate,
		mount: mount,
		requestSnapshot: requestSnapshot,
	};
});
