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
};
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
	api.requestSnapshot(frm, 1, frm.doc.name, {
		call(options) {
			calls.push(options);
			options.callback({ message: { name: "PIM-SNAP-00009" } });
		},
		route() {
			routes.push(Array.from(arguments));
		},
	});
	assert.equal(calls.length, 1);
	assert.equal(calls[0].method, api.method);
	assert.equal(calls[0].type, "POST");
	assert.deepEqual(calls[0].args, { listing: "PIM-LIST-00001" });
	assert.deepEqual(routes, [["Form", "PIM Publication Snapshot", "PIM-SNAP-00009"]]);
	assert.equal(frm._pimSnapshotBusy, false);
});

test("a second click does nothing while the first request is in flight", () => {
	const frm = form();
	let calls = 0;
	api.requestSnapshot(frm, 1, frm.doc.name, {
		call() {
			calls += 1;
		},
		route() {},
	});
	api.requestSnapshot(frm, 1, frm.doc.name, {
		call() {
			calls += 1;
		},
		route() {},
	});
	assert.equal(calls, 1);
	assert.equal(frm._pimSnapshotBusy, true);
});

test("an error restores the button and a late response does not route", () => {
	const frm = form();
	let failed;
	api.requestSnapshot(frm, 1, frm.doc.name, {
		call(options) {
			failed = options;
		},
		route() {
			throw new Error("error must not route");
		},
	});
	failed.error();
	assert.equal(frm._pimSnapshotBusy, false);

	const routes = [];
	let late;
	api.requestSnapshot(frm, 1, "PIM-LIST-00001", {
		call(options) {
			late = options;
		},
		route() {
			routes.push(Array.from(arguments));
		},
	});
	frm._pimSnapshotGeneration = 2;
	late.callback({ message: { name: "PIM-SNAP-00009" } });
	assert.deepEqual(routes, []);
	frm._pimSnapshotGeneration = 3;
	let switched;
	api.requestSnapshot(frm, 3, "PIM-LIST-00001", {
		call(options) {
			switched = options;
		},
		route() {
			routes.push(Array.from(arguments));
		},
	});
	frm.doc.name = "PIM-LIST-00002";
	switched.callback({ message: { name: "PIM-SNAP-00010" } });
	assert.deepEqual(routes, []);
	assert.equal(frm._pimSnapshotBusy, false);
});

test("refresh wires the Publication button for an allowed Listing", () => {
	buttons.length = 0;
	const frm = form();
	registered["PIM Listing"].refresh(frm);
	assert.equal(buttons.length, 1);
	assert.equal(buttons[0].label, "Prepare catalogue snapshot");
	assert.equal(buttons[0].group, "Publication");
	buttons.length = 0;
	const viewerForm = form();
	global.frappe.session.user = "viewer@example.com";
	global.frappe.user_roles = ["PIM Viewer"];
	registered["PIM Listing"].refresh(viewerForm);
	assert.equal(buttons.length, 0);
});
