// A PIM form saved right after a pick in a box waits for the pick to be checked (0.20.4).
//
// On 4 Dec 2026 a family's first save said "Missing Fields ... In Family Attributes, Attribute is
// required in every row" though the row showed the attribute; Save was pressed about a second after
// the pick, and the second save went through (readiness note of 5 Dec 2026, item 11). Frappe writes
// a value picked in a link box into the record only once the server has checked it
// (`controls/link.js`, `validate_link_and_fetch`), and its save checks the required boxes of the
// record at once unless a `validate` script of the form returns something to wait for
// (`script_manager.js`, `trigger`; `form.js`, `validate_and_save`). A form with no such script, like
// the family's, is checked before the answer is in. Same in Frappe 16.52 and 16.60.2.
//
// For the PIM's own forms only, the save now waits until no request to the server is open, then
// checks. It waits at most WAIT_LIMIT_MS; after that the save goes on as Frappe's would. Nothing else
// changes: no value is set and nothing is saved here. Other apps' forms are left as they are.

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) {
		module.exports = api;
	}
	root.pimSaveWaits = api;
	if (root.frappe && root.frappe.ui && root.frappe.ui.form && root.frappe.ui.form.on) {
		// "setup" runs once for every form as it is made; only a PIM form is given the wait.
		root.frappe.ui.form.on("*", "setup", function (frm) {
			api.watch(frm);
		});
	}
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	var MODULE = "PIM";
	var WAIT_LIMIT_MS = 10000;
	var ROUNDS = 5;
	var watched = {};

	function later(fn, ms) {
		return (root.setTimeout || setTimeout)(fn, ms || 0);
	}

	function cancel(handle) {
		(root.clearTimeout || clearTimeout)(handle);
	}

	// Resolves once no request to the server is open. Each round first lets the answers already in
	// write their values (they do so just after the request closes), then looks again.
	function settle(request) {
		request = request || (root.frappe && root.frappe.request);
		return new Promise(function (resolve) {
			var done = false;
			var limit = null;
			function finish() {
				if (done) return;
				done = true;
				if (limit !== null) cancel(limit);
				resolve();
			}
			function look(round) {
				if (done) return;
				if (!request || !request.ajax_count || round >= ROUNDS) {
					finish();
					return;
				}
				request.waiting_for_ajax = request.waiting_for_ajax || [];
				request.waiting_for_ajax.push(function () {
					later(function () {
						look(round + 1);
					});
				});
			}
			limit = later(finish, WAIT_LIMIT_MS);
			later(function () {
				look(0);
			});
		});
	}

	function isPimForm(frm) {
		return Boolean(frm && frm.meta && frm.meta.module === MODULE && frm.doctype);
	}

	// Gives a PIM form the wait before its save, once for each record type.
	function watch(frm) {
		if (!isPimForm(frm)) return false;
		if (watched[frm.doctype]) return true;
		watched[frm.doctype] = true;
		root.frappe.ui.form.on(frm.doctype, "validate", function () {
			return settle();
		});
		return true;
	}

	return {
		module: MODULE,
		waitLimitMs: WAIT_LIMIT_MS,
		settle: settle,
		watch: watch,
		isPimForm: isPimForm,
	};
});
