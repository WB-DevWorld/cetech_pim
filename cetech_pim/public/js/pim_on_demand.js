// Windows whose files are loaded when somebody first opens them, not on every page of the Desk.
//
// Every page loads the files in hooks.app_include_js, and the page check in CETECH-ERPNext
// (sites/page_check/check.js) holds our part of them to 60 KB. A window that few people open does not
// belong there. It gets a stand-in here with the same name and the same promise: the first press loads
// the real files, which take the stand-in's place, and opens the window.

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) module.exports = api;
	if (!root.pimGoogleChooser) root.pimGoogleChooser = api.googleChooser;
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	var CHOOSER = ["/assets/cetech_pim/js/pim_google_chooser.js", "/assets/cetech_pim/css/pim_google_chooser.css"];

	var googleChooser = {
		// The same as pimGoogleChooser.open: the choice, or null when nothing was chosen.
		open: function (options) {
			return root.frappe.require(CHOOSER).then(function () {
				if (root.pimGoogleChooser !== googleChooser) return root.pimGoogleChooser.open(options);
				// Frappe goes on also where a file did not arrive, and asks for it again the next time.
				root.frappe.show_alert({
					message: root.__("The window did not open. Check the connection and press again."),
					indicator: "orange",
				});
				return null;
			});
		},
	};

	return { googleChooser: googleChooser, CHOOSER: CHOOSER };
});
