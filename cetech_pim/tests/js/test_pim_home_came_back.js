// A shop's words that a PIM Manager sent back (D81 point 18): the reason stands above the box it is
// about, one dark button leads from there to sending them again, whoever checks them again reads what
// was asked and what changed, and "Review and publish" never calls them a draft. What is kept and who
// may do what is the server's (services/local_text.py, test_local_text.py).

const test = require("node:test");
const assert = require("node:assert/strict");

require("../../public/js/pim_journey.js");
const page = require("./support/pim_home_page.js");

const STEPS = ["Check photos and documents", "Set up the product for sale", "Prepare a shop and market", "Choose and check pictures", "Review and publish"].map((title, at) => ({
	key: ["source", "general", "words", "pictures", "publish"][at],
	number: at < 4 ? at + 1 : 0,
	of: 4,
	title: title,
}));
const stage = (key, label) => ({ key: key, label: label || key, tone: "gray" });
const written = { title: "Lanterne", short_description: "Une lanterne.", long_description: "Six heures de lumière.", search_words: "" };
const REASON = "The pack says eight hours.\nWrite huit heures.";

function back(changes) {
	return Object.assign({ reason: REASON, box: "long_description", by: "A Manager", mine: false, with: "An Editor", changed: [], right: false }, changes || {});
}

// An approved product: only the words of one shop are open here.
function product(changes) {
	return Object.assign(
		{
			name: "p1", product_name: "Lantern", stage: stage("approved", "Approved"), text: { title: "Lantern", short_description: "A lantern.", long_description: "Eight hours.", long_html: "", formatted: false },
			details: [], pictures: [{ name: "m1", url: "/a.png", is_main: 1, label: "Front", alt_text: "Front" }], documents: [], versions: [{ sku: "S1", item: "ITEM-1", sold_as: [] }], differs_by: [], places: [], left: [], later: [], given_to: [],
			can_edit: false, can_send: false, primary_category: "lanterns", general: { done: { by: "Ama", on: "26 Dec" }, can_press: false, company_skus: {}, companies: [], without_code: 0 },
			words: { main_locale: "en-GH", can_copy: true, shared: [] }, path: { at: "publish", steps: STEPS, paper_kinds: [] },
		},
		changes || {}
	);
}

function words(changes) {
	return Object.assign(
		{
			name: "L1", place: "togo", shop: "tg", shop_name: "Togo shop", place_name: "Togo (Togo shop)", where: "Togo", language: "French", locale: "fr", label: "Togo, Togo shop, French", stage: stage("sent_back", "Sent back"),
			boxes: Object.assign({}, written), long_html: "<p>Six heures de lumière.</p>", instead: {}, areas: [], local_words: [], phrases: { count: 10, fewest: 10, sent: ["lampe solaire"], advice: [] }, copy_note: "", can_copy: true, can_edit: true, can_send: true,
			sent_back_reason: REASON, back: back(),
		},
		changes || {}
	);
}

const text = (changes) => Object.assign({ place: "togo", locale: "fr", label: "Togo, French", phrases: 10, own_words: true, stage: stage("sent_back", "Sent back"), yours: false, mine: true, with: "An Editor", back: back() }, changes || {});
const shops = (...texts) => ({ may_write: true, fewest: 10, shops: [{ value: "tg", label: "Togo shop", on: true, fixed: false, not_here: "", start: "", texts: texts }] });

function view(changes, more) {
	return Object.assign({ name: "product", id: "p1", step: "words", product: product(changes), chosen: {}, items: {}, sold_as: "1 piece", open: null, prices: null, clashes: [], local: words(), shops: shops(text()) }, more || {});
}

const darks = (html) => (html.match(/<(?:button|label|a)[^>]*class="pim-btn[^"]*\bprimary\b[^>]*>[^<]*/g) || []).map((tag) => tag.replace(/^.*>/, ""));
const lines = (seen) => page.pathToDo(seen, "words").filter((row) => !row.maybe).map((row) => [row.text, row.done]);

test("the reason stands right above the box it is about, and nowhere else", () => {
	const html = page.stagedHtml(view());
	assert.equal(html.split("Write huit heures.").length, 2);
	assert.match(html, /<div class="pim-local-back" data-back-for="long_description"><div class="pim-note pim-back" tabindex="-1"><strong>A Manager sent these words back:<\/strong><p>The pack says eight hours\.<br>Write huit heures\.<\/p><\/div><\/div><div class="pim-field"><label for="pim-l-long">Full description/);
	// About the search phrases: above their own box, on their own card.
	const phrases = page.shopPhrasesHtml(view({}, { local: words({ back: back({ box: "search_words" }) }) }));
	assert.match(phrases, /Write huit heures\.<\/p><\/div><\/div><div class="pim-field"><textarea id="pim-l-search"/);
	// About no box: above all of them.
	const all = page.shopCopyHtml(view({}, { local: words({ back: back({ box: "" }) }) }));
	assert.ok(all.indexOf("Write huit heures.") < all.indexOf('id="pim-l-title"'));
});

test("putting it right is the one dark button, and once the box is changed it is sending them again", () => {
	const before = view();
	assert.deepEqual(lines(before)[0], ["Put right what came back: Full description", false]);
	assert.deepEqual(darks(page.stagedHtml(before)), ["Next: Put right what came back: Full description"]);
	assert.ok(page.stagedHtml(before).includes('data-act="path-need" data-part="back"'));
	// It may be sent unchanged: that button is there and is plain.
	assert.match(page.shopCheckHtml(before), /<button class="pim-btn wide" data-act="local-send">Send these words for checking</);
	const after = view({}, { local: words({ back: back({ changed: ["long_description"], right: true }) }) });
	assert.deepEqual(lines(after)[0], ["Put right what came back: Full description", true]);
	const html = page.stagedHtml(after);
	assert.deepEqual(darks(html), ["Send these words for checking again"]);
	assert.ok(html.includes("Changed since then: Full description. Send these words for checking again when they are right."));
	// The way on sends them, so the card of the check does not offer the same twice.
	assert.equal(html.split('data-act="local-send"').length, 2);
});

test("the row of steps does not call Step 3 done while its words are to be put right", () => {
	const note = (seen) => page.pathRows(seen).filter((row) => row.key === "words")[0].note;
	assert.equal(note(view()), "Step 3 · Sent back: put this right");
	assert.equal(note(view({}, { local: words({ stage: stage("approved"), sent_back_reason: "", back: null, can_send: false }) })), "Step 3 · Done");
});

test("on a product that is still being prepared the words are sent first, and the step can be left", () => {
	const seen = view({ can_edit: true, can_send: true, stage: stage("draft"), path: { at: "words", steps: STEPS, paper_kinds: [] } }, { local: words({ back: back({ changed: ["long_description"], right: true }) }) });
	const html = page.pathFootHtml(seen);
	assert.ok(html.includes(">Continue to pictures<"));
	assert.ok(/pim-stage-on" data-act="local-send">Send these words for checking again/.test(html), html);
	// Words that never came back go with the product, from Review and publish.
	const first = view(seen.product, { local: words({ stage: stage("draft"), sent_back_reason: "", back: null }) });
	assert.ok(/pim-stage-on" data-act="path-next"[^>]*>Continue to pictures/.test(page.pathFootHtml(first)));
	assert.ok(!lines(first).some((row) => row[0].startsWith("Send these words")));
});

test("words written on an approved product are sent from where they are written, and then the page says who is next", () => {
	const seen = view({}, { local: words({ stage: stage("draft"), sent_back_reason: "", back: null }), shops: shops(text({ stage: stage("draft"), back: null })) });
	assert.deepEqual(darks(page.stagedHtml(seen)), ["Send these words for checking"]);
	const sent = { local: words({ stage: stage("check", "Being checked"), sent_back_reason: "", back: null, can_edit: false, can_send: false, own: true }), shops: shops(text({ stage: stage("check"), back: null })) };
	const html = page.pathFootHtml(view({}, sent));
	assert.ok(/pim-stage-on" data-act="leave">Return to My Work/.test(html), html);
	assert.ok(html.includes("A PIM Manager reads these words next."));
	// Another set of words is still to be sent: that comes first.
	sent.shops = shops(text({ stage: stage("check"), back: null }), text({ place: "", stage: stage("draft"), back: null }));
	const other = page.pathFootHtml(view({}, sent));
	assert.ok(/pim-stage-on" data-act="publish-words" data-shop="tg" data-label="Togo shop" data-place="" data-locale="fr">Next: Open the words for Togo shop \(Togo, French\)/.test(other), other);
});

test("whoever sent them back is not told to put them right", () => {
	const local = words({ back: back({ mine: true }) });
	const html = page.stagedHtml(view({ can_edit: true, stage: stage("draft") }, { local: local, shops: shops(text({ mine: false, back: back({ mine: true }) })) }));
	assert.ok(html.includes("You sent these words back to An Editor:"));
	assert.ok(!html.includes("Put right what came back"));
	assert.ok(!darks(html)[0].startsWith("Send these words"));
	// They came from My Work to check these words: the way on is what waits next, or the way back.
	const answered = { local: local, words_answered: "L1", after: null };
	assert.ok(/pim-stage-on" data-act="leave">Return to My Work/.test(page.pathFootHtml(view({ can_edit: true, stage: stage("draft") }, answered))));
	answered.after = { name: "p2", product_name: "Kettle", label: "Ghana shop, Ghana, English", words_for: { shop: "gh", locale: "en-GH", place: "ghana" } };
	const next = page.pathFootHtml(view({ can_edit: true, stage: stage("draft") }, answered));
	assert.ok(next.includes("Next to check: Kettle, the words for Ghana shop, Ghana, English"));
	assert.ok(next.includes(page.esc(JSON.stringify(["product", "p2", "step-3", "gh", "en-GH", "ghana"]))));
});

test("whoever checks them again reads what was asked and what was changed", () => {
	const local = words({ stage: stage("check", "Being checked"), sent_back_reason: "", can_edit: false, can_send: false, can_approve: true, sent_by: "An Editor", back: back({ changed: ["long_description"], right: true, mine: true }) });
	const html = page.stagedHtml(view({}, { local: local, shops: shops(text({ stage: stage("check"), yours: true, back: null })) }));
	assert.ok(html.includes("You sent these words back before:"));
	assert.ok(html.includes("Changed since then: Full description."));
	assert.ok(html.includes('Full description</span> <span class="pim-need">changed since it came back</span>'));
	assert.deepEqual(darks(html), ["Approve these words"]);
	const same = page.shopCopyHtml(view({}, { local: Object.assign({}, local, { back: back({ changed: ["title"] }) }) }));
	assert.ok(same.includes("Changed since then: Title customers see. Not changed: Full description."));
	assert.ok(page.shopCopyHtml(view({}, { local: Object.assign({}, local, { back: back() }) })).includes("Nothing was changed since then."));
	// Not known: nothing is said about it.
	assert.ok(!/since then/.test(page.shopCopyHtml(view({}, { local: Object.assign({}, local, { back: back({ changed: null, right: true }) }) }))));
});

test("Review and publish says that they came back, and leads to them before they are sent again", () => {
	const act = (texts, changes, more) => page.publishActHtml(Object.assign(view(changes, { shops: shops(...texts) }), { step: "publish" }, more || {}));
	const mine = act([text()]);
	assert.ok(mine.includes("came back: “The pack says eight hours.\nWrite huit heures.”"));
	assert.ok(!mine.includes("still a draft"));
	assert.deepEqual(darks(mine), ["Next: Put the words for Togo shop right"]);
	const changed = act([text({ back: back({ changed: ["long_description"], right: true }) })]);
	assert.ok(changed.includes("came back and were changed since"));
	assert.deepEqual(darks(changed), ["Next: Send the words for Togo shop for checking"]);
	// The manager who has just sent them back, with nothing else that waits.
	const manager = act([text({ mine: false, back: back({ mine: true }) })], {}, { did: { words: "sent_back", label: "Togo, Togo shop, French", with: "An Editor" }, after: null });
	assert.ok(manager.includes("The words for Togo, Togo shop, French went back to An Editor with what has to change."));
	assert.ok(!manager.includes("still a draft"));
	assert.deepEqual(darks(manager), []);
	// A draft that somebody else wrote is not the reader's to send after the approval.
	assert.deepEqual(darks(act([text({ stage: stage("draft"), mine: false, back: null })])), []);
	assert.ok(act([], {}, { did: { words: "approved", label: "Togo, French" }, after: null }).includes("The words for Togo, French are approved."));
});

test("approved words on a main text that was changed are read again by a manager, who keeps them or sends them back", () => {
	const local = words({ stage: stage("approved", "Approved"), sent_back_reason: "", back: null, can_send: false, look_again: true, can_confirm: true });
	const row = text({ stage: stage("approved"), mine: false, back: null, look_again: true, yours: true });
	const html = page.stagedHtml(view({}, { local: local, shops: shops(row) }));
	assert.deepEqual(darks(html), ["These words are still right"]);
	assert.ok(html.includes('data-act="local-back">Send back<'));
	assert.equal(page.pathToDo(view({}, { local: local, shops: shops(row) }), "words")[0].text, "Read these words again: are they still right on the new main text?");
	const seen = (texts, more) => page.publishActHtml(Object.assign(view({}, { shops: shops(...texts) }), { step: "publish" }, more || {}));
	const asks = seen([row]);
	assert.deepEqual(darks(asks), ["Next: Read the words for Togo shop again"]);
	assert.ok(asks.includes("were approved before the main text was changed. Customers there go on reading them."));
	assert.ok(page.publishWordsHtml(view({}, { shops: shops(row) })).includes("Approved before the main text was changed."));
	assert.ok(seen([], { did: { words: "still_right", label: "Togo, French" }, after: null }).includes("The words for Togo, French stay as they are."));
	assert.equal(page.rowNext({ step: { key: "words", number: 3 }, words_for: { shop: "tg", locale: "fr" }, stage: stage("approved") }, "local"), "The main text has changed: read these words again");
	// Whoever may not approve them reads the note, and nothing is asked.
	const reads = page.stagedHtml(view({}, { local: words({ stage: stage("approved"), sent_back_reason: "", back: null, can_send: false, look_again: true }) }));
	assert.ok(reads.includes("The main text has changed since this was approved."));
	assert.ok(!reads.includes("still-right"));
});

test("an approved product that was opened again asks what to change, and goes on as usual once something is", () => {
	const ready = { can_edit: true, can_send: true, stage: stage("draft", "Draft"), checkers: ["A Reviewer"] };
	const more = { source: { name: "s1", text: "Lantern", checked: { by: "Ama", on: "26 Dec" } }, shops: shops(text({ stage: stage("draft"), back: null })), step: "publish" };
	const act = (changes) => page.publishActHtml(Object.assign(view(Object.assign({}, ready, changes)), more));
	const asks = act({ reopened: { unchanged: true } });
	assert.ok(asks.includes("What do you want to change?"));
	assert.ok(asks.includes("The shops go on with the approved version until the new one is approved."));
	assert.equal((asks.match(/data-act="path-go"/g) || []).length, 4);
	assert.deepEqual(darks(asks), []);
	assert.match(asks, /class="pim-btn big wide" data-act="send">Send for review as it is</);
	// A manager who may change it and not send it can give it to somebody.
	const manager = act({ reopened: { unchanged: true }, can_send: false, can_give: true });
	assert.ok(manager.includes('data-act="give">Give it to somebody to change it<'));
	assert.ok(!manager.includes('data-act="send"'));
	assert.ok(!act({ reopened: { unchanged: false } }).includes("What do you want to change?"));
	const row = { step: { key: "publish" }, stage: stage("draft") };
	assert.equal(page.rowNext(Object.assign({ reopened: true }, row), "mine"), "It was opened for changes: change it and send it for review");
	assert.equal(page.rowNext(row, "mine"), "Look at what is open and send it for review");
});

test("the main words of a prepared product are changed on their own, and from there it goes for review", () => {
	const ready = { can_edit: true, can_send: true, stage: stage("draft", "Draft"), reopened: { unchanged: false } };
	const source = { name: "s1", text: "Lantern", checked: { by: "Ama", on: "26 Dec" } };
	const rows = page.shopChoiceHtml(view(ready, { local: null }));
	assert.ok(rows.includes('data-act="shop-main">Change the main words<'));
	assert.ok(rows.includes("Every shop without words of its own shows them."));
	// While they are not written, the first shop that is prepared gives them. Who only reads is offered nothing.
	const empty = { title: "Lantern", short_description: "", long_description: "", long_html: "", formatted: false };
	assert.ok(!page.shopChoiceHtml(view(Object.assign({ text: empty }, ready), { local: null })).includes("shop-main"));
	assert.ok(!page.shopChoiceHtml(view({}, { local: null })).includes("shop-main"));
	const main = words({ name: "", shop: "", shop_name: "", place: "", place_name: "", where: "", locale: "en-GH", language: "English", stage: stage("main"), phrases: null, sent_back_reason: "", back: null, can_send: false });
	const live = text({ place: "", locale: "en-GH", label: "Everywhere it sells, English", stage: stage("approved"), back: null, live: true });
	// Words in another language, and words nobody approved yet, are not what those customers read instead.
	const seen = view(ready, { local: main, source: source, shops: shops(live, text({ live: true }), text({ locale: "en-GH", stage: stage("draft"), back: null })) });
	const html = page.stagedHtml(seen);
	assert.ok(html.includes("They are checked together with the product. These have words of their own and go on showing those: Togo shop (Everywhere it sells, English)."));
	assert.ok(!html.includes("pim-s3-phrases") && !html.includes("pim-s3-check") && !html.includes("search phrases its customers type"));
	assert.ok(!html.includes('data-local="title"'), "the boxes are the product's own");
	assert.deepEqual(darks(html), ["Go to Review and publish"]);
	assert.ok(page.pathFootHtml(seen).includes(">Continue to pictures<"));
	// While something is still open somewhere, the way on is through the steps as before.
	assert.deepEqual(darks(page.stagedHtml(view(Object.assign({}, ready, { pictures: [] }), { local: main, source: source }))), ["Continue to pictures"]);
});

test("the list of a product's words says with whom they are and why", () => {
	const row = (changes) => page.publishWordsHtml(view({}, { shops: shops(text(changes)) }));
	assert.ok(row().includes("It came back to you: “The pack says eight hours."));
	assert.ok(!row().includes("publish-words-send"));
	assert.ok(row({ back: back({ right: true, changed: ["title"] }) }).includes("publish-words-send"));
	assert.ok(row({ mine: false }).includes("With An Editor, who puts it right: “The pack says"));
});

test("nothing somebody typed becomes markup", () => {
	const bad = "<img src=x>";
	const evil = back({ reason: bad, by: bad, with: bad });
	for (const local of [words({ back: evil }), words({ back: Object.assign({}, evil, { mine: true }) }), words({ sent_back_reason: "", stage: stage("check"), can_edit: false, back: evil })]) {
		assert.ok(!page.stagedHtml(view({}, { local: local, shops: shops(text({ with: bad, mine: false, back: evil })) })).includes(bad));
	}
	const seen = Object.assign(view({}, { shops: shops(text({ with: bad, mine: false, back: evil }), text({ back: evil })) }), { step: "publish", did: { words: "sent_back", label: bad, with: bad }, after: { name: bad, product_name: bad, label: bad, words_for: { shop: bad, locale: bad, place: bad } } });
	assert.ok(!page.stagedHtml(seen).includes(bad));
});
