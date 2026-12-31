// A product's page in steps (D81): the whole way and the steps as every guided page draws them
// (public/js/pim_journey.js), and Steps 1 to 3 of the product's page: where a person is, what to do
// there, the one dark button, the way back and the way on, and what Step 2 hands to Step 3.
// Which step a product has reached is the server's (services/product_path.py, test_product_path.py).

const test = require("node:test");
const assert = require("node:assert/strict");

const journey = require("../../public/js/pim_journey.js");
const page = require("./support/pim_home_page.js");

const STEPS = [
	{ key: "source", number: 1, of: 4, title: "Check photos and documents" },
	{ key: "general", number: 2, of: 4, title: "Set up the product for sale" },
	{ key: "words", number: 3, of: 4, title: "Prepare a shop and market" },
	{ key: "pictures", number: 4, of: 4, title: "Choose and check pictures" },
	{ key: "publish", number: 0, of: 4, title: "Review and publish" },
];

function general(changes) {
	return Object.assign({ done: null, can_press: true, owner_needed: false, owner: "Owner Ltd", company_skus: {}, can_add_company: false, companies: [], without_code: 0 }, changes || {});
}

function product(changes) {
	return Object.assign(
		{
			name: "p1",
			product_name: "Toothbrush",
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
			general: general(),
			words: { main_locale: "en-GH", can_copy: true, shared: [] },
			path: { at: "source", steps: STEPS, paper_kinds: [] },
		},
		changes || {}
	);
}

function view(step, changes, more) {
	return Object.assign({ name: "product", id: "p1", step: step, product: product(changes), chosen: {}, items: {}, sold_as: "1 piece", open: null, prices: null, clashes: [] }, more || {});
}

function source(changes) {
	return Object.assign(
		{ name: "", html: "", seen: "", checked: false, checked_by: "", checked_day: "", sent: false, can_change: true, notes: 0, new_notes: 0, theirs: false, most: 40000, most_sources: 12, reads: true, reading: { state: "", message: "" }, sources: [], prompts: [] },
		changes || {}
	);
}

const dark = (html) => (html.match(/class="pim-btn[^"]*\bprimary\b/g) || []).length;
const foot = (html) => html.slice(html.indexOf('<footer class="pim-stage-foot">'));
const done = { by: "Ama Editor", on: "26 Dec 2026, 16:38" };
const picture = { name: "m1", product_media: "m1", url: "/files/a.png", is_main: 1, label: "Front" };

// ---- the piece both apps share

test("the whole way names its six stations in order and marks the present one in words", () => {
	assert.deepEqual(
		journey.stations().map((station) => station.label),
		["Request and buying", "Receiving", "Prepare product", "Selling", "Fulfilment", "Support"]
	);
	const html = journey.strip("product");
	assert.match(html, /^<ol class="pim-way" aria-label="The whole way, from a request to support after the sale">/);
	assert.match(html, /<li class="here" aria-current="step"><strong>Prepare product<\/strong> <span class="pim-way-here">you are here<\/span><\/li>/);
	assert.equal((html.match(/aria-current/g) || []).length, 1);
	assert.match(html, /<li>Receiving<\/li><li class="here"/);
	// A page that is on no station marks none.
	assert.doesNotMatch(journey.strip("nowhere"), /aria-current|you are here/);
});

test("every state of a step is said in words, never by colour alone", () => {
	const words = { done: "Done", here: "You are here", todo: "To do", open: "Something is open", waiting: "Waiting", blocked: "Blocked" };
	Object.keys(words).forEach((state) => {
		assert.equal(journey.stateWords(state), words[state]);
		const html = journey.steps([{ key: "a", label: "Pack it", number: 1, state: state }]);
		assert.match(html, new RegExp('<li class="' + state + '">'));
		assert.match(html, new RegExp("Pack it<small>" + words[state] + "</small>"));
	});
	// A note of the page's own is said instead, and a done step shows a tick where its number was.
	const noted = journey.steps([{ key: "a", label: "Pack it", number: 3, state: "done", note: "Step 3 · Done" }]);
	assert.match(noted, /<small>Step 3 · Done<\/small>/);
	assert.match(noted, /<span class="pim-path-dot" aria-hidden="true"><svg /);
	assert.doesNotMatch(noted, /aria-hidden="true">3</);
	assert.match(journey.steps([{ key: "a", label: "Pack it", number: 3, state: "todo" }]), /<span class="pim-path-dot" aria-hidden="true">3<\/span>/);
});

test("a phone shows the names of all steps on one press, and from the start where none is on the screen", () => {
	const rows = [{ key: "one", label: "First", number: 1, state: "done" }, { key: "two", label: "Second", number: 2, state: "here", shown: true }];
	assert.match(journey.steps(rows), /<button type="button" class="pim-path-more" aria-expanded="false">Show all steps by name<\/button><\/nav>$/);
	const none = journey.steps(rows.map((row) => ({ ...row, shown: false })));
	assert.match(none, /^<nav class="pim-path named" /);
	assert.doesNotMatch(none, /pim-path-more/);
	const classes = new Set();
	const button = {
		open: "false",
		getAttribute: () => button.open,
		setAttribute: (_name, value) => (button.open = value),
		closest: () => ({ classList: { toggle: (name, on) => (on ? classes.add(name) : classes.delete(name)) } }),
	};
	journey.showNames(button);
	assert.deepEqual([button.open, button.textContent, [...classes]], ["true", "Show the steps in one row", ["named"]]);
	journey.showNames(button);
	assert.deepEqual([button.open, button.textContent, classes.size], ["false", "Show all steps by name", 0]);
});

test("the step on the screen is marked for a screen reader, as a button where it can be pressed", () => {
	const rows = [
		{ key: "one", label: "First", number: 1, state: "done" },
		{ key: "two", label: "Second", number: 2, state: "here", shown: true },
	];
	const pressed = journey.steps(rows, { act: "path-go", label: "The steps of this product" });
	assert.match(pressed, /^<nav class="pim-path" aria-label="The steps of this product"><ol style="--pim-path-steps:2">/);
	assert.match(pressed, /<li class="done"><button type="button" data-act="path-go" data-step="one">/);
	assert.match(pressed, /<li class="here shown"><button type="button" data-act="path-go" data-step="two" aria-current="step">/);
	assert.equal((pressed.match(/aria-current="step"/g) || []).length, 1);
	const plain = journey.steps(rows);
	assert.doesNotMatch(plain, /data-act/);
	assert.match(plain, /<li class="here shown"><span class="pim-path-plain" aria-current="step">/);
	assert.match(plain, /aria-label="The steps of this job"/);
	// What a record is called is text, never markup.
	assert.match(journey.steps([{ key: "x", label: "<b>Soap</b> & co", state: "todo" }]), /&lt;b&gt;Soap&lt;\/b&gt; &amp; co/);
});

// ---- the page: old or in steps

test("without the steps from the server, or with no step chosen, the old page is drawn", () => {
	const old = page.productHtml(view("", { path: null }));
	assert.doesNotMatch(old, /pim-staged|Prepare product|pim-stage-title/);
	assert.doesNotMatch(page.productHtml(view("general", { path: null })), /pim-staged/);
	assert.doesNotMatch(page.productHtml(view("")), /pim-staged/);
	const steps = page.productHtml(view("general"));
	assert.match(steps, /<div class="pim-product pim-staged" data-step="general">/);
	assert.equal(steps, page.stagedHtml(view("general")));
});

test("each step says the whole way, which step it is, and its name as the owner named it", () => {
	[
		["source", "Step 1 of 4", "Check photos and documents"],
		["general", "Step 2 of 4", "Set up the product for sale"],
		["words", "Step 3 of 4", "Prepare a shop and market"],
	].forEach(([key, number, title]) => {
		const html = page.stagedHtml(view(key));
		assert.match(html, /<li class="here" aria-current="step"><strong>Prepare product<\/strong>/);
		assert.match(html, new RegExp('<p class="pim-stage-eyebrow">Prepare product · ' + number + "</p>"));
		assert.match(html, new RegExp('<h2 class="pim-stage-title" tabindex="-1">' + title + "</h2>"));
		assert.match(html, /<h3 class="pim-stage-list">What to do in this step<\/h3>/);
		// The five steps, each a button, the one on the screen marked.
		assert.equal((html.match(/data-act="path-go" data-step="(source|general|words|pictures|publish)"(?: aria-current="step")?><span class="pim-path-dot"/g) || []).length, 5);
		assert.match(html, new RegExp('data-act="path-go" data-step="' + key + '" aria-current="step"'));
	});
});

test("the steps of the strip say where the product is, apart from the step on the screen", () => {
	const rows = page.pathRows(view("source", { path: { at: "words", steps: STEPS, paper_kinds: [] }, product_name: "Toothbrush" }));
	assert.deepEqual(
		rows.map((row) => [row.key, row.number, row.shown]),
		[
			["source", 1, true],
			["general", 2, false],
			["words", 3, false],
			["pictures", 4, false],
			["publish", "", false],
		]
	);
	const at = Object.fromEntries(rows.map((row) => [row.key, row]));
	// Behind where the product is, a step is done or still has something open; where it is, it says so.
	assert.equal(at.source.state, "open");
	assert.equal(at.source.note, "Step 1 · Something is still open");
	assert.equal(at.words.state, "here");
	assert.equal(at.words.note, "Step 3 · The product is here");
	// The step it was sent back about is named, and is not "Done" before the product is sent again.
	const back = page.pathRows(view("words", { path: { at: "publish", steps: STEPS, paper_kinds: [] }, product_name: "Toothbrush", sent_back: { by: "R", reason: "x", step: "general" } }));
	assert.equal(back[1].state, "open");
	assert.equal(back[1].note, "Step 2 · Sent back: put this right");
	assert.ok(!back[0].note.includes("Sent back"));
	// The review has no number.
	assert.doesNotMatch(at.publish.note, /Step/);
});

test("looking at another step than the one the product has reached says so, with one way to return", () => {
	const back = page.pathStageHtml(view("general", { path: { at: "words", steps: STEPS, paper_kinds: [] } }));
	assert.match(back, /You are looking back\. This product has reached Step 3: Prepare a shop and market\./);
	assert.match(back, /<button type="button" class="pim-btn link" data-act="path-go" data-step="words">Return to Prepare a shop and market<\/button>/);
	// Somebody was led to this step because the product was sent back about it: that is not looking back.
	const sent = { path: { at: "publish", steps: STEPS, paper_kinds: [] }, sent_back: { by: "R", reason: "x", step: "general" } };
	assert.doesNotMatch(page.pathStageHtml(view("general", sent)), /looking back/);
	assert.match(page.pathStageHtml(view("words", sent)), /looking back/);
	const ahead = page.pathStageHtml(view("general", { path: { at: "source", steps: STEPS, paper_kinds: [] } }));
	assert.match(ahead, /You are looking ahead\. This product is still at Step 1: Check photos and documents\./);
	assert.doesNotMatch(page.pathStageHtml(view("general", { path: { at: "general", steps: STEPS, paper_kinds: [] } })), /You are looking/);
});

// ---- Step 1

test("Step 1 lists what to do, and its way back is My Work", () => {
	const seen = view("source", {}, { source: source() });
	assert.deepEqual(
		page.pathToDo(seen, "source").map((row) => [row.text, row.done, row.maybe]),
		[
			["Add the photos of the product", false, false],
			["Add its documents, if it came with any", false, true],
			["Put what the pack and the documents say into one text", false, false],
			["Read that text and press “I have checked this text”", false, false],
		]
	);
	assert.equal(page.pathDone(seen, "source"), false);
	const html = page.stagedHtml(seen);
	assert.match(foot(html), /<button type="button" class="pim-btn pim-stage-back" data-act="leave">Return to My Work<\/button>/);
	assert.doesNotMatch(foot(html), /Back to/);
	// Documents are done only where the product came with some: they never keep the step open.
	const ready = view("source", { pictures: [picture] }, { source: source({ name: "E1", html: "<p>A</p>", checked: true, checked_by: "Ama", checked_day: "26-12-2026", sent: true }) });
	assert.equal(page.pathDone(ready, "source"), true);
	assert.deepEqual(page.pathToDo(ready, "source").map((row) => row.done), [true, false, true, true]);
});

test("in Step 1 the dark button is each task in turn, and after the check the way on", () => {
	const text = { name: "E1", html: "<p>TOOTHBRUSH</p>", notes: 1 };
	const at = (changes, s, more) => page.stagedHtml(view("source", changes, Object.assign({ source: source(s), open: "photos" }, more)));
	// No photos yet: they come first, by a button that says so.
	const empty = at({}, {});
	assert.equal(dark(empty), 1);
	assert.match(empty, /<label class="pim-btn primary big" data-main="files">.*?Add the photos<input class="pim-file" type="file"/);
	assert.match(foot(empty), /<button type="button" class="pim-btn big pim-stage-on" data-act="path-next" data-step="general">Continue without a checked text/);
	assert.match(foot(empty), /Better: do what is open above first\./);
	// With the photos folded away the foot leads back to them.
	const folded = at({}, {}, { open: null });
	assert.equal(dark(folded), 1);
	assert.match(foot(folded), /<button type="button" class="pim-btn big pim-stage-by" data-act="path-next" data-step="general">Continue without photos<\/button><button type="button" class="pim-btn primary big pim-stage-on" data-act="path-need" data-part="photos">Next: Add the photos of the product/);
	// Photos, and no text: the AI reads them where it is on, and a person types it where it is off.
	const reads = at({ pictures: [picture] }, {});
	assert.equal(dark(reads), 1);
	assert.match(reads, /<button class="pim-btn primary" data-act="source-choose">Read these pictures and papers</);
	const typed = at({ pictures: [picture] }, { reads: false });
	assert.equal(dark(typed), 1);
	assert.match(typed, /<button class="pim-btn primary" data-act="source-edit">Type what the pack says</);
	// While the AI reads there is nothing to press, and none is invented.
	assert.equal(dark(at({ pictures: [picture] }, { reading: { state: "reading", message: "" } })), 0);
	const together = at({ pictures: [picture] }, { notes: 2, new_notes: 2 });
	assert.equal(dark(together), 1);
	assert.match(together, /<button class="pim-btn primary" data-act="source-together">/);
	// A text nobody has checked: checking it is the task.
	const unchecked = at({ pictures: [picture] }, text);
	assert.equal(dark(unchecked), 1);
	assert.match(unchecked, /<button class="pim-btn primary" data-act="source-check">I have checked this text</);
	assert.match(foot(unchecked), /class="pim-btn big pim-stage-on" data-act="path-next" data-step="general">Continue without a checked text/);
	// Checked: the way on names where it leads, and is the one dark button.
	const checked = at({ pictures: [picture] }, Object.assign({ checked: true, checked_by: "Ama", checked_day: "26-12-2026", sent: true }, text));
	assert.equal(dark(checked), 1);
	assert.match(foot(checked), /<button type="button" class="pim-btn primary big pim-stage-on" data-act="path-next" data-step="general">Continue to general details/);
});

// ---- Step 2

test("Step 2 leads to what is still open, one thing after the other", () => {
	const html = page.stagedHtml(view("general"));
	assert.equal(dark(html), 1);
	assert.match(foot(html), /<button type="button" class="pim-btn primary big pim-stage-on" data-act="path-need" data-part="basics">Next: Choose its category/);
	assert.match(foot(html), /2 things are still open in this step\. They are listed at the top\. After that you finish general details here\./);
	// The press that ends the step is not offered while it would only be refused.
	assert.doesNotMatch(html, /data-act="details-done"/);
	const last = page.stagedHtml(view("general", { primary_category: "tools" }));
	assert.equal(dark(last), 1);
	assert.match(foot(last), /data-act="path-need" data-part="versions">Next: Link it to its stock item/);
	assert.match(foot(last), /It is the last thing this step needs\. After that you finish general details here\./);
});

test("with nothing open, Step 2 has one dark button, Finish general details, and two different ways out", () => {
	const html = page.stagedHtml(view("general", { primary_category: "tools", versions: [{ sku: "S1", item: "ITEM-1", sold_as: [] }] }));
	assert.equal(dark(html), 1);
	assert.match(foot(html), /<button type="button" class="pim-btn primary big pim-stage-on" data-act="details-done">Finish general details/);
	assert.match(foot(html), /One press: each version gets its company SKU, the till can sell it once it has a price and stock, and Step 3 opens\. No online shop has it yet\./);
	// Back is the step before; My Work is the list the person came from. They are two controls.
	assert.match(foot(html), /<button type="button" class="pim-btn pim-stage-back" data-act="path-go" data-step="source">Back to Step 1: Check photos and documents<\/button>/);
	assert.doesNotMatch(foot(html), /data-act="leave"/);
	assert.match(html, /<div class="pim-bar-top"><button class="pim-btn link back" data-act="leave">Return to My Work<\/button>/);
	// The card of the general details repeats no button: the press is in one place.
	assert.equal((html.match(/data-act="details-done"/g) || []).length, 1);
	// While it is on its way the button is taken.
	const busy = page.pathFootHtml(view("general", { primary_category: "tools", versions: [{ sku: "S1", item: "ITEM-1", sold_as: [] }] }, { finishing: true }));
	assert.match(busy, /class="pim-btn big pim-stage-on busy" disabled data-act="details-done">/);
});

test("a stock item that is chosen is saved by the press, so it is not asked for again", () => {
	const chosen = { items: { "": { value: "ITEM-1", label: "Toothbrush" } }, open: "versions" };
	const seen = view("general", { primary_category: "tools", left: [{ part: "versions", text: "Link it to a stock item" }] }, chosen);
	const row = page.pathToDo(seen, "general").filter((one) => one.part === "versions")[0];
	assert.deepEqual([row.done, row.maybe, row.note], [false, true, "saved when you finish"]);
	const html = page.stagedHtml(seen);
	assert.equal(dark(html), 1);
	assert.match(foot(html), /<button type="button" class="pim-btn primary big pim-stage-on" data-act="details-done">/);
	// The part's own button is there and plain.
	assert.match(html, /<button class="pim-btn" data-act="save-versions">/);
	// The product's own record does not have it yet, so the row of steps and the review say so.
	assert.equal(page.pathDone(seen, "general"), false);
	// Something else is open: then saving what was chosen comes first, and the foot is plain.
	const more = page.stagedHtml(view("general", { left: [] }, chosen));
	assert.equal(dark(more), 1);
	assert.match(more, /<button class="pim-btn primary" data-act="save-versions">/);
	// A new stock item that still lacks its shop or its unit is not ready to be saved by the press.
	const making = (changes) => page.stagedHtml(view("general", Object.assign({ primary_category: "tools", makes_items: true, item_unit: "Nos" }, changes), { open: "versions" }));
	assert.match(foot(making({})), /data-act="details-done"/);
	assert.match(foot(making({ item_unit: "" })), /data-part="versions">Next: Link it to its stock item/);
	assert.match(foot(making({ shop_needed: true })), /data-part="versions">Next: Choose the shop or business that sells it/);
	assert.match(foot(making({ shop_chosen: { value: "c1", label: "Shop" } })), /data-act="details-done"/);
});

test("the shop is asked for once its box is on the page, after the sizes", () => {
	const size = { attribute: "size", label: "Size", required: true, options: [{ value: "s", label: "Small" }, { value: "l", label: "Large" }] };
	const kind = { primary_category: "tools", makes_items: true, item_unit: "Nos", shop_needed: true, differs_by: [size], left: [{ part: "versions", text: "Add the versions you sell" }] };
	const lines = (chosen) => page.pathToDo(view("general", kind, { open: "versions", chosen: chosen }), "general").filter((row) => row.part === "versions").map((row) => row.text);
	assert.deepEqual(lines({}), ["Add the versions you sell", "Choose the shop or business that sells it"]);
	assert.deepEqual(lines({ size: [{ value: "s", label: "Small" }] }), ["Choose the shop or business that sells it", "Add the versions you sell"]);
});

test("once general details are finished, Step 2's dark button is the way on to a shop", () => {
	const finished = { general: general({ done: done, can_press: false }), path: { at: "words", steps: STEPS, paper_kinds: [] }, primary_category: "tools", versions: [{ sku: "S1", item: "ITEM-1", sold_as: [] }] };
	const html = page.stagedHtml(view("general", finished));
	assert.equal(dark(html), 1);
	assert.doesNotMatch(html, /data-act="details-done"/);
	assert.match(foot(html), /<button type="button" class="pim-btn primary big pim-stage-on" data-act="path-next" data-step="words">Continue to a shop and market/);
	assert.match(foot(html), /General details are finished\. Step 3 is where you choose a shop and write what its customers read\./);
	// Something came open again after the press: it is the dark button, and the way on stays beside it.
	const open = page.stagedHtml(view("general", Object.assign({}, finished, { primary_category: "" })));
	assert.equal(dark(open), 1);
	assert.match(foot(open), /<button type="button" class="pim-btn big pim-stage-by" data-act="path-next" data-step="words">Continue to a shop and market<\/button><button type="button" class="pim-btn primary big pim-stage-on" data-act="path-need" data-part="basics">/);
});

test("Step 2's list follows what the product still needs", () => {
	const bare = view("general", { product_name: "" });
	const rows = page.pathToDo(bare, "general");
	assert.deepEqual(
		rows.map((row) => [row.text, row.done, row.part]),
		[
			["Give it the name staff see", false, "name"],
			["Choose its category", false, "basics"],
			["Link it to its stock item", false, "versions"],
			["Finish general details: each version gets its company SKU", false, "general"],
		]
	);
	assert.equal(page.pathDone(bare, "general"), false);
	const asked = page.pathToDo(view("general", { general: general({ owner_needed: true }) }), "general").map((row) => row.text);
	assert.ok(asked.includes("Say which business owns the goods"));
	const finished = view("general", { primary_category: "tools", versions: [{ sku: "S1" }], general: general({ done: done, can_press: false }) });
	assert.equal(page.pathDone(finished, "general"), true);
	// Somebody who may not press is not told to.
	const cannot = page.pathToDo(view("general", { general: general({ can_press: false }) }), "general").map((row) => row.text);
	assert.ok(!cannot.some((text) => /Finish general details/.test(text)));
});

// ---- Step 3: what Step 2 handed over

test("Step 3 opens with what the press gave: the receipt, the codes, and the till's line", () => {
	const handed = { general: general({ done: done, can_press: false, company_skus: { S1: [{ company: "Owner Ltd", code: "PIM-000096" }], S2: [{ company: "Owner Ltd", code: "PIM-000097" }, { company: "Other Ltd", code: "PIM-000098" }] } }), path: { at: "words", steps: STEPS, paper_kinds: [] } };
	const html = page.stagedHtml(view("words", handed, { till: { rows: [{ answer: true, missing: [] }] } }));
	const receipt = html.indexOf('<div class="pim-arrived pim-receipt" role="status"><strong>General details saved. Company SKU assigned.</strong>');
	assert.ok(receipt > 0);
	// It is said before anything is asked.
	assert.ok(receipt < html.indexOf('class="pim-stage-title"'));
	assert.match(html, /<p class="pim-receipt-line">Ama Editor, 26 Dec 2026, 16:38<\/p><p class="pim-receipt-line">Owner Ltd: PIM-000096, PIM-000097<\/p><p class="pim-receipt-line">Other Ltd: PIM-000098<\/p>/);
	assert.match(html, /<div data-till-line><p>The till can sell it now\.<\/p><\/div>/);
	// What the press said in full is kept one press away, only where there is something to say.
	assert.doesNotMatch(html, /What the press did/);
	const said = page.pathReceiptHtml(view("words", handed, { general_said: ["2 versions were saved.", "<b>1</b> code was given."] }));
	assert.match(said, /<details class="pim-receipt-more"><summary>What the press did<\/summary><ul class="pim-said"><li>2 versions were saved\.<\/li><li>&lt;b&gt;1&lt;\/b&gt; code was given\.<\/li><\/ul><\/details>/);
});

test("a product whose general details are not finished says so in Step 3, with the way back", () => {
	const html = page.pathReceiptHtml(view("words"));
	assert.match(html, /<div class="pim-note pim-receipt" role="status"><strong>General details are not finished yet\.<\/strong>/);
	assert.match(html, /You can prepare a shop already\. The company SKU, and selling at the till, come when Step 2 is finished\./);
	assert.match(html, /<button type="button" class="pim-btn link" data-act="path-go" data-step="general">Back to general details<\/button>/);
	assert.doesNotMatch(html, /Company SKU assigned/);
});

test("the till's line says what is known, and says unknown as unknown", () => {
	const line = (more) => page.pathTillLine(view("words", {}, more));
	assert.equal(line({}), '<p class="pim-muted">Asking the till…</p>');
	assert.match(line({ till_failed: true }), /The till could not be asked just now, so this page does not know whether it can sell it\./);
	assert.doesNotMatch(line({ till_failed: true, till: { rows: [{ answer: true, missing: [] }] } }), /can sell it now/);
	assert.equal(line({ till: { none: { text: "No shop counter is set up.", who: "A System Manager sets one up." } } }), "<p>No shop counter is set up. A System Manager sets one up.</p>");
	assert.equal(line({ till: { rows: [{ answer: true, missing: [] }] } }), "<p>The till can sell it now.</p>");
	assert.equal(line({ till: { rows: [{ answer: true, missing: [] }, { answer: true, missing: [] }] } }), "<p>The till can sell every version now.</p>");
	const price = { text: "The till needs a selling price.", who: "Accounts can add it." };
	const stock = { text: "No stock at a till.", who: "" };
	const none = line({ till: { rows: [{ answer: false, missing: [price, stock] }, { answer: false, missing: [price] }] } });
	assert.match(none, /^<p><strong>The till cannot sell it yet\.<\/strong> You can keep preparing the online listing\.<\/p>/);
	// Each thing that is missing is said once, with who can add it.
	assert.equal((none.match(/The till needs a selling price\./g) || []).length, 1);
	assert.match(none, /<li>The till needs a selling price\. <span class="pim-receipt-who">Accounts can add it\.<\/span><\/li><li>No stock at a till\.<\/li>/);
	const some = line({ till: { rows: [{ answer: true, missing: [] }, { answer: false, missing: [stock] }] } });
	assert.match(some, /<strong>The till cannot sell 1 of 2 versions yet\.<\/strong>/);
});

test("while no shop is chosen, Step 3's dark button is one of the answers, never the way past them", () => {
	const html = page.stagedHtml(view("words", { general: general({ done: done, can_press: false }), path: { at: "words", steps: STEPS, paper_kinds: [] } }, { shops: { shops: [{ value: "web", label: "Web shop", on: false, fixed: false, not_here: "", start: "", texts: [] }], fewest: 10, may_write: true } }));
	assert.equal(dark(html), 1);
	assert.match(html, /<h3 class="pim-shop-ask" tabindex="-1">Which shop are you preparing\?<\/h3>/);
	assert.match(html, /<button type="button" class="pim-btn primary" data-act="shop-pick" data-shop="web" data-label="Web shop">Prepare Web shop</);
	assert.match(foot(html), /<button type="button" class="pim-btn pim-stage-back" data-act="path-go" data-step="general">Back to Step 2: Set up the product for sale<\/button>/);
	assert.match(foot(html), /<button type="button" class="pim-btn big pim-stage-on" data-act="path-next" data-step="pictures">Go to pictures without choosing a shop/);
	assert.match(foot(html), /Choose the shop and its market above first\. You can also go on and come back\./);
});

test("with a shop chosen, Step 3 asks for the market and language only", () => {
	const html = page.stagedHtml(view("words", { general: general({ done: done, can_press: false }), path: { at: "words", steps: STEPS, paper_kinds: [] } }, { dest: { shop: "web", shopName: "Web shop" }, shops: { shops: [{ value: "web", label: "Web shop", on: true, fixed: false, not_here: "", start: "", texts: [] }], fewest: 10, may_write: true } }));
	assert.match(foot(html), /Choose the market and language above first\./);
	assert.doesNotMatch(foot(html), /Choose the shop and its market/);
});

// ---- where the page opens, and somebody who only reads

test("a part of the old page opens the step that holds it", () => {
	const at = { photos: "source", source: "source", name: "general", basics: "general", details: "general", versions: "general", packs: "general", prices: "general", general: "general", words: "words", dest: "words", phrases: "words", copy: "words", delivery: "words", places: "words", goes_with: "words", pictures: "pictures", shops: "pictures", more: "publish" };
	Object.keys(at).forEach((part) => assert.equal(page.pathStepOf(part), at[part], part));
	assert.equal(page.pathStepOf("nothing"), "");
	const reached = product({ path: { at: "general", steps: STEPS, paper_kinds: [] } });
	assert.equal(page.pathOpenAt(reached), "general");
	assert.equal(page.pathOpenAt(reached, "pictures"), "pictures");
	assert.equal(page.pathOpenAt(reached, "nothing"), "general");
	// A product that came back about a step opens at that step, unless the address asks for another.
	const cameBack = product({ path: { at: "publish", steps: STEPS, paper_kinds: [] }, sent_back: { by: "A Reviewer", reason: "x", step: "pictures" } });
	assert.equal(page.pathOpenAt(cameBack), "pictures");
	assert.equal(page.pathOpenAt(cameBack, "words"), "words");
	assert.equal(page.pathOpenAt(product({ path: { at: "publish", steps: STEPS, paper_kinds: [] }, sent_back: { by: "A Reviewer", reason: "x", step: null } })), "publish");
	// The old page has no step to open at.
	assert.equal(page.pathOpenAt(product({ path: null }), "words"), "");
});

test("a step opens at its first part with something to do, and Step 3 leads through its own cards", () => {
	const needs = view("general", { left: [{ part: "details", text: "Fill in Material" }], details: [{ attribute: "material", label: "Material", kind: "Text", has_box: true, value: "" }] });
	assert.equal(page.pathFirstPart(needs), "details");
	assert.equal(page.pathFirstPart(view("general")), "name");
	assert.equal(page.pathFirstPart(view("words")), null);
	assert.equal(page.pathFirstPart(view("general", { can_edit: false })), null);
});

test("somebody who only reads is shown what a step holds, and no button that changes anything", () => {
	const reader = { can_edit: false, can_send: false, words: { main_locale: "en-GH", can_copy: false, shared: [] }, general: general({ can_press: false }) };
	const html = page.stagedHtml(view("source", reader, { source: source({ can_change: false }) }));
	assert.equal(dark(html), 0);
	assert.match(html, /<h3 class="pim-stage-list">What this step holds<\/h3>/);
	assert.doesNotMatch(html, /data-act="path-do"/);
	assert.match(foot(html), /data-act="path-next" data-step="general">Look at Step 2: Set up the product for sale/);
	assert.match(foot(html), /Nothing changes when you press it\. It shows you the next step\./);
	const second = page.stagedHtml(view("general", reader));
	assert.doesNotMatch(second, /data-act="details-done"/);
	assert.match(foot(second), /Back to Step 1: Check photos and documents/);
});
