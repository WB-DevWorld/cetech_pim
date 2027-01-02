// The window to choose from: what was left out is said, and there is a way on when the right one is
// not there (D83).

const test = require("node:test");
const assert = require("node:assert/strict");

const page = require("./support/pim_home_page.js");

const row = (value, label, more) => Object.assign({ value: value, label: label, hint: "" }, more);

test.afterEach(() => delete global.frappe);

test("a list that was cut says so in a line that nobody can choose", () => {
	const html = page.pickRowsHtml([row("a", "Alpha"), row("", "There are more. Type a few letters.", { disabled: true, more: true })], "a");
	assert.equal((html.match(/<button/g) || []).length, 1);
	assert.match(html, /<p class="pim-muted pim-none">There are more/);
	assert.match(html, /data-index="0" aria-selected="true"/);
});

test("a ready-made kind can be pressed, what cannot be taken cannot", () => {
	const html = page.pickRowsHtml([row("computers", "Laptops and computers", { disabled: true, ready: true, hint: "Ready-made, not in use here yet" }), row("x", "Used", { disabled: true })], "");
	assert.match(html, /data-index="0" aria-selected="false"><strong>Laptops and computers/);
	assert.match(html, /Ready-made, not in use here yet/);
	assert.match(html, /data-index="1" disabled/);
});

test("names are written as words, never as code", () => {
	assert.match(page.pickRowsHtml([row("a", "<b>", { hint: "<i>" })], ""), /&lt;b&gt;.*&lt;i&gt;/);
});

test("who may add a category adds it, anybody else asks for it and is told not to take a wrong one", () => {
	global.frappe = { user_roles: ["PIM Editor"] };
	assert.match(page.missingCategoryHtml(), /Do not take a wrong one\..*data-missing>Ask a PIM Manager for it/);
	global.frappe = { user_roles: ["PIM Editor", "PIM Manager"] };
	assert.match(page.missingCategoryHtml(), /data-missing>Not here\? Add a category</);
});
