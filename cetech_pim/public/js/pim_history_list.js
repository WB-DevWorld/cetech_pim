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
			return "Sync log rows are written by local preparation, and by the store app when a store confirms a change. This list does not create one.";
		}
		return "Prepare a catalogue snapshot from the Listing. This list does not create one.";
	}

	function blockGenericCreate(listview) {
		if (!listview) {
			return;
		}
		// Frappe v16.52.0 draws Add whenever listview.can_create is true, including
		// after a selection is cleared. This list view does not offer that action.
		// The server create permission is left as it is.
		listview.can_create = false;
		if (listview.page && typeof listview.page.clear_primary_action === "function") {
			listview.page.clear_primary_action();
		}
		if (listview.$no_result && typeof listview.$no_result.find === "function") {
			var button = listview.$no_result.find(".btn-new-doc");
			if (button && typeof button.remove === "function") {
				button.remove();
			}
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
