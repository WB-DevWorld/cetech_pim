// Step 3 of a product's page (D81): one shop and market at a time. First the question which shop,
// then which market and language, and only then what belongs to that one destination: its search
// phrases (advice, D74), what its customers read, how the shop delivers it (asked of the store app,
// D76) and the check of those words. What the buttons do is inside the page and is not tried here;
// the lists themselves are the server's (product_path.destinations, test_product_path.py).

const test = require("node:test");
const assert = require("node:assert/strict");

require("../../public/js/pim_journey.js");
const page = require("./support/pim_home_page.js");

const none = { key: "none", label: "Not written", tone: "gray" };
const draft = { key: "draft", label: "Draft", tone: "gray" };
const approved = { key: "approved", label: "Approved", tone: "green" };

const STEPS = [
	{ key: "source", number: 1, of: 4, title: "Check photos and documents" },
	{ key: "general", number: 2, of: 4, title: "Set up the product for sale" },
	{ key: "words", number: 3, of: 4, title: "Prepare a shop and market" },
	{ key: "pictures", number: 4, of: 4, title: "Choose and check pictures" },
	{ key: "publish", number: 0, of: 4, title: "Review and publish" },
];

function product(changes) {
	return Object.assign(
		{
			name: "p1",
			product_name: "Hammer",
			stage: { key: "draft", label: "Draft", tone: "gray" },
			text: { title: "", short_description: "", long_description: "", long_html: "", formatted: false },
			details: [],
			pictures: [],
			documents: [],
			versions: [],
			differs_by: [],
			places: [],
			left: [],
			later: [],
			given_to: [],
			can_edit: true,
			can_send: true,
			can_add_items: true,
			makes_items: false,
			general: { done: { by: "Ama Editor", on: "26 Dec 2026, 16:38" }, can_press: false, owner_needed: false, owner: "Owner Ltd", company_skus: {}, can_add_company: false, companies: [], without_code: 0 },
			words: { main_locale: "en-GH", can_copy: true, shared: [] },
			path: { at: "words", steps: STEPS, paper_kinds: [] },
		},
		changes || {}
	);
}

function view(more, changes) {
	return Object.assign({ name: "product", id: "p1", step: "words", product: product(changes), chosen: {}, items: {}, sold_as: "1 piece", open: null, prices: null, clashes: [] }, more || {});
}

function text(changes) {
	return Object.assign({ place: "ghana", locale: "en-GH", label: "Ghana, English", stage: draft, phrases: 4, own_words: true }, changes || {});
}

function shop(changes) {
	return Object.assign({ value: "gh", label: "Ghana shop", on: true, fixed: false, not_here: "", start: "", texts: [] }, changes || {});
}

function shops(rows, changes) {
	return Object.assign({ shops: rows, fewest: 10, may_write: true }, changes || {});
}

function phrases(count, changes) {
	return Object.assign({ count: count, fewest: 10, sent: ["osu hammer", "claw hammer"].slice(0, count), advice: count < 10 ? ["Add at least 10 search phrases people in Ghana would type."] : [] }, changes || {});
}

// The text of one destination, as local_text.text gives it.
function words(changes) {
	return Object.assign(
		{
			place: "ghana",
			shop: "gh",
			shop_name: "Ghana shop",
			place_name: "Ghana (Ghana shop)",
			where: "Ghana",
			language: "English (Ghana)",
			locale: "en-GH",
			label: "Ghana, Ghana shop, English",
			stage: none,
			boxes: { title: "", short_description: "", long_description: "", search_words: "" },
			instead: {},
			areas: [],
			local_words: [],
			phrases: phrases(0),
			copy_note: "",
			can_copy: true,
			can_edit: true,
			can_send: false,
		},
		changes || {}
	);
}

const written = { title: "Claw hammer", short_description: "For nails.", long_description: "A hammer for every nail." };
const mainText = { title: "Hammer", short_description: "A hammer.", long_description: "A good hammer.", long_html: "", formatted: false };

function market(changes) {
	const row = (place, locale, label, country, more) => Object.assign({ place: place, locale: locale, label: label, stage: none, yours: false, country: country || "", hint: "" }, more || {});
	return Object.assign(
		{
			main_label: "Everywhere, English (main text)",
			rows: [
				row("", "en-GH", "Everywhere, English (Ghana)"),
				row("ghana", "en-GH", "Ghana, English (Ghana)", "Ghana", { hint: "The whole country", stage: draft }),
				row("ghana-accra", "en-GH", "Ghana, Accra, English (Ghana)", "Ghana"),
				row("togo", "fr", "Togo, French", "Togo", { hint: "The whole country" }),
			],
			shops: [{ value: "gh", label: "Ghana shop", written: 1, hint: "" }],
			start: {},
			every_shop: 0,
		},
		changes || {}
	);
}

// ---- where the page is preparing for

test("no shop is being prepared until one is chosen, and its market is known only with its text", () => {
	assert.equal(page.shopAt(view()), null);
	assert.deepEqual(page.shopAt(view({ dest: { shop: "gh", shopName: "Ghana shop" } })), { shop: "gh", shopName: "Ghana shop", place: "", locale: "", where: "", language: "", known: false });
	assert.deepEqual(page.shopAt(view({ local: words(), dest: { shop: "tg", shopName: "Togo shop" } })), { shop: "gh", shopName: "Ghana shop", place: "ghana", locale: "en-GH", where: "Ghana", language: "English (Ghana)", known: true });
	// The same words in every shop, for one place: a destination without a shop.
	const every = page.shopAt(view({ local: words({ shop: "", shop_name: "", place: "togo", where: "Togo", language: "", locale: "fr" }) }));
	assert.deepEqual([every.shop, every.place, every.language, every.known], ["", "togo", "fr", true]);
	// The main text itself is no destination.
	assert.equal(page.shopAt(view({ local: words({ shop: "", place: "", locale: "" }) })), null);
});

test("whoever may write words for a shop works in this step, also on a product they cannot edit", () => {
	assert.equal(page.shopMayWrite(view()), true);
	assert.equal(page.shopMayWrite(view({}, { can_edit: false })), true);
	assert.equal(page.shopMayWrite(view({}, { can_edit: false, words: { main_locale: "en-GH", can_copy: false, shared: [] } })), false);
	assert.equal(page.shopMayWrite(view({}, { can_edit: false, words: undefined })), false);
});

// ---- the first shop's words are the product's main words

test("the first shop a product is prepared for writes the product's main words", () => {
	// Nothing written for this shop, its language the main one, the main words not complete.
	assert.equal(page.shopUsesMain(view({ local: words() })), true);
	assert.equal(page.shopUsesMain(view({ local: words() }, { text: Object.assign({}, mainText, { long_description: "" }) })), true);
	// Complete main words stay as they are: the next shop writes its own.
	assert.equal(page.shopUsesMain(view({ local: words() }, { text: mainText })), false);
	// Words written for this shop alone are its own.
	["title", "short_description", "long_description"].forEach((box) => {
		const boxes = Object.assign({ title: "", short_description: "", long_description: "", search_words: "" }, { [box]: "x" });
		assert.equal(page.shopUsesMain(view({ local: words({ boxes: boxes }) })), false, box);
	});
	// Search phrases alone are not a text of the shop's own.
	assert.equal(page.shopUsesMain(view({ local: words({ boxes: { title: "", short_description: "", long_description: "", search_words: "claw hammer" } }) })), true);
	// Another language than the main one never writes the main words.
	assert.equal(page.shopUsesMain(view({ local: words({ locale: "fr" }) })), false);
	// Only whoever may change the product writes its main words, and never before a text is read.
	assert.equal(page.shopUsesMain(view({ local: words() }, { can_edit: false })), false);
	assert.equal(page.shopUsesMain(view()), false);
});

test("a person's own answer wins over what the page would choose", () => {
	assert.equal(page.shopUsesMain(view({ local: words(), words_own: true })), false);
	assert.equal(page.shopUsesMain(view({ local: words(), words_own: false }, { text: mainText })), true);
	assert.equal(page.shopUsesMain(view({ local: words({ locale: "fr" }), words_own: false })), true);
	// What was sent back stands in its boxes, ready to be put right, also when it is complete.
	const back = (step) => ({ text: mainText, sent_back: { by: "A Reviewer", reason: "The title is wrong.", step: step } });
	assert.equal(page.shopUsesMain(view({ local: words() }, back("words"))), true);
	assert.equal(page.shopUsesMain(view({ local: words() }, back(null))), true);
	assert.equal(page.shopUsesMain(view({ local: words() }, back("pictures"))), false);
	assert.equal(page.shopUsesMain(view({ local: words({ locale: "fr" }) }, back("words"))), false);
	assert.equal(page.shopUsesMain(view({ local: words(), words_own: true }, back("words"))), false);
	// No answer yet is no answer.
	assert.equal(page.shopUsesMain(view({ local: words(), words_own: null })), true);
	// Somebody who may not change the product is never given its main words, whatever was pressed.
	assert.equal(page.shopUsesMain(view({ local: words(), words_own: false }, { can_edit: false })), false);
});

test("customers of a shop have something to read with its own words or the main ones in their language", () => {
	assert.equal(page.shopCopyDone(view()), false);
	assert.equal(page.shopCopyDone(view({}, { text: mainText })), true);
	assert.equal(page.shopCopyDone(view({ local: words() })), false);
	assert.equal(page.shopCopyDone(view({ local: words() }, { text: mainText })), true);
	assert.equal(page.shopCopyDone(view({ local: words({ boxes: Object.assign({ search_words: "" }, written) }) })), true);
	// Two of three are not a text.
	assert.equal(page.shopCopyDone(view({ local: words({ boxes: Object.assign({ search_words: "" }, written, { long_description: "" }) }) })), false);
	// English main words are nothing a French customer reads.
	assert.equal(page.shopCopyDone(view({ local: words({ locale: "fr" }) }, { text: mainText })), false);
	// A formatted description counts by its words, not by its tags.
	assert.equal(page.shopCopyDone(view({}, { text: { title: "Hammer", short_description: "", short_html: "<p>A hammer.</p>", long_description: "", long_html: "<p><br></p>" } })), false);
	assert.equal(page.shopCopyDone(view({}, { text: { title: "Hammer", short_description: "", short_html: "<p>A hammer.</p>", long_description: "", long_html: "<p>Good.</p>" } })), true);
});

// ---- which shop

test("while the shops are read the question stands, and a failed reading offers to try again", () => {
	const reading = page.shopChoiceHtml(view());
	assert.match(reading, /^<div class="pim-shop-choice" id="pim-s3-dest"><h3 class="pim-shop-ask" tabindex="-1">Which shop are you preparing\?<\/h3>/);
	assert.match(reading, /<p class="pim-muted" role="status">Reading the shops…<\/p>/);
	assert.doesNotMatch(reading, /<button/);
	const failed = page.shopChoiceHtml(view({ shops_failed: true }));
	assert.match(failed, /The shops could not be read\. <button type="button" class="pim-btn small" data-act="shops-again">Try again<\/button>/);
	assert.doesNotMatch(failed, /Reading the shops/);
	const nothing = page.shopChoiceHtml(view({ shops: shops([]) }));
	assert.match(nothing, /No online shop is set up\. A PIM Manager adds one under Shops\./);
	assert.doesNotMatch(nothing, /<button|pim-shop-rows/);
});

test("the question lists each shop with where its words stand and one button that names what it does", () => {
	const rows = [
		shop({ value: "new", label: "New shop", on: false }),
		shop({ value: "gh", label: "Ghana shop", start: "Ghana, English", texts: [text(), text({ place: "ghana-accra", label: "Ghana, Accra, English", stage: approved, phrases: 12 })] }),
		shop({ value: "on", label: "Listed shop" }),
		shop({ value: "no", label: "Closed shop", on: false, not_here: "This product is on its Not Sold On list." }),
	];
	const html = page.shopChoiceHtml(view({ shops: shops(rows) }));
	assert.match(html, /One shop at a time\. Each shop has its own words and search phrases\. Choosing one changes nothing in the others\./);
	assert.equal((html.match(/<li class="pim-shop-row">/g) || []).length, 4);
	// Not prepared yet: the button says it starts.
	assert.match(html, /<strong>New shop<\/strong><span class="pim-shop-line">Not prepared yet\.<\/span><\/div><button type="button" class="pim-btn" data-act="shop-pick" data-shop="new" data-label="New shop">Prepare New shop<\/button>/);
	// Texts already there: each with its stage and its search phrases against the number advised.
	assert.match(html, /<strong>Ghana shop<\/strong><span class="pim-muted">Starts in Ghana, English<\/span><span class="pim-shop-line">Ghana, English: Draft, 4 of 10 search phrases<\/span><span class="pim-shop-line">Ghana, Accra, English: Approved, 12 of 10 search phrases<\/span>/);
	assert.match(html, /data-shop="gh" data-label="Ghana shop">Carry on with Ghana shop<\/button>/);
	// Sold there with nothing written for it.
	assert.match(html, /<strong>Listed shop<\/strong><span class="pim-shop-line">Sold here\. It shows the product&#39;s main words: nothing is written for this shop yet\.<\/span>/);
	// A shop the product may not go to says why and has no button.
	assert.match(html, /<strong>Closed shop<\/strong><span class="pim-shop-line">This product is on its Not Sold On list\.<\/span><\/div><\/li>/);
	assert.equal((html.match(/data-act="shop-pick"/g) || []).length, 3);
	// Which of them is the page's dark button is decided for the whole page (test_pim_home_main.js).
	assert.doesNotMatch(html, /primary/);
	// No store app says who sells there: nothing is said.
	assert.doesNotMatch(html, /Sold by/);
});

test("each shop says which company sells there, as the store app names it, and each company once", () => {
	const rows = [shop({ value: "gh", label: "Ghana shop", start: "Ghana, English" }), shop({ value: "tg", label: "Togo shop" })];
	const at = [{ sellers: { gh: ["First & Co", "Second"] } }, { sellers: { gh: ["Second"] } }, {}];
	const html = page.shopChoiceHtml(view({ shops: shops(rows) }, { in_shops: at }));
	assert.match(html, /<strong>Ghana shop<\/strong><span class="pim-muted">Sold by First &amp; Co, Second<\/span><span class="pim-muted">Starts in Ghana, English<\/span>/);
	assert.match(html, /<strong>Togo shop<\/strong><span class="pim-shop-line">/);
});

test("somebody who may not write is offered only what there is to look at", () => {
	const reader = { can_edit: false, words: { main_locale: "en-GH", can_copy: false, shared: [] } };
	const html = page.shopChoiceHtml(view({ shops: shops([shop({ value: "new", label: "New shop", on: false }), shop({ texts: [text()] })], { may_write: false }) }, reader));
	assert.equal((html.match(/data-act="shop-pick"/g) || []).length, 1);
	assert.match(html, /data-shop="gh" data-label="Ghana shop">Look at Ghana shop<\/button>/);
	assert.doesNotMatch(html, /Prepare New shop|Carry on with/);
});

test("what a shop is called is text, never markup", () => {
	const html = page.shopChoiceHtml(view({ shops: shops([shop({ value: 'a"b', label: "<b>Shop</b> & co" })]) }));
	assert.match(html, /<strong>&lt;b&gt;Shop&lt;\/b&gt; &amp; co<\/strong>/);
	assert.match(html, /data-shop="a&quot;b" data-label="&lt;b&gt;Shop&lt;\/b&gt; &amp; co">Prepare &lt;b&gt;Shop&lt;\/b&gt; &amp; co<\/button>/);
});

// ---- which market and language

test("once a shop is chosen the next question is its market, with the shop kept in sight", () => {
	const chosen = { shops: shops([shop({ on: false })]), dest: { shop: "gh", shopName: "Ghana shop" } };
	const asking = page.shopChoiceHtml(view(chosen, { versions: [{ sku: "S1", item: "ITEM-1" }] }));
	assert.match(asking, /<dl class="pim-shop-answers"><div><dt>Shop<\/dt><dd><strong>Ghana shop<\/strong> <span class="pim-muted">Not sold here yet<\/span> <button type="button" class="pim-btn small" data-act="shop-sell" data-shop="gh">Sell it at Ghana shop<\/button> <button type="button" class="pim-btn link" data-act="shop-other">Choose another shop<\/button><\/dd><\/div><\/dl>/);
	assert.match(asking, /<h3 class="pim-shop-ask" tabindex="-1">Which market and language is this for\?<\/h3>/);
	assert.match(asking, /A country means the whole country\./);
	assert.match(asking, /<p class="pim-muted" role="status">Reading what this shop&#39;s words can be for…<\/p>/);
	assert.doesNotMatch(asking, /Which shop are you preparing/);
	const html = page.shopChoiceHtml(view(Object.assign({ market: market() }, chosen)));
	assert.equal((html.match(/data-act="market-pick"/g) || []).length, 4);
	// A row without a place is every country the shop sells in, in that language.
	assert.match(html, /<li class="pim-shop-row"><div class="pim-shop-what"><strong>Every country it sells in, English \(Ghana\)<\/strong><span><span class="pim-muted">Not written<\/span><\/span><\/div><button type="button" class="pim-btn" data-act="market-pick" data-index="0" aria-label="Write for Every country it sells in, English \(Ghana\)">Write for this market<\/button><\/li>/);
	// Words that are there already are opened, not begun.
	assert.match(html, /<strong>Ghana, English \(Ghana\)<\/strong><span><span class="pim-muted">The whole country · <\/span><span class="pim-pill pim-gray">Draft<\/span><\/span><\/div><button type="button" class="pim-btn" data-act="market-pick" data-index="1" aria-label="Open Ghana, English \(Ghana\)">Open these words<\/button>/);
	assert.doesNotMatch(html, /market-all/);
});

test("a shop that says where its words start shows those rows first, and the rest one press away", () => {
	const chosen = { shops: shops([shop()]), dest: { shop: "gh", shopName: "Ghana shop" }, market: market({ start: { country: "Ghana", locale: "en-GH", label: "Ghana, English" } }) };
	const near = page.shopChoiceHtml(view(chosen));
	assert.equal((near.match(/data-act="market-pick"/g) || []).length, 2);
	assert.match(near, /data-index="1" aria-label="Open Ghana, English/);
	assert.match(near, /data-index="2" aria-label="Write for Ghana, Accra, English/);
	assert.match(near, /<button type="button" class="pim-btn" data-act="market-all">Another country or language<\/button>/);
	const all = page.shopChoiceHtml(view(Object.assign({}, chosen, { market_all: true })));
	assert.equal((all.match(/data-act="market-pick"/g) || []).length, 4);
	assert.doesNotMatch(all, /market-all/);
});

test("both answers stay in sight as two lines, each with its own way to change it", () => {
	const html = page.shopChoiceHtml(view({ shops: shops([shop({ texts: [text()] })]), local: words() }));
	assert.match(html, /<dt>Shop<\/dt><dd><strong>Ghana shop<\/strong> <span class="pim-muted">Sold here<\/span> <button type="button" class="pim-btn link" data-act="shop-other">Choose another shop<\/button><\/dd>/);
	assert.match(html, /<dt>Market and language<\/dt><dd><strong>Ghana · English \(Ghana\)<\/strong> <button type="button" class="pim-btn link" data-act="market-change">Change the market or language<\/button><\/dd>/);
	assert.doesNotMatch(html, /pim-shop-ask|shop-sell|Also prepared/);
	// No place means every country the shop sells in.
	const wide = page.shopChoiceHtml(view({ shops: shops([shop()]), local: words({ place: "", where: "" }) }));
	assert.match(wide, /<strong>Every country it sells in · English \(Ghana\)<\/strong>/);
	// Changing the market asks the second question again, and keeps the shop.
	const again = page.shopChoiceHtml(view({ shops: shops([shop()]), local: words(), market_open: true, dest: { shop: "gh", shopName: "Ghana shop" }, market: market() }));
	assert.match(again, /Which market and language is this for\?/);
	assert.doesNotMatch(again, /<dt>Market and language<\/dt>/);
});

test("a shop the product is not listed for says so, and the listing is one named press", () => {
	const off = { shops: shops([shop({ on: false })]), local: words() };
	const stocked = { versions: [{ sku: "S1", item: "ITEM-1" }] };
	assert.match(page.shopChoiceHtml(view(off, stocked)), /Not sold here yet<\/span> <button type="button" class="pim-btn small" data-act="shop-sell" data-shop="gh">Sell it at Ghana shop<\/button>/);
	// A product without a stock item cannot be listed yet: the line says when it will be, and offers no press the server would refuse.
	const early = page.shopChoiceHtml(view(off));
	assert.doesNotMatch(early, /shop-sell/);
	assert.match(early, /It goes on this shop&#39;s list once it has its stock item, in Step 2\. Its words can be written now\./);
	assert.equal(page.shopCanList({ versions: [{ sku: "S1", item: "" }] }), false);
	assert.equal(page.shopCanList({ versions: [{ sku: "S1", item: "ITEM-1" }] }), true);
	// Only whoever may change the product lists it, and never where the shop may not have it.
	assert.doesNotMatch(page.shopChoiceHtml(view(off, Object.assign({ can_edit: false }, stocked))), /shop-sell/);
	assert.doesNotMatch(page.shopChoiceHtml(view({ shops: shops([shop({ on: false, not_here: "Not sold on this shop." })]), local: words() }, stocked)), /shop-sell/);
	// After the press the line says what it did, and what it did not do.
	const added = page.shopChoiceHtml(view({ shops: shops([shop({ on: true, added: true })]), local: words() }));
	assert.match(added, /On this shop&#39;s list since just now\. It reaches the shop only after review and approval\./);
	assert.doesNotMatch(added, /shop-sell/);
});

test("the same words in every shop are named as that, with no market of a shop to change", () => {
	const html = page.shopChoiceHtml(view({ shops: shops([shop()]), local: words({ shop: "", shop_name: "", place: "togo", where: "Togo", language: "French", locale: "fr" }) }));
	assert.match(html, /<dt>Shop<\/dt><dd><strong>Every shop, the same words<\/strong> <button type="button" class="pim-btn link" data-act="shop-other">/);
	assert.match(html, /<strong>Togo · French<\/strong><\/dd>/);
	assert.doesNotMatch(html, /market-change|Sold here/);
});

test("the product's other texts are listed under the answers, each one press away", () => {
	const rows = [shop({ texts: [text(), text({ place: "ghana-accra", label: "Ghana, Accra, English", phrases: 11 })] }), shop({ value: "tg", label: "Togo shop", texts: [text({ place: "togo", locale: "fr", label: "Togo, French", stage: approved, phrases: 0 })] })];
	const html = page.shopChoiceHtml(view({ shops: shops(rows), local: words() }));
	assert.match(html, /<div class="pim-shop-others"><span class="pim-label">Also prepared for this product<\/span><ul>/);
	// The one on the page is not offered again.
	assert.equal((html.match(/data-act="dest-go"/g) || []).length, 2);
	assert.match(html, /<li><button type="button" class="pim-btn link" data-act="dest-go" data-shop="gh" data-label="Ghana shop" data-place="ghana-accra" data-locale="en-GH">Ghana shop<\/button> <span class="pim-muted">Ghana, Accra, English: Draft, 11 of 10 search phrases<\/span><\/li>/);
	assert.match(html, /data-shop="tg" data-label="Togo shop" data-place="togo" data-locale="fr">Togo shop<\/button> <span class="pim-muted">Togo, French: Approved, 0 of 10 search phrases<\/span>/);
});

// ---- what the step asks

test("Step 3 asks for the shop, its market, its words, and advises its search phrases", () => {
	const asked = (seen) => page.pathToDo(seen, "words").map((row) => [row.text, row.done, row.part, row.maybe, row.advice]);
	assert.deepEqual(asked(view({ shops: shops([shop()]) })), [
		["Choose the shop you are preparing", false, "dest", false, false],
		["Say which market and language it is for", false, "dest", false, false],
		["Give at least 10 search phrases its customers type", false, "phrases", true, true],
		["Write the title, the short and the full description", false, "copy", false, false],
	]);
	// A shop chosen, its market not yet: delivery is the shop's, so its line is there already.
	const chosen = asked(view({ shops: shops([shop()]), dest: { shop: "gh", shopName: "Ghana shop" } }));
	assert.deepEqual(chosen.map((row) => row[1]), [true, false, false, false, false]);
	assert.deepEqual(chosen[4], ["Read how this shop delivers it", false, "delivery", true, false]);
	// Everything known and written.
	const ready = view({ shops: shops([shop()]), local: words({ boxes: Object.assign({ search_words: "a" }, written), phrases: phrases(10) }), delivery: { shop: "gh", place: "ghana", answer: { state: "ready", title: "Delivery is set up" } } });
	assert.deepEqual(asked(ready).map((row) => row[1]), [true, true, true, true, true]);
	// The number advised is the server's.
	const more = asked(view({ shops: shops([shop()], { fewest: 12 }) }));
	assert.equal(more[2][0], "Give at least 12 search phrases its customers type");
});

test("a shop that has words and does not sell the product yet keeps a line open", () => {
	const texts = (seen) => page.pathToDo(seen, "words").map((row) => row.text);
	const line = "Put it on this shop's list, so that it is sold there";
	const off = { shops: shops([shop({ on: false, texts: [text()] })]), dest: { shop: "gh", shopName: "Ghana shop" } };
	const listing = (changes) => {
		const row = page.pathToDo(view(off, changes), "words")[1];
		return [row.text, row.done, row.part, row.maybe, row.note];
	};
	assert.deepEqual(listing({ versions: [{ sku: "S1", item: "ITEM-1" }] }), [line, false, "dest", false, ""]);
	// Without a stock item it cannot be listed yet, and the line says when: nobody is asked for it here.
	assert.deepEqual(listing(), [line, false, "dest", true, "after Step 2"]);
	// Whoever only writes words is told whose it is.
	assert.deepEqual(listing({ can_edit: false, versions: [{ sku: "S1", item: "ITEM-1" }] }), [line, false, "dest", true, "for a PIM Editor"]);
	// Sold there: the line is not asked. A shop that cannot sell it at all is not asked either.
	assert.equal(texts(view({ shops: shops([shop()]), dest: { shop: "gh", shopName: "Ghana shop" } })).includes(line), false);
	assert.equal(texts(view({ shops: shops([shop({ on: false, not_here: "Not sold in this shop." })]), dest: { shop: "gh", shopName: "Ghana shop" } })).includes(line), false);
	// No shop chosen yet: nothing to put anywhere.
	assert.equal(texts(view({ shops: shops([shop({ on: false })]) })).includes(line), false);
});

test("fewer search phrases than advised never keep the step open, and delivery never does", () => {
	const seen = view({ shops: shops([shop()]), local: words({ boxes: Object.assign({ search_words: "" }, written), phrases: phrases(2) }), delivery: { shop: "gh", place: "ghana", answer: { state: "missing", title: "No delivery set-up" } } });
	const rows = page.pathToDo(seen, "words");
	const open = rows.filter((row) => !row.done);
	assert.deepEqual(open.map((row) => [row.part, row.maybe]), [["phrases", true], ["delivery", true]]);
	assert.equal(open[0].advice, true);
	// The list of the step says "advised", never "needed" or "to do", for the phrases.
	const html = page.pathStageHtml(seen);
	assert.match(html, /Give at least 10 search phrases its customers type[^<]*<\/[a-z]+>\s*<[^>]+>advised/);
	assert.doesNotMatch(html, /search phrases its customers type[^<]*<\/[a-z]+>\s*<[^>]+>(needed|to do)/);
	// An answer asked for another shop says nothing about this one.
	const other = view({ shops: shops([shop()]), local: words(), delivery: { shop: "tg", answer: { state: "ready", title: "Delivery is set up" } } });
	assert.equal(page.pathToDo(other, "words").filter((row) => row.part === "delivery")[0].done, false);
	// Without a shop there is no delivery to read.
	const every = view({ shops: shops([shop()]), local: words({ shop: "", shop_name: "" }) });
	assert.equal(page.pathToDo(every, "words").filter((row) => row.part === "delivery").length, 0);
});

test("what goes well with it is asked only where the product has that part", () => {
	const part = (goes) => page.pathToDo(view({ shops: shops([shop()]) }, { goes_with: goes }), "words").filter((row) => row.part === "goes_with");
	assert.equal(part(undefined).length, 0);
	assert.deepEqual(part({ rows: [] }).map((row) => [row.text, row.done, row.maybe]), [["Choose what goes well with it", false, true]]);
	assert.equal(part({ rows: [{ name: "p2" }] })[0].done, true);
});

// ---- search phrases: advice

test("the search phrases card says its number is advice, and never that it is needed", () => {
	const html = page.shopPhrasesHtml(view({ shops: shops([shop()]), local: words({ boxes: { title: "", short_description: "", long_description: "", search_words: "osu hammer\nclaw hammer" }, phrases: phrases(2) }) }));
	assert.match(html, /^<section class="pim-card pim-shop-card" id="pim-s3-phrases"><h3 tabindex="-1">Search phrases customers type<\/h3>/);
	assert.match(html, /What people in Ghana type when they look for this, in their own words, from Ahrefs or heard in the shop\. One on each line, or with commas between them\. Aim for at least 10: that is advice, and you can go on with fewer\./);
	assert.match(html, /<textarea id="pim-l-search" rows="6" aria-label="Search phrases customers type" data-local="search_words">osu hammer\nclaw hammer<\/textarea>/);
	assert.match(html, /<p class="pim-length low">2 of at least 10 search phrases<\/p><div class="pim-advice"><p>Add at least 10 search phrases people in Ghana would type\.<\/p><\/div>/);
	assert.match(html, /Never list them inside the description\./);
	assert.doesNotMatch(html, /needed|required|must|primary/i);
	// Enough of them is said as good, with nothing more to advise.
	const enough = page.shopPhrasesHtml(view({ local: words({ phrases: phrases(10, { sent: [] }) }) }));
	assert.match(enough, /<p class="pim-length good">10 of at least 10 search phrases<\/p><div class="pim-advice"><\/div>/);
	// Where no place is named the shop is.
	assert.match(page.shopPhrasesHtml(view({ local: words({ place: "", where: "" }) })), /What people in Ghana shop type/);
});

test("somebody who only reads sees the phrases as the shop would get them, with no box", () => {
	const html = page.shopPhrasesHtml(view({ local: words({ can_edit: false, phrases: phrases(2) }) }));
	assert.doesNotMatch(html, /<textarea/);
	assert.match(html, /<ul><li>osu hammer<\/li><li>claw hammer<\/li><\/ul><p class="pim-length low">2 of at least 10 search phrases<\/p>/);
	assert.match(page.shopPhrasesHtml(view({ local: words({ can_edit: false }) })), /<p class="pim-help">Nothing written<\/p>/);
	// Neither how to write them nor the advice to write more is said to them as theirs to do.
	assert.doesNotMatch(html, /Aim for at least/);
	const few = page.shopPhrasesHtml(view({ local: words({ can_edit: false, phrases: phrases(2, { advice: ["Add at least 10."] }) }) }));
	assert.match(few, /The advice to whoever writes them:<\/p><p>Add at least 10\.<\/p>/);
	assert.doesNotMatch(page.shopPhrasesHtml(view({ local: words({ phrases: phrases(2, { advice: ["Add at least 10."] }) }) })), /advice to whoever/);
	// A text that takes no phrases has no card.
	assert.equal(page.shopPhrasesHtml(view({ local: words({ phrases: null }) })), "");
});

// ---- what customers read

test("for a product's first shop the boxes are the product's main words, and say so", () => {
	const html = page.shopCopyHtml(view({ shops: shops([shop()]), local: words() }));
	assert.match(html, /^<section class="pim-card pim-shop-card" id="pim-s3-copy" data-key="words"><h3 tabindex="-1">What customers of Ghana shop read<\/h3>/);
	assert.match(html, /These are the product&#39;s first words\. Every shop shows them until it has words of its own\. <button type="button" class="pim-btn link" data-act="words-own" data-own="1">Write words only for Ghana shop instead<\/button>/);
	assert.match(html, /data-box="text\.title"/);
	assert.doesNotMatch(html, /data-local="title"/);
});

test("a shop with words of its own, or a second shop, writes only its own boxes", () => {
	const own = page.shopCopyHtml(view({ shops: shops([shop()]), local: words({ boxes: Object.assign({ search_words: "" }, written) }) }, { text: mainText }));
	assert.match(own, /<input id="pim-l-title" type="text" maxlength="140" data-local="title" value="Claw hammer">/);
	assert.doesNotMatch(own, /data-box="text\.title"|first words|words-own/);
	// Nothing written for it while the main words are complete: it shows them, and says each shop does better with its own.
	const empty = page.shopCopyHtml(view({ shops: shops([shop()]), local: words() }, { text: mainText }));
	assert.match(empty, /<div class="pim-help">It shows the product&#39;s main words today\. Each shop does better with its own: write what should read differently for its customers\. A box you leave empty keeps the main words\. <button type="button" class="pim-btn link" data-act="words-own" data-own="0">Change the main words<\/button><\/div>/);
	assert.match(empty, /data-local="title"/);
	// With the advice on, the shop is named.
	const advised = page.shopCopyHtml(view({ shops: shops([shop()]), local: words() }, { text: mainText, words: { main_locale: "en-GH", can_copy: true, shared: [{ value: "gh", label: "Ghana shop" }] } }));
	assert.match(advised, /<div class="pim-note"><strong>Ghana shop has no words of its own for this product\.<\/strong> It shows the product&#39;s main words today\./);
	// The main words are in another language: they are not offered from a French text.
	const french = page.shopCopyHtml(view({ shops: shops([shop()]), local: words({ locale: "fr", language: "French" }) }, { text: mainText }));
	assert.doesNotMatch(french, /Change the main words/);
	// Somebody who writes for shops but may not change the product is not offered its main words.
	assert.doesNotMatch(page.shopCopyHtml(view({ shops: shops([shop()]), local: words() }, { text: mainText, can_edit: false })), /words-own/);
});

test("the card says what was sent back and what a copy still shares, and somebody who only reads gets no box", () => {
	const noted = page.shopCopyHtml(view({ local: words({ boxes: Object.assign({ search_words: "" }, written), sent_back_reason: "The title names another product.", look_again: true, copy_note: "The full description is still the one of Togo shop.", areas: ["Osu"], local_words: ["claw"] }) }, { text: mainText }));
	assert.match(noted, /<div class="pim-note pim-back" tabindex="-1"><strong>Sent back:<\/strong><p>The title names another product\.<\/p><\/div>/);
	assert.match(noted, /The main text has changed since this was approved\. Read it again and check that it is still right\./);
	assert.doesNotMatch(noted, /pim-main-now/);
	const against = { language: "English", boxes: [{ box: "title", text: "Claw hammer 16 oz" }] };
	const again = page.shopCopyHtml(view({ local: words({ locale: "fr", language: "French", boxes: Object.assign({ search_words: "" }, written), look_again: true, main_words: against }) }, { text: mainText }));
	assert.match(again, /<details class="pim-more pim-main-now" open><summary>The product&#39;s main words now, in English<\/summary><p class="pim-main-now-text"><strong>Title customers see<\/strong> Claw hammer 16 oz<\/p><\/details>/);
	assert.match(page.shopCopyHtml(view({ local: words({ locale: "fr", main_words: against }) }, { text: mainText })), /<details class="pim-more pim-main-now"><summary>/);
	assert.match(noted, /<div class="pim-local-copied"><div class="pim-note">The full description is still the one of Togo shop\.<\/div><\/div>/);
	assert.match(noted, /<summary>What to know about Ghana<\/summary><p><strong>Popular areas<\/strong> Osu<\/p><p><strong>What customers say<\/strong> claw<\/p>/);
	const read = page.shopCopyHtml(view({ local: words({ can_edit: false, boxes: Object.assign({ search_words: "" }, written), long_html: "<p>A hammer for every nail.</p>", phrases: null }) }, { can_edit: false }));
	assert.doesNotMatch(read, /<input|<textarea|words-own/);
	assert.match(read, /<span class="pim-label">Title customers see<\/span><div class="pim-formatted">Claw hammer<\/div>/);
	// The same words in every shop.
	assert.match(page.shopCopyHtml(view({ local: words({ shop: "", shop_name: "", boxes: Object.assign({ search_words: "" }, written) }) }, { text: mainText })), /<h3 tabindex="-1">What customers of every shop read<\/h3>/);
});

// ---- how the shop delivers it

test("delivery is the store app's answer, and while it is asked or could not be read the card says only that", () => {
	const at = { shops: shops([shop()]), local: words() };
	const asking = page.shopDeliveryHtml(view(at));
	assert.equal(asking, '<section class="pim-card pim-shop-card" id="pim-s3-delivery"><h3 tabindex="-1">How Ghana shop delivers it</h3><p class="pim-muted" role="status">Asking how this shop delivers…</p></section>');
	assert.match(page.shopDeliveryHtml(view(Object.assign({ delivery: { shop: "gh", place: "ghana" } }, at))), /Asking how this shop delivers…/);
	const failed = page.shopDeliveryHtml(view(Object.assign({ delivery: { shop: "gh", place: "ghana", failed: true } }, at)));
	assert.match(failed, /<p class="pim-muted" role="status">Delivery could not be read just now\. Reload the page to ask again\.<\/p>/);
	assert.doesNotMatch(failed, /pim-pill|Asking/);
	// An answer for another shop is not this shop's.
	assert.match(page.shopDeliveryHtml(view(Object.assign({ delivery: { shop: "tg", answer: { state: "ready", title: "Delivery is set up" } } }, at))), /Asking how this shop delivers…/);
	// The same words in every shop have no shop to deliver.
	assert.equal(page.shopDeliveryHtml(view({ local: words({ shop: "", shop_name: "" }) })), "");
});

test("each state of delivery is said in the answer's own words, green only when it is ready", () => {
	const tones = { ready: "green", missing: "orange", held: "orange", not_checked: "orange", off: "gray", unknown: "gray", something_new: "gray" };
	Object.keys(tones).forEach((state) => {
		const html = page.shopDeliveryHtml(view({ local: words(), delivery: { shop: "gh", place: "ghana", answer: { state: state, title: "Title of " + state } } }));
		assert.match(html, new RegExp('<p><span class="pim-pill pim-' + tones[state] + '">Title of ' + state + "</span></p>"), state);
		assert.doesNotMatch(html, /<ul|pim-note|<a /);
	});
});

test("the card names the market it answers for, and says so when the answer is for the shop as a whole", () => {
	const card = (answer, local, place) => page.shopDeliveryHtml(view({ local: words(local), delivery: { shop: "gh", place: place === undefined ? "ghana" : place, answer: answer } }));
	const ready = { state: "ready", title: "Delivery to Ghana is set up for Ghana shop", country: "Ghana" };
	// The store app answered for the country that was asked about: the heading and one line name it.
	const whole = card(Object.assign({ market: { country: "Ghana", where: "Ghana", answered: true } }, ready));
	assert.match(whole, /<h3 tabindex="-1">How Ghana shop delivers it in Ghana<\/h3>/);
	assert.match(whole, /<p class="pim-help pim-shop-delivery-for">This is for Ghana, the market you are preparing\.<\/p>/);
	// A place inside a country: the answer is for its country, and the line says which market that is.
	const inside = card(Object.assign({ market: { country: "Ghana", where: "Ghana, Accra", answered: true } }, ready), { place: "accra", where: "Ghana, Accra" }, "accra");
	assert.match(inside, /This is for Ghana, the country of the market you are preparing \(Ghana, Accra\)\./);
	// No place chosen, and a PIM Manager gave the shop its country: the answer is for that country.
	const own = card(Object.assign({ market: { country: "Ghana", where: "", answered: true } }, ready), { place: "", where: "" }, "");
	assert.match(own, /How Ghana shop delivers it in Ghana/);
	assert.match(own, /This is for Ghana, the country Ghana shop sells in\./);
	// A store app that takes no country answered for the shop as a whole: never shown as the market's.
	const older = card({ state: "ready", title: "Delivery is set up for Ghana shop", market: { country: "Togo", where: "Togo", answered: false } }, { place: "togo", where: "Togo" }, "togo");
	assert.match(older, /<h3 tabindex="-1">How Ghana shop delivers it<\/h3>/);
	assert.match(older, /This is for Ghana shop as a whole, not for Togo: delivery for one country is not known here\./);
	assert.doesNotMatch(older, /delivers it in Togo|This is for Togo,/);
	// Words for every country the shop sells in, and no country known for the shop: said as that.
	const every = card({ state: "ready", title: "Delivery is set up for Ghana shop" }, { place: "", where: "" }, "");
	assert.match(every, /This is for Ghana shop as a whole: these words are for every country it sells in\./);
	// Unknown says nothing about whom it is for.
	assert.doesNotMatch(card({ state: "unknown", title: "How this shop delivers is not known here" }), /pim-shop-delivery-for/);
});

test("an answer for another market of the same shop is never shown as this market's", () => {
	const togo = { shop: "gh", place: "togo", answer: { state: "ready", title: "Delivery to Togo is set up", market: { country: "Togo", where: "Togo", answered: true } } };
	const seen = view({ shops: shops([shop()]), local: words(), delivery: togo });
	const html = page.shopDeliveryHtml(seen);
	assert.match(html, /Asking how this shop delivers…/);
	assert.doesNotMatch(html, /Togo/);
	assert.equal(page.pathToDo(seen, "words").filter((row) => row.part === "delivery")[0].done, false);
	// The same answer, once the page is about that market, is shown.
	const there = view({ shops: shops([shop()]), local: words({ place: "togo", where: "Togo" }), delivery: togo });
	assert.match(page.shopDeliveryHtml(there), /How Ghana shop delivers it in Togo/);
	assert.equal(page.pathToDo(there, "words").filter((row) => row.part === "delivery")[0].done, true);
	// A shop whose market is not chosen yet is asked about as a whole, and that answer counts for it.
	const chosen = view({ shops: shops([shop()]), dest: { shop: "gh", shopName: "Ghana shop" }, delivery: { shop: "gh", place: "", answer: { state: "ready", title: "Delivery is set up" } } });
	assert.equal(page.pathToDo(chosen, "words").filter((row) => row.part === "delivery")[0].done, true);
});

test("the answer's lines, who can put it right and its links are shown as given, and a hold is said plainly", () => {
	const answer = {
		state: "held",
		title: "No delivery set-up fits it",
		lines: ["Wish: cold delivery", "<b>No</b> set-up of the shop is cold."],
		holds: true,
		who: "A PIM Manager",
		fix: { label: "Open the delivery set-ups", route: "/desk/bridge-delivery-setup?shop=gh&x=1" },
		change_wish: { label: "Change the delivery wish", route: "/desk/pim-home/product/p1/step-2" },
	};
	const html = page.shopDeliveryHtml(view({ local: words(), delivery: { shop: "gh", place: "ghana", answer: answer } }));
	assert.match(html, /<span class="pim-pill pim-orange">No delivery set-up fits it<\/span>/);
	assert.match(html, /<ul class="pim-shop-delivery"><li>Wish: cold delivery<\/li><li>&lt;b&gt;No&lt;\/b&gt; set-up of the shop is cold\.<\/li><\/ul>/);
	assert.match(html, /<div class="pim-note">A new listing of this product waits at Ghana shop until its delivery is put right\. Shops that have it already are not touched\.<\/div>/);
	// Who is a name from the store app ("A PIM Manager"), said as a sentence, never alone on a line.
	assert.match(html, /<p class="pim-help pim-shop-delivery-who">Who can put it right: A PIM Manager\.<\/p>/);
	assert.match(html, /<p><a class="pim-btn small" href="\/desk\/bridge-delivery-setup\?shop=gh&amp;x=1">Open the delivery set-ups<\/a><\/p><p><a class="pim-btn small" href="\/desk\/pim-home\/product\/p1\/step-2">Change the delivery wish<\/a><\/p>/);
	// A link without an address is no link.
	const bare = page.shopDeliveryHtml(view({ local: words(), delivery: { shop: "gh", place: "ghana", answer: { state: "unknown", title: "How this shop delivers is not known here", fix: { label: "Open", route: "" } } } }));
	assert.doesNotMatch(bare, /<a /);
	assert.doesNotMatch(bare, /waits at/);
});

// ---- the check of these words

test("the check of a shop's words has a plain button: the dark one is the way on", () => {
	const html = page.shopCheckHtml(view({ local: words({ stage: draft, can_send: true, boxes: Object.assign({ search_words: "" }, written) }) }));
	assert.match(html, /^<section class="pim-card pim-shop-card" id="pim-s3-check"><h3 tabindex="-1">The check of these words<\/h3><div class="pim-local-step"><span class="pim-pill pim-gray">Draft<\/span>/);
	assert.match(html, /These words are checked on their own, by a PIM Manager\. Send them when the search phrases and the words above are as you want them\./);
	assert.match(html, /<button class="pim-btn wide" data-act="local-send">Send these words for checking<\/button>/);
	assert.doesNotMatch(html, /class="pim-btn primary/);
	assert.match(html, /data-act="local-copy">Copy these words to another shop, country or language/);
	// Nothing written: nothing to check, and no button that sends nothing.
	const empty = page.shopCheckHtml(view({ local: words() }));
	assert.match(empty, /<span class="pim-pill pim-gray">Not written<\/span> <span class="pim-muted">Nothing is written for it yet, so there is nothing to check\.<\/span>/);
	assert.doesNotMatch(empty, /local-send/);
	// Words that are in the shops stay there until the new ones are approved.
	assert.match(page.shopCheckHtml(view({ local: words({ stage: draft, live: true }) })), /The shops keep the approved words until these are approved\./);
});

test("the list of the other shops says how far the words are that were saved a moment ago", () => {
	const two = text({ place: "togo", locale: "fr", label: "Togo, French", phrases: 10 });
	const seen = view({ shops: shops([shop({ texts: [text({ phrases: 10 }), two] })]) });
	const saved = words({ place: "togo", locale: "fr", stage: approved, phrases: phrases(3) });
	assert.equal(page.shopTextSaved(seen, saved), true);
	assert.equal(two.phrases, 3);
	assert.equal(two.stage.key, "approved");
	assert.equal(seen.shops.shops[0].texts[0].phrases, 10);
	// A text the list does not have yet: the list is read again.
	assert.equal(page.shopTextSaved(seen, words({ place: "nigeria" })), false);
	assert.equal(page.shopTextSaved(view(), saved), false);
});

// ---- the step as a whole

test("the cards of a destination come only once shop and market are both known", () => {
	assert.equal(page.shopStepHtml(view({ shops: shops([shop()]) })), "");
	assert.equal(page.shopStepHtml(view({ shops: shops([shop()]), dest: { shop: "gh", shopName: "Ghana shop" } })), "");
	assert.equal(page.shopStepHtml(view({ shops: shops([shop()]), local: words(), market_open: true })), "");
	const html = page.shopStepHtml(view({ shops: shops([shop()]), local: words() }));
	const order = ['id="pim-s3-phrases"', 'id="pim-s3-copy"', 'id="pim-s3-delivery"', 'id="pim-s3-check"'].map((part) => html.indexOf(part));
	assert.ok(order.every((at, index) => at > -1 && (!index || at > order[index - 1])), String(order));
	// Whoever approves the words has the question right under what they read, and reads nothing twice.
	const checks = page.shopStepHtml(view({ shops: shops([shop()]), local: words({ can_edit: false, can_approve: true, sent_by: "Ama", stage: { key: "check", label: "Being checked", tone: "blue" }, phrases: phrases(2) }) }));
	const asked = ['id="pim-s3-phrases"', 'id="pim-s3-copy"', 'id="pim-s3-check"', 'data-act="local-approve"', 'id="pim-s3-delivery"'].map((part) => checks.indexOf(part));
	assert.ok(asked.every((at, index) => at > -1 && (!index || at > asked[index - 1])), String(asked));
	assert.equal(checks.split("osu hammer").length, 2);
	// The same words in every shop: no delivery card.
	const every = page.shopStepHtml(view({ shops: shops([shop()]), local: words({ shop: "", shop_name: "", place: "togo", where: "Togo" }) }));
	assert.doesNotMatch(every, /pim-s3-delivery/);
	assert.match(every, /pim-s3-phrases[\s\S]*pim-s3-copy[\s\S]*pim-s3-check/);
});

test("the whole of Step 3 for a chosen shop and market has the question answered above its cards", () => {
	const html = page.stagedHtml(view({ shops: shops([shop({ texts: [text()] })]), local: words({ stage: draft, can_send: true }), delivery: { shop: "gh", place: "ghana", answer: { state: "ready", title: "Delivery is set up" } }, till: { rows: [{ answer: true, missing: [] }] } }, { text: mainText }));
	assert.match(html, /<p class="pim-stage-eyebrow">Prepare product · Step 3 of 4<\/p>/);
	const order = ["General details saved. Company SKU assigned.", 'class="pim-stage-title"', 'id="pim-s3-dest"', "<dt>Market and language</dt>", 'id="pim-s3-phrases"', 'id="pim-s3-copy"', 'id="pim-s3-delivery"', 'id="pim-s3-check"', '<footer class="pim-stage-foot">'].map((part) => html.indexOf(part));
	assert.ok(order.every((at, index) => at > -1 && (!index || at > order[index - 1])), String(order));
	// One dark button on the whole page: the way on.
	const dark = html.match(/<button[^>]*class="pim-btn[^"]*\bprimary\b[^"]*"[^>]*>[^<]*/g) || [];
	assert.equal(dark.length, 1, dark.join(" | "));
	assert.match(dark[0], /data-act="path-next" data-step="pictures">Continue to pictures/);
});
