// What is used, counted without names (D67; services/use_counts.py): which page, list, form, report
// or button of ours, and how often. Never which record, and never what was typed. A minute of use
// goes in one call that nothing waits for, and a call that fails is forgotten.

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) module.exports = api;
	if (root.document && root.frappe && root.frappe.router && root.frappe.router.on) api.start();
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	var METHOD = "/api/method/cetech_pim.services.use_counts.add";
	var WAIT = 60000;
	var waiting = {};
	var last = "";
	var timer = null;

	// Our own page a route opens, as [kind, name, part], or null. The name of a record is in the
	// route too: it is left there.
	function place(route, things) {
		if (!route || !things) return null;
		var name = route[1];
		if (route[0] === "Workspaces") return has(things.workspaces, name) ? ["Page", name, ""] : null;
		if (route[0] === "List" || route[0] === "Tree") return has(things.records, name) ? ["List", name, ""] : null;
		if (route[0] === "Form") return has(things.records, name) ? ["Form", name, ""] : null;
		if (route[0] === "query-report") return has(things.reports, name) ? ["Report", name, ""] : null;
		if (!has(things.pages, route[0])) return null;
		return ["Page", route[0], /^[a-z]+(-[a-z]+)*$/.test(name || "") ? name : ""];
	}

	function has(list, name) {
		return (list || []).indexOf(name) !== -1;
	}

	// The words on the button that was pressed, in English, or "". What a person picks (a colour, a
	// kind) is an answer and no button, and so is not counted.
	function words(target) {
		var button = target && target.closest && target.closest("button, a.btn, .dropdown-item");
		if (!button || !button.closest(".page-container, .modal")) return "";
		if (button.closest(".pim-chip, .pim-pick, .awesomplete, .datatable")) return "";
		var text = String(button.textContent || "").replace(/\s+/g, " ").trim();
		if (!text || text.length > 60) return "";
		var messages = (root.frappe && root.frappe._messages) || {};
		if (root.frappe && root.frappe.boot && !/^en/.test(root.frappe.boot.lang || "en")) {
			text = Object.keys(messages).find(function (key) { return messages[key] === text; }) || text;
		}
		return text;
	}

	function add(kind, what, detail) {
		var key = JSON.stringify([kind, what, detail]);
		waiting[key] = (waiting[key] || 0) + 1;
		if (!timer) timer = root.setTimeout(send, WAIT);
	}

	function things() {
		return root.frappe.boot && root.frappe.boot.pim_counted_things;
	}

	function opened() {
		var route = root.frappe.get_route() || [];
		var now = route.join("/");
		if (now === last) return;
		last = now;
		var where = place(route, things());
		if (where) add(where[0], where[1], where[2]);
	}

	function pressed(event) {
		var where = place(root.frappe.get_route() || [], things());
		var text = where && words(event.target);
		if (text) add("Button", where[1], text);
	}

	function send() {
		root.clearTimeout(timer);
		timer = null;
		var used = Object.keys(waiting).map(function (key) { return JSON.parse(key).concat(waiting[key]); });
		waiting = {};
		if (!used.length) return;
		// Not frappe.call: that would show a message when the line is down.
		root.fetch(METHOD, {
			method: "POST",
			credentials: "same-origin",
			keepalive: true,
			headers: { "Content-Type": "application/json", "X-Frappe-CSRF-Token": root.frappe.csrf_token || "" },
			body: JSON.stringify({ used: JSON.stringify(used) }),
		}).catch(function () {});
	}

	// Counting that goes wrong must not stop the page it counts.
	function safely(work) {
		return function (event) {
			try {
				work(event);
			} catch (error) {
				// Nothing to do: this use is not counted.
			}
		};
	}

	function start() {
		root.frappe.router.on("change", safely(opened));
		root.document.addEventListener("click", safely(pressed), true);
		root.document.addEventListener("visibilitychange", safely(function () {
			if (root.document.visibilityState === "hidden") send();
		}));
	}

	return { place: place, words: words, opened: opened, pressed: pressed, send: send, start: start };
});
