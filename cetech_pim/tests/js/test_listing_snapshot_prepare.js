const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const registered = {};
const buttons = [];
global.frappe = {
	session: { user: "Administrator" },
	user_roles: ["System Manager", "PIM Manager"],
	ui: {
		form: {
			on(doctype, events) {
				registered[doctype] = events;
			},
		},
	},
	call() {
		throw new Error("unexpected desk call");
	},
	set_route() {
		throw new Error("unexpected route");
	},
	get_route() {
		return activeRoute.slice();
	},
	msgprint() {
		throw new Error("unexpected message");
	},
};
let activeRoute = ["Form", "PIM Listing", "PIM-LIST-00001"];
global.__ = function (text) {
	return text;
};

const api = require("../../public/js/pim_listing_snapshot.js");
const hooks = fs.readFileSync(path.resolve(__dirname, "..", "..", "hooks.py"), "utf8");

function form(overrides) {
	const doc = Object.assign(
		{
			name: "PIM-LIST-00001",
			listing_readiness: "Ready",
			editorial_state: "Approved",
			approval_current: 1,
		},
		overrides || {}
	);
	return {
		doc: doc,
		is_new() {
			return false;
		},
		is_dirty() {
			return false;
		},
		add_custom_button(label, handler, group) {
			buttons.push({ label: label, handler: handler, group: group });
		},
	};
}

function user(name, roles) {
	return { name: name, roles: roles };
}

function servicesFor(frm, extras) {
	return Object.assign(
		{
			user() {
				return user("Administrator", ["System Manager", "PIM Manager"]);
			},
			currentRoute() {
				return ["Form", "PIM Listing", frm.doc.name];
			},
			msgprint() {},
			route() {},
			call() {},
		},
		extras || {}
	);
}

function restorePreparer() {
	global.frappe.session.user = "Administrator";
	global.frappe.user_roles = ["System Manager", "PIM Manager"];
	activeRoute = ["Form", "PIM Listing", "PIM-LIST-00001"];
}

test("hooks register the Listing preparation script", () => {
	assert.match(hooks, /"PIM Listing": "public\/js\/pim_listing_snapshot\.js"/);
	assert.match(
		hooks,
		/"PIM WooCommerce Publication Profile": "public\/js\/woocommerce_publication_profile\.js"/
	);
	assert.match(hooks, /"PIM WooCommerce Plan Snapshot": "public\/js\/woocommerce_plan_snapshot\.js"/);
	assert.equal(typeof registered["PIM Listing"].refresh, "function");
});

test("the button is limited to a saved clean approved preparer", () => {
	const ready = form();
	assert.equal(api.canShow(ready, user("Administrator", [])), true);
	assert.equal(api.canShow(ready, user("pim.manager@example.com", ["PIM Manager"])), true);
	assert.equal(api.canShow(ready, user("sys@example.com", ["System Manager"])), true);
	assert.equal(api.canShow(ready, user("ed@example.com", ["PIM Editor"])), false);
	assert.equal(api.canShow(ready, user("re@example.com", ["PIM Reviewer"])), false);
	assert.equal(api.canShow(ready, user("vi@example.com", ["PIM Viewer"])), false);
	assert.equal(api.canShow(form({ listing_readiness: "Not Ready" }), user("Administrator", [])), false);
	assert.equal(api.canShow(form({ editorial_state: "Reviewed" }), user("Administrator", [])), false);
	assert.equal(api.canShow(form({ approval_current: 0 }), user("Administrator", [])), false);
	// The product behind the listing needs approval again: preparing would be refused, so no button.
	assert.equal(api.canShow(form({ product_approval_current: 0 }), user("Administrator", [])), false);
	assert.equal(api.canShow(form({ product_approval_current: 1 }), user("Administrator", [])), true);
	const dirty = form();
	dirty.is_dirty = function () {
		return true;
	};
	assert.equal(api.canShow(dirty, user("Administrator", [])), false);
	const unsaved = form();
	unsaved.is_new = function () {
		return true;
	};
	assert.equal(api.canShow(unsaved, user("Administrator", [])), false);
});

test("the click posts only the Listing name and routes the returned snapshot", () => {
	const frm = form();
	frm._pimSnapshotGeneration = 1;
	const calls = [];
	const routes = [];
	api.requestSnapshot(
		frm,
		1,
		frm.doc.name,
		servicesFor(frm, {
			call(options) {
				calls.push(options);
				options.callback({ message: { name: "PIM-SNAP-00009" } });
			},
			route() {
				routes.push(Array.from(arguments));
			},
		})
	);
	assert.equal(calls.length, 1);
	assert.equal(calls[0].method, api.method);
	assert.equal(calls[0].type, "POST");
	assert.deepEqual(calls[0].args, { listing: "PIM-LIST-00001" });
	assert.deepEqual(routes, [["Form", "PIM Publication Snapshot", "PIM-SNAP-00009"]]);
	assert.equal(frm._pimSnapshotBusy, false);
});

test("a second click does nothing while the first request is in flight", () => {
	const frm = form();
	frm._pimSnapshotGeneration = 1;
	let calls = 0;
	api.requestSnapshot(
		frm,
		1,
		frm.doc.name,
		servicesFor(frm, {
			call() {
				calls += 1;
			},
		})
	);
	api.requestSnapshot(
		frm,
		1,
		frm.doc.name,
		servicesFor(frm, {
			call() {
				calls += 1;
			},
		})
	);
	assert.equal(calls, 1);
	assert.equal(frm._pimSnapshotBusy, true);
});

test("an error restores the button and a late response does not route", () => {
	const frm = form();
	frm._pimSnapshotGeneration = 1;
	let failed;
	api.requestSnapshot(
		frm,
		1,
		frm.doc.name,
		servicesFor(frm, {
			call(options) {
				failed = options;
			},
			route() {
				throw new Error("error must not route");
			},
		})
	);
	failed.error();
	assert.equal(frm._pimSnapshotBusy, false);

	const routes = [];
	let late;
	frm._pimSnapshotGeneration = 1;
	api.requestSnapshot(
		frm,
		1,
		"PIM-LIST-00001",
		servicesFor(frm, {
			call(options) {
				late = options;
			},
			route() {
				routes.push(Array.from(arguments));
			},
		})
	);
	frm._pimSnapshotGeneration = 2;
	late.callback({ message: { name: "PIM-SNAP-00009" } });
	assert.deepEqual(routes, []);
	frm._pimSnapshotGeneration = 3;
	let switched;
	api.requestSnapshot(
		frm,
		3,
		"PIM-LIST-00001",
		servicesFor(frm, {
			call(options) {
				switched = options;
			},
			route() {
				routes.push(Array.from(arguments));
			},
		})
	);
	frm.doc.name = "PIM-LIST-00002";
	switched.callback({ message: { name: "PIM-SNAP-00010" } });
	assert.deepEqual(routes, []);
	assert.equal(frm._pimSnapshotBusy, false);
});

test("refresh wires local preparation for an allowed Listing", () => {
	buttons.length = 0;
	const frm = form();
	registered["PIM Listing"].refresh(frm);
	assert.equal(buttons.length, 1);
	assert.equal(buttons[0].label, "Prepare catalogue snapshot");
	assert.equal(buttons[0].group, "Local preparation");
	buttons.length = 0;
	const viewerForm = form();
	global.frappe.session.user = "viewer@example.com";
	global.frappe.user_roles = ["PIM Viewer"];
	registered["PIM Listing"].refresh(viewerForm);
	assert.equal(buttons.length, 0);
});

test("the registered button posts a clean Listing and routes the snapshot", () => {
	buttons.length = 0;
	restorePreparer();
	const calls = [];
	const routes = [];
	global.frappe.call = function (options) {
		calls.push(options);
		options.callback({ message: { name: "PIM-SNAP-00009" } });
	};
	global.frappe.set_route = function () {
		routes.push(Array.from(arguments));
	};
	const frm = form();
	registered["PIM Listing"].refresh(frm);
	buttons[0].handler();
	assert.equal(calls.length, 1);
	assert.equal(calls[0].type, "POST");
	assert.deepEqual(calls[0].args, { listing: "PIM-LIST-00001" });
	assert.deepEqual(routes, [["Form", "PIM Publication Snapshot", "PIM-SNAP-00009"]]);
	assert.equal(frm._pimSnapshotBusy, false);
});

test("a clean render followed by a dirty click sends no request", () => {
	buttons.length = 0;
	restorePreparer();
	const calls = [];
	const messages = [];
	global.frappe.call = function (options) {
		calls.push(options);
	};
	global.frappe.msgprint = function (message) {
		messages.push(message);
	};
	global.frappe.set_route = function () {
		throw new Error("dirty click must not route");
	};
	const frm = form();
	registered["PIM Listing"].refresh(frm);
	assert.equal(buttons.length, 1);
	frm.is_dirty = function () {
		return true;
	};
	buttons[0].handler();
	assert.equal(calls.length, 0);
	assert.deepEqual(messages, ["Save the Listing before preparing a catalogue snapshot."]);
	assert.notEqual(frm._pimSnapshotBusy, true);
});

test("a late success does not route after Desk leaves the requesting Listing", () => {
	buttons.length = 0;
	restorePreparer();
	let pending;
	const routes = [];
	global.frappe.call = function (options) {
		pending = options;
	};
	global.frappe.set_route = function () {
		routes.push(Array.from(arguments));
	};
	const frm = form();
	activeRoute = ["Form", "PIM Listing", frm.doc.name];
	registered["PIM Listing"].refresh(frm);
	buttons[0].handler();
	assert.equal(typeof pending, "object");
	activeRoute = ["Form", "PIM Product Model", "PIM-MODEL-00001"];
	pending.callback({ message: { name: "PIM-SNAP-00011" } });
	assert.deepEqual(routes, []);
	assert.equal(frm.doc.name, "PIM-LIST-00001");
	assert.equal(frm._pimSnapshotBusy, false);

	buttons.length = 0;
	activeRoute = ["Form", "PIM Listing", frm.doc.name];
	registered["PIM Listing"].refresh(frm);
	buttons[0].handler();
	activeRoute = ["Form", "PIM Listing", "PIM-LIST-00002"];
	pending.callback({ message: { name: "PIM-SNAP-00012" } });
	assert.deepEqual(routes, []);
	assert.equal(frm.doc.name, "PIM-LIST-00001");

	buttons.length = 0;
	activeRoute = ["Form", "PIM Listing", frm.doc.name];
	registered["PIM Listing"].refresh(frm);
	const generation = frm._pimSnapshotGeneration;
	buttons[0].handler();
	registered["PIM Listing"].refresh(frm);
	assert.notEqual(frm._pimSnapshotGeneration, generation);
	pending.callback({ message: { name: "PIM-SNAP-00013" } });
	assert.deepEqual(routes, []);
});

test("history connections lose a generic New action after dashboard refresh", () => {
	const removed = [];
	const frm = form();
	frm.dashboard = {
		links_area: {
			body: {
				find(selector) {
					return {
						remove() {
							removed.push(selector);
						},
					};
				},
			},
		},
		after_refresh() {},
	};
	api.mount(frm);
	assert.equal(removed.length, 1);
	assert.match(removed[0], /PIM Publication Snapshot/);
	assert.match(removed[0], /PIM Sync Log/);
	frm.dashboard.after_refresh();
	assert.equal(removed.length, 2);
	api.mount(frm);
	assert.equal(frm._pimHistoryGuard, true);
	assert.equal(removed.length, 3);
});
