// 0.20.4: the Status column of the listing list and the product list is wide enough for its words
// (readiness note of 5 Dec 2026, item 6). On a 1366 wide screen Frappe gave each of the listing
// list's ten columns 108 pixels, and cut "Listing checks passed" to "Listing checks ...".

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..", "..");
const css = fs
	.readFileSync(path.join(root, "public", "css", "pim_form_guidance.css"), "utf8")
	.replace(/\/\*[\s\S]*?\*\//g, "");

function rule(selectorPart) {
	const blocks = css.split("}").map((block) => block.split("{"));
	return blocks.find(([selectors]) => selectors && selectors.includes(selectorPart));
}

test("the two lists' Status column gets a width of its own, and no other column or list does", () => {
	const found = rule('[data-fieldname="status_field"]');
	assert.ok(found, "no rule for the Status column");
	const [selectors, body] = found;
	const lists = selectors
		.split(",")
		.map((selector) => selector.trim())
		.filter(Boolean);
	assert.deepEqual(lists, [
		'.page-container[data-page-route="List/PIM Listing/List"] .list-row-col[data-fieldname="status_field"]',
		'.page-container[data-page-route="List/PIM Product Model/List"] .list-row-col[data-fieldname="status_field"]',
	]);
	// Measured on the laptop in Frappe 16.52: the longest words, "Approved, then changed", need 154
	// pixels; "Listing checks passed" 140; "Product approval stale" 141.
	const width = Number((body.match(/flex:\s*0 0 (\d+)px/) || [])[1]);
	assert.ok(width >= 154 && width <= 180, `width ${width}`);
	// Not !important: a width a person sets by dragging the column (Frappe 16.60) is written on the
	// column itself and wins.
	assert.doesNotMatch(body, /!important/);
});

test("the words the Status column shows are the ones the width was measured for", () => {
	const listing = fs.readFileSync(path.join(root, "pim", "doctype", "pim_listing", "pim_listing_list.js"), "utf8");
	const product = fs.readFileSync(
		path.join(root, "pim", "doctype", "pim_product_model", "pim_product_model_list.js"),
		"utf8"
	);
	const words = (source) => [...source.matchAll(/__\("([^"]+)"\)/g)].map((m) => m[1]);
	const longest = Math.max(...words(listing).concat(words(product)).map((w) => w.length));
	// "Approved, then changed" and "Product approval stale": 22 letters. A longer word needs the
	// width measured again.
	assert.equal(longest, 22);
});
