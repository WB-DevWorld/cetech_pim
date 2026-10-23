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
		return truthy(frm.doc.approval_current);
	}

	function deskUser() {
		return {
			name: root.frappe.session.user,
			roles: root.frappe.user_roles || [],
		};
	}

	function requestSnapshot(frm, generation, listingName, services) {
		if (!frm || frm._pimSnapshotBusy) {
			return;
		}
		if (!frm.doc || frm.doc.name !== listingName) {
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
				if (!frm.doc || frm.doc.name !== listingName) {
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

	function mount(frm) {
		frm._pimSnapshotGeneration = (frm._pimSnapshotGeneration || 0) + 1;
		if (!canShow(frm, deskUser())) {
			return;
		}
		var generation = frm._pimSnapshotGeneration;
		var listingName = frm.doc.name;
		frm.add_custom_button(
			translate("Prepare catalogue snapshot"),
			function () {
				requestSnapshot(frm, generation, listingName, {
					call: root.frappe.call,
					route: root.frappe.set_route,
				});
			},
			translate("Publication")
		);
	}

	return {
		method: METHOD,
		isPreparer: isPreparer,
		canShow: canShow,
		mount: mount,
		requestSnapshot: requestSnapshot,
	};
});
