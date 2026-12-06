// 0.20.4: the title over three lists in staff words (readiness note of 5 Dec 2026, item 7; checker's
// B2). Frappe titled them with the record type's name: "PIM Product Model", "PIM AI Run",
// "PIM Name Translation".

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

global.frappe = { listview_settings: {}, ui: { form: { on() {} } } };
global.__ = function (text, args) {
	return String(text).replace(/\{(\d+)\}/g, (all, index) => (args && args[index] !== undefined ? args[index] : all));
};
global.cint = (value) => parseInt(value, 10) || 0;

const words = require("../../public/js/pim_list_words.js");
const root = path.join(__dirname, "..", "..");

// A list as Frappe's base_list.js keeps it: the title in page_title, written by two methods.
function list(doctype) {
	const written = [];
	return {
		doctype,
		page_title: doctype,
		written,
		set_breadcrumbs() {
			written.push(["crumb", this.page_title]);
		},
		set_title() {
			written.push(["tab", this.page_title]);
		},
	};
}

test("each of the three lists is titled in staff words, written once", () => {
	const expected = {
		"PIM Product Model": "Products",
		"PIM AI Run": "Write-up Runs",
		"PIM Name Translation": "Names in Another Language",
	};
	for (const [doctype, title] of Object.entries(expected)) {
		const shown = list(doctype);
		assert.equal(words.retitlePage(shown), true);
		assert.equal(shown.page_title, title);
		assert.deepEqual(shown.written, [
			["crumb", title],
			["tab", title],
		]);
		// Every refresh dresses the list again; the title is not written twice.
		words.retitlePage(shown);
		assert.equal(shown.written.length, 2);
		assert.doesNotMatch(shown.page_title, /PIM/);
	}
});

test("another list keeps Frappe's title", () => {
	const shown = list("PIM SKU");
	assert.equal(words.retitlePage(shown), false);
	assert.equal(shown.page_title, "PIM SKU");
	assert.deepEqual(shown.written, []);
	assert.equal(words.retitlePage(null), false);
});

test("dressing a list gives it its title as well as its words", () => {
	const runs = Object.assign(list("PIM AI Run"), {
		get_no_result_message: () => '<div class="t">No PIM AI Run created</div>',
	});
	assert.equal(frappe.listview_settings["PIM AI Run"].onload(runs), true);
	assert.equal(runs.page_title, "Write-up Runs");
	assert.match(runs.get_no_result_message(), />No write-up run yet</);
});

test("the product list dresses itself, and loads the words script", () => {
	const source = fs.readFileSync(
		path.join(root, "pim", "doctype", "pim_product_model", "pim_product_model_list.js"),
		"utf8"
	);
	assert.match(source, /window\.pimListWords\.dress\(listview\)/);
	const hooks = fs.readFileSync(path.join(root, "hooks.py"), "utf8");
	const listJs = hooks.split("doctype_list_js")[1];
	// Last, so the older scripts keep their places; Frappe runs onload once every script is read.
	assert.match(listJs, /"PIM Product Model": \[[^\]]*"public\/js\/pim_ai_writeup_list\.js",\s*"public\/js\/pim_list_words\.js",\s*\]/);

	// Run as Frappe runs it: the list's own script, then the words script, then onload.
	const settings = {};
	const dressed = [];
	const window = { pimListWords: { dress: (listview) => dressed.push(listview.doctype) } };
	new Function("frappe", "cint", "__", "window", source)({ listview_settings: settings }, cint, __, window);
	settings["PIM Product Model"].onload({ doctype: "PIM Product Model" });
	assert.deepEqual(dressed, ["PIM Product Model"]);
});
