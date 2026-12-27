// Products that customers asked for (D81 point 17): the rows of My Work, the page that adds one, the
// product the PIM has already, the card on a product's page, and Step 1 while the goods are not here.
// What the store app says and what the server does with it is in test_asked_for.py.

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("fs");
const path = require("path");

require("../../public/js/pim_journey.js");
const page = require("./support/pim_home_page.js");

const STEPS = [
	{ key: "source", number: 1, of: 4, title: "Check photos and documents" },
	{ key: "general", number: 2, of: 4, title: "Set up the product for sale" },
	{ key: "words", number: 3, of: 4, title: "Prepare a shop and market" },
	{ key: "pictures", number: 4, of: 4, title: "Choose and check pictures" },
	{ key: "publish", number: 0, of: 4, title: "Review and publish" },
];
const row = (changes) => Object.assign({ key: "REQ-1", words: "yellow rain boots, size 43", line: "2 customers, 5 pieces", mark: "Needed by 3 Jan 2027", go: "/desk/customer-request/REQ-1" }, changes || {});
const waits = (changes) => Object.assign({ line: "2 customers wait for this product", why: "It needs a stock item before it can be bought.", state: "needs_item", go: "", label: "" }, changes || {});
const picture = { name: "m1", product_media: "m1", url: "/files/a.png", is_main: 1, label: "Front" };
const families = [{ value: "tool", label: "Tool" }, { value: "boot", label: "Boots" }];
const add = (changes) => Object.assign({ name: "add", files: [], family: "", family_label: "", families: families }, changes || {});
const twin = { product: "PIM-PM-00007", item: "", label: "Rain boots", why: "Same name", code: "PIM-000123", kind: "Boots" };

function view(step, changes, more) {
	const product = Object.assign(
		{
			name: "p1", product_name: "Rain boots", stage: { key: "draft", label: "Draft", tone: "gray" }, text: { title: "", short_description: "", long_description: "", long_html: "", formatted: false },
			details: [], pictures: [], documents: [], versions: [], differs_by: [], places: [], left: [], later: [], given_to: [],
			can_edit: true, can_send: true, can_add_items: true, makes_items: false, primary_category: "boots",
			general: { done: null, can_press: false, owner_needed: false, owner: "", company_skus: {}, can_add_company: false, companies: [], without_code: 0 },
			words: { main_locale: "en-GH", can_copy: true, shared: [] }, path: { at: "source", steps: STEPS, paper_kinds: [] }, asked_for: waits(),
		},
		changes || {}
	);
	return Object.assign({ name: "product", id: "p1", step: step, product: product, chosen: {}, items: {}, sold_as: "1 piece", open: null, prices: null, clashes: [] }, more || {});
}

const darks = (html) => html.match(/<(?:button|label|a)[^>]*class="pim-btn[^"]*\bprimary\b[^>]*>/g) || [];

// ---- My Work

test("My Work lists what customers asked for in their words, each one press from its task", () => {
	const group = { key: "asked_for", title: "Customers asked for these: add the product", count: 2, rows: [row(), row({ key: "REQ 2/b", words: "gas hose", line: "1 customer", mark: "", go: "" })] };
	const html = page.homeHtml({ can_add: true, groups: [group], counts: {} });
	assert.match(html, /<h2>Customers asked for these: add the product <span class="pim-count">2<\/span><\/h2>/);
	assert.match(html, /<a class="pim-row" href="\/desk\/pim-home\/add\/asked\/REQ-1" data-go="asked" data-name="REQ-1">/);
	assert.match(html, /“yellow rain boots, size 43”<\/span><span class="pim-muted">2 customers, 5 pieces<\/span>/);
	assert.match(html, /pim-pill pim-orange">Needed by 3 Jan 2027</);
	assert.match(html, /href="\/desk\/pim-home\/add\/asked\/REQ%202%2Fb"/);
	assert.equal((html.match(/pim-pill/g) || []).length, 1);
	assert.doesNotMatch(html, /more come up here|See all products/);
	// More than it shows are counted, and nobody is sent to the list of products for them.
	assert.match(page.homeHtml({ can_add: true, groups: [Object.assign({}, group, { count: 30 })], counts: {} }), /28 more come up here as these are done\./);
	assert.doesNotMatch(page.askedRowHtml(row({ words: "<img src=x>", line: "<b>", mark: "<i>" })), /<img|<b>|<i>/);
});

// ---- the page that adds it

test("the page that adds it opens at the name, in the customers' words, with who waits above it", () => {
	const html = page.addHtml(add({ asked: row() }));
	assert.match(html, /Customers asked for this: “yellow rain boots, size 43”<\/strong><p>2 customers, 5 pieces · Needed by 3 Jan 2027<\/p><a class="pim-btn small" href="\/desk\/customer-request\/REQ-1">Look at the request</);
	assert.match(html, /<form data-form="add" class="pim-card" id="pim-by-name">/);
	assert.match(html, /id="pim-new-name"[^>]* value="yellow rain boots, size 43">/);
	assert.match(html, /Write the name staff know it by/);
	// The kind is asked as always, and the other ways stay below, plain.
	assert.match(html, /data-act="family" data-value="boot"/);
	assert.ok(html.indexOf('data-go="photos"') > html.indexOf("</form>") && html.indexOf('data-go="items"') > html.indexOf("</form>"));
	assert.doesNotMatch(html, /What do you have in front of you|data-act="by-name"/);
	assert.equal(darks(html).length, 1);
	assert.match(darks(html)[0], /type="submit"/);
	// A login that may not read the request gets no link to it, and long words fit the box.
	assert.doesNotMatch(page.addHtml(add({ asked: row({ go: "" }) })), /Look at the request/);
	assert.match(page.addHtml(add({ asked: row({ words: "a".repeat(200) }) })), new RegExp('value="a{140}">'));
	assert.doesNotMatch(page.addHtml(add({ asked: row({ words: '"><img src=x>' }) })), /<img src=x/);
});

test("what waits no more is said, and the page adds a product as always", () => {
	const gone = page.addHtml(add({ asked: null }));
	assert.match(gone, /This is not on the list any more\./);
	assert.match(gone, /What do you have in front of you\?/);
	assert.match(gone, /<form[^>]* hidden>/);
	assert.doesNotMatch(gone, /id="pim-new-name"[^>]* value=/);
	assert.doesNotMatch(page.addHtml(add()), /pim-asked|not on the list|data-asked/);
});

test("a product the PIM has already is said to be the one they asked for, in one press", () => {
	const html = page.twinsHtml([twin, { product: "", item: "BOOT-1", label: "Boots", why: "Same name", code: "", kind: "" }], row());
	assert.match(html, /data-act="asked-same" data-product="PIM-PM-00007">This is the one they asked for<\/button><button[^>]*data-go="product"[^>]*>Open it</);
	// A stock item that no product has yet is brought in: it is not a product to point at.
	assert.equal((html.match(/asked-same/g) || []).length, 1);
	assert.match(html, /Say that it is the one they asked for, or that yours is a different product\./);
	assert.doesNotMatch(page.twinsHtml([twin]), /asked/);
	// It may also be there under quite another name, so it can be looked up.
	const form = page.addHtml(add({ asked: row(), twins: [twin] }));
	assert.match(form, /data-twins><div class="pim-note"[^]*asked-same/);
	assert.match(form, /Is it in the PIM already\?[^]*data-act="pick" data-kind="product"[^>]* data-asked>/);
});

test("the buttons call only what the server offers, and both ways go on where it says", () => {
	const read = (file) => fs.readFileSync(path.join(page.files.folder, file), "utf8");
	const calls = ["pim_home.js", "pim_home_asked_acts.js"].flatMap((file) => [...read(file).matchAll(/call\(ASKED \+ "(\w+)"/g)].map((match) => match[1]));
	assert.deepEqual(calls, ["one", "same"]);
	assert.match(read("pim_home_add_acts.js"), /if \(view\.asked\) told\.asked = view\.asked\.key;\n\t\tcall\("add_product", told\)/);
	assert.match(read("pim_home_add_acts.js"), /if \(made\.route\) return askedGoOn\(made\);/);
	assert.match(read("pim_home_asked_acts.js"), /if \(!answer\.told\) \{[^]*The request could not be told[^]*go\.apply\(null, answer\.route\);/);
	assert.match(read("pim_home_product_acts.js"), /dataset\.asked !== undefined\) return askedSame\(choice\.value\)/);
});

// ---- the page of a product somebody waits for

test("every step says that customers wait for the product, and the review does not", () => {
	const asked = waits({ state: "choose", go: "/desk/customer-request/REQ-1", label: "Choose it on the request" });
	["source", "general", "words", "pictures"].forEach((step) => {
		const html = page.stagedHtml(view(step, { asked_for: asked }));
		assert.match(html, /<div class="pim-asked" role="status"><strong>2 customers wait for this product<\/strong><p>It needs a stock item before it can be bought\.<\/p><a class="pim-btn small" href="\/desk\/customer-request\/REQ-1">Choose it on the request<\/a><\/div>/, step);
		// It is something to know: it never takes the dark button from the step.
		assert.ok(darks(html).every((tag) => !/customer-request/.test(tag)), step);
	});
	assert.doesNotMatch(page.stagedHtml(view("publish", { asked_for: asked })), /pim-asked/);
	assert.match(page.productHtml(view("", { asked_for: asked, path: null })), /pim-asked/);
	assert.equal(page.askedCardHtml({ asked_for: null }), "");
	assert.equal(page.askedCardHtml({}), "");
	// A link needs both its address and its words.
	assert.doesNotMatch(page.askedCardHtml({ asked_for: waits({ label: "Open it" }) }) + page.askedCardHtml({ asked_for: waits({ go: "/desk/x" }) }), /<a /);
	assert.doesNotMatch(page.askedCardHtml({ asked_for: waits({ line: "<img src=x>", why: "<b>" }) }), /<img|<b>/);
});

test("while the goods are not here, the one dark button of Step 1 goes on to Step 2", () => {
	[null, "photos"].forEach((open) => {
		const html = page.stagedHtml(view("source", {}, { open: open, source: { name: "", reading: {}, sources: [] } }));
		assert.equal(darks(html).length, 1, open);
		assert.match(darks(html)[0], /pim-stage-on" data-act="path-next" data-step="general"/);
		assert.match(html, /The goods are not here yet: go to Step 2/);
		assert.match(html, /Step 1 stays open\. Add the photos and the papers when the goods come\./);
		// Adding photos is still there, plain: at the foot, or in the part where it is open.
		assert.match(html, open ? /<label class="pim-btn big" data-main="files">/ : /class="pim-btn big pim-stage-by" data-act="path-need" data-part="photos">Add the photos of the product</);
	});
});

test("once a photo or a stock item is there, Step 1 is what it is for every product", () => {
	const plain = (changes, more) => page.pathFootHtml(view("source", Object.assign({ asked_for: null }, changes), more));
	const asked = (state, changes, more) => page.pathFootHtml(view("source", Object.assign({ asked_for: waits({ state: state }) }, changes), more));
	["choose", "goes_on", ""].forEach((state) => {
		assert.deepEqual(asked(state), plain());
		assert.deepEqual(asked(state, {}, { open: "photos" }), plain({}, { open: "photos" }));
	});
	assert.deepEqual(asked("needs_item", { pictures: [picture] }), plain({ pictures: [picture] }));
	assert.match(darks(page.stagedHtml(view("source", { asked_for: waits({ state: "goes_on" }) }, { open: "photos" })))[0], /data-main="files"/);
	// Whoever only reads is offered the next step to look at, as everywhere.
	assert.equal(asked("needs_item", { can_edit: false }), plain({ can_edit: false }));
});

test("in Step 2 the step's own list leads on, whoever waits", () => {
	const seen = (asked) => page.pathFootHtml(view("general", { asked_for: asked, left: [{ part: "versions", text: "Link it to its stock item" }] }));
	assert.deepEqual(seen(waits()), seen(null));
	assert.match(seen(waits()), /pim-stage-on"[^>]*>Next: /);
});
