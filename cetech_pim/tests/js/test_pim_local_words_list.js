// Product list: words for a place, for the ticked products (D60).

const test = require("node:test");
const assert = require("node:assert/strict");

const page = require("../../public/js/pim_local_words_list.js");

test("the answer says how many are being written and why others are not", () => {
	const html = page.resultHtml({ products: 1, left_out: [{ product: "Drill <b>", reason: "It has no main text yet." }] });
	assert.match(html, /writing for 1 product\./);
	assert.match(html, /My Work/);
	assert.match(html, /Drill &lt;b&gt;: It has no main text yet\./);
	assert.doesNotMatch(page.resultHtml({ products: 0, left_out: [] }), /writing/);
});

test("only people who write texts get the action, and it asks nothing before products are ticked", () => {
	const said = [];
	const items = [];
	const listview = { page: { add_actions_menu_item: (label, press) => items.push([label, press]) }, get_checked_items: () => [] };
	globalThis.frappe = { user_roles: ["PIM Viewer"], msgprint: (message) => said.push(message.message), call: () => assert.fail("asked") };
	assert.equal(page.mount(listview), false);
	globalThis.frappe.user_roles = ["PIM Editor"];
	assert.equal(page.mount(listview), true);
	items[0][1]();
	assert.deepEqual([items[0][0], said], ["Words for a place", ["Tick the products first."]]);
	delete globalThis.frappe;
});
