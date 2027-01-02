// The one dark button of a step (D81 point 15): decided in one place, pim_home_main.js, for every
// step and every state, so that a person who only follows it gets from the photos to the review.
// What each button does is in the page and is not tried here.

const test = require("node:test");
const assert = require("node:assert/strict");

require("../../public/js/pim_journey.js");
const page = require("./support/pim_home_page.js");

const STEPS = [
	{ key: "source", number: 1, of: 4, title: "Check photos and documents" },
	{ key: "general", number: 2, of: 4, title: "Set up the product for sale" },
	{ key: "words", number: 3, of: 4, title: "Prepare a shop and market" },
	{ key: "pictures", number: 4, of: 4, title: "Choose and check pictures" },
	{ key: "publish", number: 0, of: 4, title: "Review and publish" },
];
const done = { by: "Ama Editor", on: "26 Dec 2026, 16:38" };
const picture = { name: "m1", product_media: "m1", url: "/files/a.png", is_main: 1, label: "Front", alt_text: "Front" };
const mainText = { title: "Brush", short_description: "A brush.", long_description: "A good brush.", long_html: "", formatted: false };
const stage = (key) => ({ key: key, label: key, tone: "gray" });

function product(changes) {
	const general = { done: done, can_press: false, owner_needed: false, owner: "Owner Ltd", company_skus: {}, can_add_company: false, companies: [], without_code: 0 };
	return Object.assign(
		{
			name: "p1", product_name: "Brush", stage: { key: "draft", label: "Draft", tone: "gray" }, text: { title: "", short_description: "", long_description: "", long_html: "", formatted: false },
			details: [], pictures: [picture], documents: [], versions: [{ sku: "S1", item: "ITEM-1", sold_as: [] }], differs_by: [], places: [], left: [], later: [], given_to: [],
			can_edit: true, can_send: true, can_add_items: true, makes_items: false, primary_category: "tools", general: general,
			words: { main_locale: "en-GH", can_copy: true, shared: [] }, path: { at: "words", steps: STEPS, paper_kinds: [] },
		},
		changes || {}
	);
}

function view(step, changes, more) {
	return Object.assign({ name: "product", id: "p1", step: step, product: product(changes), chosen: {}, items: {}, sold_as: "1 piece", open: null, prices: null, clashes: [] }, more || {});
}

const shop = (value, changes) => Object.assign({ value: value, label: value + " shop", on: false, fixed: false, not_here: "", start: "", texts: [] }, changes || {});
const shops = (...rows) => ({ shops: rows, fewest: 10, may_write: true });
const text = (key) => ({ place: "ghana", locale: "en-GH", label: "Ghana, English", stage: stage(key), phrases: 4, own_words: true });

function words(changes) {
	return Object.assign(
		{
			place: "ghana", shop: "gh", shop_name: "gh shop", place_name: "Ghana", where: "Ghana", language: "English", locale: "en-GH", label: "Ghana, English", stage: stage("none"),
			boxes: { title: "", short_description: "", long_description: "", search_words: "" }, instead: {}, areas: [], local_words: [], phrases: { count: 0, fewest: 10, sent: [], advice: [] }, copy_note: "", can_copy: true, can_edit: true, can_send: false,
		},
		changes || {}
	);
}

const darks = (html) => html.match(/<(?:button|label|a)[^>]*class="pim-btn[^"]*\bprimary\b[^>]*>/g) || [];
function only(seen) {
	const found = darks(page.stagedHtml(seen));
	assert.equal(found.length, 1, found.join(" | "));
	return found[0];
}

test("the first shop to prepare is the one with work in it, not simply the first in the list", () => {
	const pick = (...rows) => (page.mainShop(view("words", {}, { shops: shops(...rows) })) || {}).value;
	assert.equal(pick(shop("a"), shop("b", { on: true })), "b");
	assert.equal(pick(shop("a"), shop("b", { on: true, texts: [text("approved")] }), shop("c", { texts: [text("draft")] })), "c");
	assert.equal(pick(shop("a", { on: true }), shop("b", { texts: [text("sent_back")] })), "b");
	assert.equal(pick(shop("a", { not_here: "On its Not Sold On list." }), shop("b")), "b");
	assert.equal(pick(shop("a", { not_here: "On its Not Sold On list." })), undefined);
});

test("Step 3 asks for the shop, then the market, then the shop's list, then the words, then goes on", () => {
	const listed = shop("gh", { on: true });
	assert.match(only(view("words", {}, { shops: shops(shop("web"), listed) })), /data-act="shop-pick" data-shop="gh"/);
	const row = (place, hint) => ({ place: place, locale: "en-GH", label: place + ", English", stage: stage("none"), yours: false, country: "Ghana", hint: hint });
	const market = { main_label: "", rows: [row("accra", ""), row("ghana", "The whole country")], shops: [], start: {}, every_shop: 0 };
	const asked = { shops: shops(listed), dest: { shop: "gh", shopName: "gh shop" }, market: market };
	const chosen = view("words", {}, asked);
	assert.match(only(chosen), /data-act="market-pick" data-index="1"/);
	assert.match(page.pathFootHtml(chosen), /class="pim-btn big pim-stage-on" data-act="path-next" data-step="pictures">Go to pictures without choosing a market/);
	// The market being read is a moment with nothing to press.
	assert.equal(darks(page.stagedHtml(view("words", {}, Object.assign({}, asked, { market: null })))).length, 0);
	// Its words are known, and the shop does not sell it yet: that is one press in the step's card.
	assert.match(only(view("words", {}, { shops: shops(shop("gh")), local: words() })), /data-act="shop-sell" data-shop="gh"/);
	// Without a stock item it cannot be listed yet, so nobody is sent in a circle.
	assert.match(only(view("words", { versions: [] }, { shops: shops(shop("gh")), local: words() })), /data-act="path-need" data-part="copy"/);
	assert.match(only(view("words", {}, { shops: shops(listed), local: words() })), /pim-stage-on" data-act="path-need" data-part="copy"/);
	assert.match(only(view("words", { text: mainText }, { shops: shops(listed), local: words() })), /pim-stage-on" data-act="path-next" data-step="pictures"/);
	// Words that wait for this person's check come before all of it.
	assert.match(only(view("words", {}, { shops: shops(listed), local: words({ stage: stage("check"), can_approve: true, can_edit: false, sent_by: "Ama" }) })), /data-act="local-approve"/);
	// The shops could not be read: trying again is the thing to do.
	assert.match(only(view("words", {}, { shops: null, shops_failed: true })), /data-act="shops-again"/);
});

test("where the product's words are done and no shop is at hand, Step 3 agrees with the row of steps", () => {
	const ready = view("words", { text: mainText, places: [{ surface: "gh", label: "gh shop", on: true }], path: { at: "pictures", steps: STEPS, paper_kinds: [] } }, { shops: shops(shop("gh", { on: true })) });
	assert.equal(page.pathRows(ready)[2].state, "done");
	assert.ok(page.pathToDo(ready, "words").every((row) => row.done || row.maybe));
	assert.match(only(ready), /pim-stage-on" data-act="path-next" data-step="pictures"/);
	assert.match(page.stagedHtml(ready), /data-act="shop-pick" data-shop="gh"/);
});

test("Step 4 begins with a main picture, then what waits for an answer, then the review", () => {
	assert.match(only(view("pictures", { pictures: [], later: [{ part: "pictures", text: "Add a main picture" }] }, { open: "pictures" })), /<label class="pim-btn primary big" data-main="files">/);
	assert.match(only(view("pictures", { pictures: [] })), /data-act="path-need" data-part="pictures"/);
	const copies = [1, 2].map((at) => ({ name: "C" + at, original_url: "/a.png", copy_url: "/b.png" }));
	const white = page.stagedHtml(view("pictures", { white_backgrounds: { may: true, copies: copies } }, { open: "pictures" }));
	// Two copies wait, and only the first is asked about in the dark.
	assert.equal((white.match(/data-decision="accept"/g) || []).length, 2);
	assert.equal(darks(white).length, 1);
	assert.match(darks(white)[0], /data-act="white-choose" data-copy="C1" data-decision="accept"/);
	assert.match(only(view("pictures")), /pim-stage-on" data-act="path-next" data-step="publish"/);
});

test("in Step 2 a part's own question has the dark button while that part is open", () => {
	const google = { path: "Health > Toothbrushes", mark: { label: "Suggested", tone: "orange" }, can_confirm: true, can_choose: true };
	assert.match(only(view("general", { google: google }, { open: "basics" })), /data-act="google-confirm"/);
	assert.match(only(view("general", { google: google }, { open: "details" })), /pim-stage-on/);
	assert.match(only(view("general", {}, { open: "versions", packing: true })), /data-main="pack"/);
	assert.match(only(view("general", {}, { open: "versions", adding: true, items: { "": { value: "ITEM-2" } } })), /data-act="save-versions"/);
});

test("the category most products of the kind have is one press, and only while none is chosen", () => {
	const idea = { value: "tooth-care", label: "Tooth care", why: "The product's name says so, and approved products of this kind are there." };
	const changes = { general: { done: null, can_press: true }, category_idea: idea, left: [{ part: "basics", text: "Choose a category" }] };
	assert.match(only(view("general", Object.assign({ primary_category: "" }, changes), { open: "basics" })), /data-act="use-category" data-value="tooth-care"/);
	// The list of categories stands above it, and nothing is chosen for anybody.
	assert.doesNotMatch(only(view("general", Object.assign({ primary_category: "tools" }, changes), { open: "basics" })), /use-category/);
	assert.doesNotMatch(only(view("general", Object.assign({ primary_category: "" }, changes), { open: "name" })), /use-category/);
});

test("a step is done once somebody has gone on from it, not as soon as something is in it", () => {
	const states = (at, changes) => page.pathRows(view("source", Object.assign({ path: { at: at, steps: STEPS, paper_kinds: [] } }, changes))).map((row) => row.state + ": " + row.note);
	// The first photo is the main picture by itself: Step 4 has nothing open and nobody has been there.
	assert.deepEqual(states("source", {})[3], "todo: Step 4 · Still to look at");
	assert.deepEqual(states("pictures", {})[3], "here: Step 4 · The product is here");
	assert.deepEqual(states("publish", {})[3], "done: Step 4 · Done");
	assert.deepEqual(states("pictures", { pictures: [] })[4], "todo: Not started");
	assert.deepEqual(states("publish", { pictures: [] })[3], "open: Step 4 · Something is still open");
});

test("somebody who checks is led to their question, and somebody who only reads to nothing", () => {
	const reads = { can_edit: false, can_send: false, words: { main_locale: "en-GH", can_copy: false, shared: [] } };
	["source", "general", "words"].forEach((step) => {
		const more = { shops: shops(shop("gh", { on: true })) };
		assert.equal(darks(page.stagedHtml(view(step, reads, more))).length, 0, step);
		const checks = view(step, Object.assign({ can_pass: true }, reads), more);
		assert.match(only(checks), /pim-stage-on" data-act="path-next" data-step="publish"/, step);
		assert.match(page.pathFootHtml(checks), /pim-stage-by" data-act="path-next"[^>]*>Look at Step/, step);
	});
});

test("only one button is ever dark, and no other becomes so by its own markup", () => {
	const html = '<button class="pim-btn primary" data-act="a">A</button><button class="pim-btn big primary" data-act="b">B</button><label class="pim-btn">C</label>';
	assert.equal(page.oneDark(html, 'data-act="b"'), '<button class="pim-btn" data-act="a">A</button><button class="pim-btn primary big" data-act="b">B</button><label class="pim-btn">C</label>');
	assert.equal(darks(page.oneDark(html, "")).length, 0);
	// "Review and publish" asks its own question and is left as it is.
	assert.equal(page.oneDark(html, null), html);
	assert.equal(page.mainButton(view("publish")), null);
});
