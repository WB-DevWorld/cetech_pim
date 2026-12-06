// 0.20.4: a PIM form saved right after a pick in a box waits for the pick to be checked (readiness
// note of 5 Dec 2026, item 11). A family's first save said "In Family Attributes, Attribute is
// required in every row" though the row showed the attribute; the second save went through.

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

// Frappe's form events, as `script_manager.js` keeps them: by record type, then by event.
const handlers = {};
global.frappe = {
	request: { ajax_count: 0, waiting_for_ajax: [] },
	ui: {
		form: {
			on(doctype, event, handler) {
				handlers[doctype] = handlers[doctype] || {};
				(handlers[doctype][event] = handlers[doctype][event] || []).push(handler);
			},
		},
	},
};

const waits = require("../../public/js/pim_save_waits.js");
const root = path.join(__dirname, "..", "..");

// As Frappe's request.js does when the last open request closes.
function closeRequest() {
	frappe.request.ajax_count -= 1;
	if (!frappe.request.ajax_count) {
		const waiting = frappe.request.waiting_for_ajax;
		frappe.request.waiting_for_ajax = [];
		waiting.forEach((fn) => fn());
	}
}

// A pick in a link box as Frappe's link.js makes it: the request is open at once, and the value is
// written into the row only once the answer is in, a few promise steps after the request closes.
function pick(row, fieldname, value, ms) {
	frappe.request.ajax_count += 1;
	return new Promise((resolve) => setTimeout(resolve, ms)).then(() => {
		const answer = Promise.resolve({ name: value });
		closeRequest();
		return answer
			.then((response) => response.name)
			.then((name) => Promise.resolve())
			.then(() => {
				row[fieldname] = value;
			});
	});
}

// Frappe's save: the form's validate events, one after the other, then the check of required boxes.
async function save(doctype, row) {
	for (const handler of (handlers[doctype] && handlers[doctype].validate) || []) {
		const out = handler({ doctype });
		if (out && out.then) await out;
	}
	return row.attribute ? "saved" : "Missing Fields: In Family Attributes, Attribute is required in every row.";
}

function form(doctype, module) {
	return { doctype, meta: { name: doctype, module } };
}

test("every form is looked at as it is made; only a PIM form gets the wait, once", () => {
	assert.equal(handlers["*"].setup.length, 1);
	handlers["*"].setup[0](form("PIM Product Family", "PIM"));
	handlers["*"].setup[0](form("PIM Product Family", "PIM"));
	assert.equal(handlers["PIM Product Family"].validate.length, 1);
	handlers["*"].setup[0](form("Item", "Stock"));
	handlers["*"].setup[0](form("Bridge Store Connection", "Commerce Bridge"));
	assert.equal(handlers.Item, undefined);
	assert.equal(handlers["Bridge Store Connection"], undefined);
	assert.equal(waits.watch(null), false);
	assert.equal(waits.watch({ doctype: "PIM SKU" }), false);
});

test("a save pressed before the pick is checked waits for it, and goes through", async () => {
	handlers["*"].setup[0](form("PIM Product Family", "PIM"));
	const row = { attribute: null };
	const picked = pick(row, "attribute", "CHECK Material", 40);
	// Save is pressed while the pick is being checked.
	assert.equal(await save("PIM Product Family", row), "saved");
	assert.equal(row.attribute, "CHECK Material");
	await picked;
});

test("without the wait, the same save is the fault seen on 4 December", async () => {
	const row = { attribute: null };
	const picked = pick(row, "attribute", "CHECK Material", 40);
	assert.match(await save("A form with no wait", row), /Attribute is required in every row/);
	await picked;
	// The second save goes through, as it did on the live site.
	assert.equal(await save("A form with no wait", row), "saved");
});

test("with nothing open, the save goes on at once", async () => {
	frappe.request.ajax_count = 0;
	const started = Date.now();
	await waits.settle();
	assert.ok(Date.now() - started < 200);
});

test("an answer that opens another request is waited for too", async () => {
	const row = { attribute: null, unit: null };
	frappe.request.ajax_count += 1;
	setTimeout(() => {
		// The first answer fetches a second value before it closes.
		frappe.request.ajax_count += 1;
		closeRequest();
		setTimeout(() => {
			row.attribute = "Volume";
			row.unit = "Litre";
			closeRequest();
		}, 20);
	}, 20);
	await waits.settle();
	assert.deepEqual(row, { attribute: "Volume", unit: "Litre" });
	assert.equal(frappe.request.ajax_count, 0);
});

test("a request that never closes holds the save back at most ten seconds", async (t) => {
	t.mock.timers.enable({ apis: ["setTimeout"] });
	frappe.request.ajax_count = 1;
	let settled = false;
	const waiting = waits.settle().then(() => {
		settled = true;
	});
	t.mock.timers.tick(9999);
	await Promise.resolve();
	assert.equal(settled, false);
	t.mock.timers.tick(1);
	await waiting;
	assert.equal(settled, true);
	assert.equal(waits.waitLimitMs, 10000);
	frappe.request.ajax_count = 0;
	frappe.request.waiting_for_ajax = [];
});

test("the script is loaded on every page of the desk, after the form guidance", () => {
	const hooks = fs.readFileSync(path.join(root, "hooks.py"), "utf8");
	assert.match(
		hooks,
		/app_include_js = \[[^\]]*"\/assets\/cetech_pim\/js\/pim_value_row\.js",\s*(#[^\n]*\n\s*)?"\/assets\/cetech_pim\/js\/pim_save_waits\.js",\s*\]/
	);
	const source = fs.readFileSync(path.join(root, "public", "js", "pim_save_waits.js"), "utf8");
	// It sets no value and saves nothing.
	assert.doesNotMatch(source, /set_value|\.save\(|frappe\.call|xcall/);
});
