// 0.20.4: the product list in staff words (readiness note of 5 Dec 2026, item 10). An empty product
// list read "No PIM Product Model created", its button "Add PIM Product Model", and the line under
// the title was the record type's description, "Manufacturer product concept above ERPNext stock SKUs."

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

global.frappe = { listview_settings: {}, ui: { form: { on() {} } } };
global.__ = function (text, args) {
	return String(text).replace(/\{(\d+)\}/g, (all, index) => (args && args[index] !== undefined ? args[index] : all));
};

const words = require("../../public/js/pim_list_words.js");
const root = path.join(__dirname, "..", "..");

// As Frappe's empty_state writes it: the title is the whole text of one element.
function emptyState(title, description) {
	return (
		'<div class="flex flex-col"><div class="flex flex-col items-center gap-1">' +
		`<div class="text-base-medium text-ink-gray-8">${title}</div>` +
		`<div class="text-p-sm text-ink-gray-5 max-w-sm">${description}</div></div></div>`
	);
}

function productList(filtered) {
	const elements = [
		{ textContent: "Add PIM Product Model", children: [] },
		{ textContent: "Add", children: [] },
	];
	const attrs = {};
	const button = {
		find: () => ({ each: (fn) => elements.forEach((element) => fn.call(element)) }),
		attr(name, value) {
			attrs[name] = value;
		},
	};
	return {
		doctype: "PIM Product Model",
		page_title: "PIM Product Model",
		page: { btn_primary: button },
		elements,
		attrs,
		set_breadcrumbs() {},
		set_title() {},
		get_no_result_message() {
			return filtered
				? emptyState("No PIM Product Model found", "Clear the filters to see all records.")
				: emptyState("No PIM Product Model created", "The line under the title.");
		},
		set_primary_action() {
			elements[0].textContent = "Add PIM Product Model";
		},
	};
}

test("an empty product list says no product yet, and its button adds a product", () => {
	const list = productList(false);
	assert.equal(words.dress(list), true);
	const html = list.get_no_result_message();
	assert.match(html, />No product yet</);
	assert.match(html, />The line under the title\.</);
	assert.doesNotMatch(html, /PIM Product Model/);
	assert.equal(list.elements[0].textContent, "Add a product");
	// Frappe's short label for small screens is left as it is.
	assert.equal(list.elements[1].textContent, "Add");
	assert.equal(list.attrs["data-label"], "Add a product");
	// Frappe sets the button again when a selection is cleared: it stays in staff words.
	list.set_primary_action();
	assert.equal(list.elements[0].textContent, "Add a product");
	assert.equal(list.page_title, "Products");
});

test("a product list with filters and no row says no product found", () => {
	const list = productList(true);
	words.dress(list);
	const html = list.get_no_result_message();
	assert.match(html, />No product found</);
	assert.match(html, />Clear the filters to see all records\.</);
	assert.doesNotMatch(html, /PIM Product Model/);
});

test("the line under the empty list's title says what a product is, in staff words", () => {
	const meta = JSON.parse(
		fs.readFileSync(path.join(root, "pim", "doctype", "pim_product_model", "pim_product_model.json"), "utf8")
	);
	assert.equal(
		meta.description,
		"The products of the catalogue. Each product has its items (SKUs) under it, one for each thing on the shelf."
	);
	assert.doesNotMatch(meta.description, /concept|ERPNext|Manufacturer/);
	// Frappe reloads a record type on migrate only when its date is newer.
	assert.ok(meta.modified >= "2026-12-06", meta.modified);
});
