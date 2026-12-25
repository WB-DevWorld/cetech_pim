const test = require("node:test");
const assert = require("node:assert/strict");

const counts = require("../../public/js/pim_use_counts.js");
const things = { pages: ["pim-home"], workspaces: ["Product Information Management"], reports: ["PIM AI Answers"], records: ["PIM Listing"] };

// A button as the page has it: `inside` are the selectors that are true of something around it.
function button(text, inside) {
	const self = {
		textContent: text,
		closest: (selectors) => (selectors.split(", ").some((one) => ["button", ...inside].includes(one)) ? self : null),
	};
	return self;
}

test("a route gives our own page, and never the name of a record", () => {
	assert.deepEqual(counts.place(["pim-home"], things), ["Page", "pim-home", ""]);
	assert.deepEqual(counts.place(["pim-home", "product", "PIM-PM-00001"], things), ["Page", "pim-home", "product"]);
	assert.deepEqual(counts.place(["pim-home", "PIM-PM-00001"], things), ["Page", "pim-home", ""]);
	assert.deepEqual(counts.place(["Form", "PIM Listing", "PIM-LST-1"], things), ["Form", "PIM Listing", ""]);
	assert.deepEqual(counts.place(["List", "PIM Listing", "List"], things), ["List", "PIM Listing", ""]);
	assert.deepEqual(counts.place(["query-report", "PIM AI Answers"], things), ["Report", "PIM AI Answers", ""]);
	assert.deepEqual(counts.place(["Workspaces", "Product Information Management"], things), ["Page", "Product Information Management", ""]);
	for (const route of [["Form", "Sales Invoice", "S-1"], ["List", "Item"], ["query-report", "General Ledger"], [""], [], null]) {
		assert.equal(counts.place(route, things), null);
	}
	assert.equal(counts.place(["pim-home"], undefined), null);
});

test("a button on a page or in a window counts; the menu and what a person picks do not", () => {
	assert.equal(counts.words(button("  Add a\n product ", [".page-container"])), "Add a product");
	assert.equal(counts.words(button("Save", [".modal"])), "Save");
	assert.equal(counts.words(button("Save", [])), "");
	assert.equal(counts.words(button("Red", [".page-container", ".pim-chip"])), "");
	assert.equal(counts.words(button("x".repeat(61), [".page-container"])), "");
	assert.equal(counts.words(null), "");
});

test("a minute of use goes in one call, and a call that fails shows nothing", async () => {
	const calls = [];
	let route = ["pim-home"];
	globalThis.frappe = { boot: { pim_counted_things: things }, csrf_token: "t", get_route: () => route };
	globalThis.fetch = (address, options) => {
		calls.push(JSON.parse(JSON.parse(options.body).used));
		assert.equal(options.keepalive, true);
		return Promise.reject(new Error("the line is down"));
	};
	try {
		counts.opened();
		counts.opened();
		route = ["pim-home", "products"];
		counts.opened();
		counts.pressed({ target: button("Show more", [".page-container"]) });
		counts.pressed({ target: button("Show more", [".page-container"]) });
		counts.send();
		counts.send();
		await new Promise((done) => setImmediate(done));
		assert.deepEqual(calls, [[["Page", "pim-home", "", 1], ["Page", "pim-home", "products", 1], ["Button", "pim-home", "Show more", 2]]]);
	} finally {
		delete globalThis.frappe;
		delete globalThis.fetch;
	}
});

test("counting that goes wrong does not reach the page", () => {
	const heard = {};
	globalThis.frappe = { router: { on: (name, work) => (heard[name] = work) }, get_route: () => { throw new Error("no route"); } };
	globalThis.document = { visibilityState: "hidden", addEventListener: (name, work) => (heard[name] = work) };
	try {
		counts.start();
		for (const name of ["change", "click", "visibilitychange"]) assert.doesNotThrow(() => heard[name]({}));
	} finally {
		delete globalThis.frappe;
		delete globalThis.document;
	}
});
