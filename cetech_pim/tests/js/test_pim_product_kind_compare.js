const test = require("node:test");
const assert = require("node:assert/strict");

const api = require("../../public/js/pim_product_kind_compare.js");

function form(doc, isNew) {
	const added = [];
	return {
		doc,
		doctype: "PIM Product Family",
		added,
		is_new: () => isNew,
		add_custom_button: (label, press) => added.push({ label, press }),
	};
}

function desk(can, message) {
	const shown = [];
	return {
		shown,
		model: { can_create: () => can },
		call: (options) => {
			shown.push(options.args);
			options.callback({ message });
		},
		msgprint: (options) => shown.push(options),
	};
}

test("the button is for a Manager, on a family that knows its kind", () => {
	const known = { name: "paint", ready_made_kind: "paint" };
	assert.equal(api.mount(form(known, false), desk(true)), true);
	assert.equal(api.mount(form(known, false), desk(false)), false);
	assert.equal(api.mount(form(known, true), desk(true)), false);
	assert.equal(api.mount(form({ name: "own" }, false), desk(true)), false);
});

test("pressing it asks about this family and shows the answer", () => {
	const frm = form({ name: "paint", ready_made_kind: "paint" }, false);
	const frappe = desk(true, { state: "same", newest: "2026-12-24", added_from: "2026-12-24" });
	api.mount(frm, frappe);
	frm.added[0].press();
	assert.deepEqual(frappe.shown[0], { family: "paint" });
	assert.match(frappe.shown[1].message, /no newer list/);
});

test("only the parts that differ are shown, with names escaped", () => {
	const html = api.resultHtml({
		state: "newer",
		added_from: "2026-12-24",
		newest: "2027-01-31",
		must_have: ["<b>Voltage</b>"],
		good_to_have: [],
		now_must_have: [],
		now_good_to_have: [],
		not_asked: ["Our Own"],
	});
	assert.match(html, /&lt;b&gt;Voltage/);
	assert.match(html, /Some may be your own/);
	assert.match(html, /Nothing was changed/);
	assert.doesNotMatch(html, /good to have/);
});

test("no difference and a kind that is gone are said plainly", () => {
	assert.match(api.resultHtml({ state: "newer", newest: "2027-01-31" }), /ask for the same details/);
	assert.match(api.resultHtml({ state: "gone", newest: "2027-01-31" }), /stays as it is/);
});
