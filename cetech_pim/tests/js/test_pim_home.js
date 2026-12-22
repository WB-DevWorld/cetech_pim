// The simple product pages (D36): what the page works out for itself, and what it draws.

const test = require("node:test");
const assert = require("node:assert/strict");

const page = require("../../pim/page/pim_home/pim_home.js");

const size = { attribute: "size", label: "Size", required: 1, has_box: true, kind: "Select", options: [{ value: "s", label: "4 L" }, { value: "l", label: "20 L" }] };
const colour = { attribute: "colour", label: "Colour", required: 1, has_box: true, kind: "Select", options: [] };
const both = { size: size.options, colour: [{ value: "w", label: "White" }] };

function product(changes) {
	return Object.assign(
		{
			name: "p1",
			product_name: "Hammer",
			stage: { key: "draft", label: "Draft", tone: "gray" },
			text: { title: "Hammer", short_description: "", long_description: "", long_html: "", formatted: false },
			details: [],
			pictures: [],
			documents: [],
			versions: [],
			differs_by: [],
			places: [{ surface: "web", label: "Online shop", hint: "", on: false }],
			left: [
				{ part: "basics", text: "Choose a category" },
				{ part: "pictures", text: "Add a main picture" },
			],
			later: [{ part: "versions", text: "Link it to a stock item" }],
			given_to: [],
			can_edit: true,
			can_send: true,
			can_add_items: true,
		},
		changes || {}
	);
}

function view(changes) {
	return { name: "product", id: "p1", product: product(changes), chosen: {}, items: {}, sold_as: "1 piece", open: null, prices: null };
}

test("every combination of what was ticked is one version", () => {
	const rows = page.combinations([size, colour], both);
	assert.deepEqual(rows.map((row) => row.label), ["4 L / White", "20 L / White"]);
	assert.deepEqual(rows[0].values, { size: "s", colour: "w" });
	assert.deepEqual(page.combinations([size], {}), []);
});

test("a version the product has is not offered again", () => {
	const rows = page.newVersions([size, colour], both, [{ label: "4 L / White" }]);
	assert.deepEqual(rows.map((row) => row.label), ["20 L / White"]);
});

test("a difference with nothing chosen is named", () => {
	assert.deepEqual(page.missingDimensions([size, colour], { size: size.options }), ["Colour"]);
	assert.deepEqual(page.missingDimensions([size, colour], both), []);
});

test("Next goes down the page, whatever order the server lists things in", () => {
	assert.equal(page.firstNeeded(product()), "pictures");
	assert.equal(page.firstNeeded(product(), "pictures"), "basics");
	assert.equal(page.firstNeeded(product(), "versions"), "pictures");
	assert.match(page.nextHtml(view()), /Next: Add a main picture/);
});

test("Send appears only when nothing the review asks for is missing", () => {
	assert.doesNotMatch(page.nextHtml(view()), /data-act="send"/);
	const nearly = page.nextHtml(view({ left: [] }));
	assert.match(nearly, /Send for checking now/);
	assert.match(nearly, /Next: Link it to a stock item/);
	const done = page.nextHtml(view({ left: [], later: [] }));
	assert.match(done, /Send for checking</);
	assert.doesNotMatch(done, /data-act="next"/);
});

test("a checker sees the two answers, and the person who sent it does not", () => {
	const waiting = { can_edit: false, can_send: false, stage: { key: "check", label: "Being checked", tone: "blue" } };
	const checker = page.nextHtml(view(Object.assign({ can_pass: true, can_send_back: true, passes_to: "Reviewed" }, waiting)));
	assert.match(checker, /data-act="pass"/);
	assert.match(checker, /data-act="back"/);
	const own = page.nextHtml(view(Object.assign({ own_submission: true }, waiting)));
	assert.doesNotMatch(own, /data-act="pass"/);
	assert.match(own, /someone else checks it/);
});

test("the next one waiting is offered after a check, and stays when the page is drawn again", () => {
	const after = view({ can_edit: false, can_send: false });
	after.after = { name: "p2", product_name: "Saw" };
	assert.match(page.nextHtml(after), /Next to check: Saw/);
	after.after = null;
	assert.match(page.nextHtml(after), /Nothing else is waiting/);
});

test("what people typed is written as text, never as a tag", () => {
	const bad = '<img src=x onerror="1">';
	const drawn = page.productHtml(
		view({ product_name: bad, left: [{ part: "basics", text: bad }], sent_back: { by: bad, reason: bad }, given_to: [bad] })
	);
	assert.doesNotMatch(drawn, /<img src=x/);
	assert.doesNotMatch(page.homeHtml({ first_name: bad, can_add: true, groups: [], counts: {} }), /<img src=x/);
	assert.doesNotMatch(page.productsHtml({ rows: [], search: bad, stage: "" }), /<img src=x/);
});

test("the start asks for a name and a kind, and marks pictures as able to wait", () => {
	const html = page.addHtml({ files: [], family: "", families: [{ value: "a", label: "Hand Tool" }] });
	assert.equal((html.match(/type="text"|id="pim-new-name"/g) || []).length, 1);
	assert.match(html, /you can add them later/);
});

test("someone who may not add a product is not shown the button", () => {
	assert.doesNotMatch(page.homeHtml({ can_add: false, groups: [], counts: {} }), /data-go="add"/);
});

test("prices that are not set are marked as still to do", () => {
	const prices = { may_set: true, rows: [{ item_code: "A", label: "A", price: null }] };
	const parts = page.parts(product(), prices);
	assert.equal(parts[parts.length - 1].later.length, 1);
	prices.rows[0].price = 45;
	assert.equal(page.parts(product(), prices).pop().later.length, 0);
});

test("a new stock item asks for its unit, filled from the settings, and a linked one does not", () => {
	const draw = (changes, items) => {
		const shown = view(Object.assign({ makes_items: true, item_unit: "" }, changes));
		shown.open = "versions";
		Object.assign(shown.items, items);
		return page.productHtml(shown);
	};
	assert.match(draw({}), /data-item-unit><span class="pim-muted">Choose the unit/);
	assert.match(draw({ item_unit: "Nos" }), /data-value="Nos" data-item-unit/);
	assert.doesNotMatch(draw({}, { "": { value: "A", label: "A" } }), /data-item-unit/);
	assert.doesNotMatch(draw({ makes_items: false }), /data-item-unit/);
});
