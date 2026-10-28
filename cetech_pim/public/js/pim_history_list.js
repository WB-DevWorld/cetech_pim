// History lists stay read-only in the desk.
// Create permission remains for the gated Listing preparation method.
// This script does not remove that permission and does not create a row.

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) {
		module.exports = api;
	}
	if (root.frappe) {
		root.frappe.listview_settings = root.frappe.listview_settings || {};
		api.doctypes.forEach(function (doctype) {
			root.frappe.listview_settings[doctype] = api.settingsFor(doctype);
		});
	}
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	var DOCTYPES = ["PIM Publication Snapshot", "PIM Sync Log"];

	function notice(doctype) {
		if (doctype === "PIM Sync Log") {
			return "Sync log rows are written by local preparation. This list does not create one.";
		}
		return "Prepare a catalogue snapshot from the Listing. This list does not create one.";
	}

	function blockGenericCreate(listview) {
		if (listview && listview.page && typeof listview.page.clear_primary_action === "function") {
			listview.page.clear_primary_action();
		}
	}

	function settingsFor(doctype) {
		return {
			onload: blockGenericCreate,
			refresh: blockGenericCreate,
			primary_action: function () {
				var message = notice(doctype);
				if (root.frappe && typeof root.frappe.msgprint === "function") {
					var text = typeof root.__ === "function" ? root.__(message) : message;
					root.frappe.msgprint(text);
				}
				return { blocked: true, doctype: doctype, message: message };
			},
		};
	}

	return {
		doctypes: DOCTYPES,
		notice: notice,
		blockGenericCreate: blockGenericCreate,
		settingsFor: settingsFor,
	};
});
