// Words for a shop (D74): what the picker lists, shop first, and what the page says about search
// phrases and copies. The rules themselves are the server's (services/local_text.py).

const test = require("node:test");
const assert = require("node:assert/strict");

const page = require("./support/pim_home_page.js");

const none = { key: "none", label: "Not written", tone: "gray" };
const draft = { key: "draft", label: "Draft", tone: "gray" };

function row(place, locale, label, country, more) {
	return Object.assign({ place: place, locale: locale, label: label, stage: none, yours: false, country: country || "", hint: "" }, more || {});
}

function choices(changes) {
	return Object.assign(
		{
			main_label: "Everywhere, English (main text)",
			rows: [
				row("", "fr", "Everywhere, French"),
				row("ghana", "en-GH", "Ghana, English", "Ghana", { hint: "The whole country" }),
				row("ghana-accra", "en-GH", "Ghana, Accra, English", "Ghana", { stage: draft }),
				row("togo", "en-GH", "Togo, English", "Togo", { hint: "The whole country" }),
				row("togo", "fr", "Togo, French", "Togo", { hint: "The whole country" }),
				row("togo-lome", "fr", "Togo, Lomé, French", "Togo"),
			],
			shops: [
				{ value: "gh", label: "Ghana shop", written: 2, hint: "" },
				{ value: "tg", label: "Togo shop", written: 0, hint: "Togo, French" },
			],
			start: {},
			every_shop: 1,
		},
		changes || {}
	);
}

function words(changes) {
	return Object.assign(
		{
			place: "ghana-accra",
			shop: "gh",
			place_name: "Accra (Ghana shop)",
			locale: "en-GH",
			label: "Ghana, Accra, Ghana shop, English",
			stage: draft,
			boxes: { title: "", short_description: "", long_description: "", search_words: "osu hammer" },
			instead: {},
			areas: [],
			local_words: [],
			phrases: { count: 1, fewest: 10, sent: ["osu hammer"], advice: ["Add at least 10 search phrases people in Accra would type."] },
			copy_note: "",
			can_copy: true,
			can_edit: true,
			can_send: true,
		},
		changes || {}
	);
}

test("the picker asks for the shop first, and every shop is the second choice", () => {
	const html = page.wordsOptionsHtml(choices(), {}, "");
	const order = ["data-main", "Everywhere, French", "Which shop are these words for?", "Ghana shop", "Togo shop", "Second choice: the same words in every shop", 'data-shop=""'].map((part) => html.indexOf(part));
	assert.ok(order.every((at, index) => at > -1 && (!index || at > order[index - 1])), html);
	assert.match(html, /Togo shop<\/strong><span class="pim-muted">Togo, French<\/span>/);
	assert.match(html, /Ghana shop<\/strong><span class="pim-muted">2 texts<\/span>/);
	assert.match(html, /Each shop does better with its own words\. · 1 text</);
	assert.match(html, /Each shop does better with its own words\./);
	// No place is offered before the shop is chosen.
	assert.doesNotMatch(html, /Ghana, Accra, English/);
	assert.equal(page.wordsSheetTitle({}), "Words for");
});

test("a shop that says nothing shows every row, as the picker always did", () => {
	const answer = choices({ rows: [row("", "en-GH", "Everywhere, English")].concat(choices().rows) });
	const mine = page.wordsRowsFor(answer, { shop: "gh" });
	assert.equal(mine.narrowed, false);
	assert.deepEqual(mine.rows.map((item) => item.index), [0, 1, 2, 3, 4, 5, 6]);
	const html = page.wordsOptionsHtml(answer, { shop: "gh", shopName: "Ghana shop" }, "");
	assert.doesNotMatch(html, /data-all/);
	assert.match(html, /data-back/);
	assert.match(html, /Ghana, English<\/strong><span class="pim-muted">The whole country · <\/span><span class="pim-muted">Not written/);
	assert.match(html, /pim-pill pim-gray">Draft/);
	assert.equal(page.wordsSheetTitle({ shop: "gh", shopName: "Ghana shop" }), "Words for Ghana shop");
});

test("a shop with a country and a language starts there, and the rest waits behind a button", () => {
	const answer = choices({ start: { country: "Togo", locale: "fr", label: "Togo, French" } });
	const mine = page.wordsRowsFor(answer, { shop: "tg" });
	assert.equal(mine.narrowed, true);
	assert.deepEqual(mine.rows.map((item) => item.row.label), ["Togo, French", "Togo, Lomé, French"]);
	assert.match(page.wordsOptionsHtml(answer, { shop: "tg" }, ""), /data-all><strong>Another country or language/);
	const all = page.wordsRowsFor(answer, { shop: "tg", all: true });
	assert.equal(all.rows.length, 6);
	assert.equal(all.narrowed, false);
	// A language no place of the country is written in leaves the country's rows, in every language.
	const other = page.wordsRowsFor(choices({ start: { country: "Togo", locale: "pt" } }), { shop: "tg" });
	assert.deepEqual(other.rows.map((item) => item.row.locale), ["en-GH", "fr", "fr"]);
	// A country no place is switched on for changes nothing.
	assert.equal(page.wordsRowsFor(choices({ start: { country: "Benin" } }), { shop: "tg" }).narrowed, false);
});

test("words for every shop are for a place; the main text of a language stays on the first list", () => {
	const mine = page.wordsRowsFor(choices(), { shop: "" });
	assert.deepEqual(mine.rows.map((item) => item.row.place), ["ghana", "ghana-accra", "togo", "togo", "togo-lome"]);
	assert.equal(page.wordsSheetTitle({ shop: "" }), "Words for every shop");
});

test("a site without shops keeps the one list it had", () => {
	const html = page.wordsOptionsHtml(choices({ shops: [] }), {}, "");
	assert.match(html, /data-main/);
	assert.match(html, /Everywhere, French/);
	assert.match(html, /Togo, Lomé, French/);
	assert.doesNotMatch(html, /Second choice|data-back|data-shop/);
});

test("a copy goes to a shop and a place, never onto a main text", () => {
	const first = page.wordsOptionsHtml(choices(), { copy: true }, "");
	assert.doesNotMatch(first, /data-main|Everywhere, French/);
	assert.match(first, /Which shop are the words copied to\?/);
	const rows = page.wordsRowsFor(choices({ shops: [] }), { copy: true });
	assert.ok(rows.rows.every((item) => item.row.place));
	assert.equal(page.wordsSheetTitle({ copy: true }), "Copy these words to");
	assert.equal(page.wordsSheetTitle({ copy: true, shop: "tg", shopName: "Togo shop" }), "Copy to Togo shop");
});

test("searching finds a shop by its name or by where it starts, and a town without its accent", () => {
	assert.match(page.wordsOptionsHtml(choices(), {}, "french"), /Togo shop/);
	assert.doesNotMatch(page.wordsOptionsHtml(choices(), {}, "french"), /Ghana shop/);
	const html = page.wordsOptionsHtml(choices(), { shop: "tg" }, "lome");
	assert.match(html, /Togo, Lomé, French/);
	assert.doesNotMatch(html, /Ghana, English/);
});

test("the box for search phrases says where they go, how many there are and what to add", () => {
	const html = page.localHtml({ local: words() });
	assert.match(html, /sent to the shop as tags or search words/);
	assert.doesNotMatch(html, /customers do not see them/);
	assert.match(html, /1 of at least 10 search phrases/);
	assert.match(html, /Add at least 10 search phrases people in Accra would type\./);
	const enough = page.localHtml({ local: words({ phrases: { count: 12, fewest: 10, sent: [], advice: [] } }) });
	assert.match(enough, /12 of at least 10 search phrases/);
	assert.doesNotMatch(enough, /Add at least/);
});

test("whoever checks reads the phrases as the shop gets them", () => {
	const html = page.localHtml({ local: words({ can_edit: false, can_send: false, can_approve: true, sent_by: "Ama", long_html: "" }) });
	assert.match(html, /<li>osu hammer<\/li>/);
	assert.match(html, /Add at least 10 search phrases/);
	assert.doesNotMatch(html, /<textarea/);
});

test("a copy says what is still its source's, and the note goes when nothing is", () => {
	const note = "Copied from Ghana, Accra, English and still to be translated into French: the short description.";
	assert.match(page.localHtml({ local: words({ copy_note: note }) }), /pim-note">Copied from Ghana, Accra, English/);
	assert.match(page.localHtml({ local: words() }), /<div class="pim-local-copied"><\/div>/);
});

test("copying is offered to whoever may write, on words for a shop and on the main text", () => {
	assert.match(page.localHtml({ local: words() }), /data-act="local-copy">Copy these words to another shop, country or language/);
	assert.doesNotMatch(page.localHtml({ local: words({ can_copy: false }) }), /local-copy/);
	const french = words({ place: "", shop: "", can_send: false, phrases: null });
	assert.match(page.localHtml({ local: french }), /Checked together with the product\.<\/p><p class="pim-copy-words"><button[^>]*data-act="local-copy"/);
});

function productView(shared, local) {
	return { local: local || null, product: { words: { main_locale: "en-GH", can_copy: true, shared: shared } } };
}

test("with the advice on, each shop without words of its own is named with a way to write them", () => {
	const html = page.wordsForHtml(productView([{ value: "gh", label: "Ghana shop" }, { value: "tg", label: "Togo shop" }]));
	assert.match(html, /These shops have no words of their own for this product: Ghana shop, Togo shop\./);
	assert.match(html, /Each shop does better with its own words\. Write them, or copy and change them\./);
	assert.match(html, /data-act="words-shop" data-shop="tg" data-label="Togo shop">Write words for Togo shop/);
	assert.match(page.wordsForHtml(productView([{ value: "tg", label: "Togo shop" }])), /Togo shop has no words of its own for this product\./);
	// It stands above the words of a place too, because the shops are the product's.
	assert.match(page.wordsForHtml(productView([{ value: "tg", label: "Togo shop" }], words())), /Togo shop has no words of its own/);
});

test("with the advice off, or nothing to say, the words part is as it was", () => {
	const plain = page.wordsForHtml(productView([]));
	assert.doesNotMatch(plain, /pim-note|words-shop/);
	assert.match(plain, /Everywhere, main text/);
	assert.match(plain, /data-act="local-copy"/);
	// Somebody who may not write gets no button, and a product read before this release has no words part.
	assert.doesNotMatch(page.wordsForHtml({ local: null, product: { words: { can_copy: false, shared: [] } } }), /local-copy/);
	assert.doesNotMatch(page.wordsForHtml({ local: null, product: {} }), /local-copy|pim-note/);
});

test("a product counted on My Work for its shops opens at its words", () => {
	const row = { name: "p1", product_name: "Hammer", brand: "", kind: "", stage: draft, left: 0, part: "words" };
	const home = { first_name: "Ama", can_add: false, photos: [], checks: false, counts: { drafts: 0, waiting: 0, approved: 0 } };
	const html = page.homeHtml(Object.assign({ groups: [{ key: "local_shared", title: "Products in shops without words of their own", count: 1, rows: [row] }] }, home));
	assert.match(html, /href="\/desk\/pim-home\/product\/p1\/words" data-go="product" data-name="p1" data-part="words"/);
	const usual = page.homeHtml(Object.assign({ groups: [{ key: "mine", title: "Finish what you started", count: 1, rows: [Object.assign({}, row, { part: undefined })] }] }, home));
	assert.match(usual, /href="\/desk\/pim-home\/product\/p1" data-go="product" data-name="p1">/);
});

test("words that say the same as another shop's are warned about on the page, and nothing is refused", () => {
	const same = { shop: "Matlao shop (Ghana)", boxes: "the short description, the full description", for: "CETECH web shop" };
	const html = page.sameAsHtml({ same_as: same });
	assert.match(html, /These words say the same as the words for Matlao shop \(Ghana\)/);
	assert.match(html, /The same: the short description, the full description\./);
	assert.match(html, /Change what is different for CETECH web shop\./);
	assert.match(html, /You can still send them as they are\./);
	assert.ok(!/must|cannot|refused/i.test(html));
	assert.equal(page.sameAsHtml({ same_as: null }), "");
	assert.equal(page.sameAsHtml({}), "");
	// A shop's name is shown as text.
	assert.ok(!page.sameAsHtml({ same_as: { shop: "<b>x</b>", boxes: "", for: "" } }).includes("<b>x</b>"));
});
