// A product's page in steps (D81), the part after Step 3: Step 4 for the shop that was chosen,
// "Review and publish" for each kind of staff, the rows of My Work and of the list (the step they
// name and the address they open), a link to a product that is not there, and the mark by which
// the page tells that the browser still runs an older script.
// Steps 1 to 3 are in test_pim_home_path.js and test_pim_home_shop.js.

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
			general: { done: null, can_press: true, owner_needed: false, owner: "Owner Ltd", company_skus: {}, can_add_company: false, companies: [], without_code: 0 },
			words: { main_locale: "en-GH", can_copy: true, shared: [] },
			path: { at: "source", steps: STEPS, paper_kinds: [] },
		},
		changes || {}
	);
}

function view(step, changes, more) {
	return Object.assign({ name: "product", id: "p1", step: step, product: product(changes), chosen: {}, items: {}, sold_as: "1 piece", open: null, prices: null, clashes: [] }, more || {});
}

// A product somebody else holds: this person may neither change nor send it.
function reader(changes) {
	return Object.assign({ can_edit: false, can_send: false, can_add_items: false }, changes || {});
}

// How many dark buttons a piece of the page has. A step has one at most.
function dark(html) {
	return (html.match(/class="pim-btn[^"]*\bprimary\b/g) || []).length;
}

function acts(html) {
	return (html.match(/data-act="[^"]+"/g) || []).map((one) => one.slice(10, -1));
}

function step(key) {
	return STEPS.filter((one) => one.key === key)[0];
}

// ---- The rows of My Work and of the list ------------------------------------------------------

test("a row opens the step its product has reached, and Review and publish by name", () => {
	const row = { name: "PIM-PM-00001", product_name: "Toothbrush", stage: { key: "draft", label: "Draft", tone: "gray" } };
	assert.deepEqual(page.rowRoute(Object.assign({ step: step("general") }, row)), ["product", "PIM-PM-00001", "step-2"]);
	assert.deepEqual(page.rowRoute(Object.assign({ step: step("publish") }, row)), ["product", "PIM-PM-00001", "review"]);
	// A row about pictures or words opens that step, wherever the product itself stands.
	assert.deepEqual(page.rowRoute(Object.assign({ step: step("general"), part: "pictures" }, row)), ["product", "PIM-PM-00001", "step-4"]);
	assert.deepEqual(page.rowRoute(Object.assign({ step: step("general"), part: "words" }, row)), ["product", "PIM-PM-00001", "step-3"]);
});

test("a row of a shop's words opens Step 3 with that shop, language and place", () => {
	const row = { name: "PIM-PM-00001", step: step("words"), part: "words" };
	assert.deepEqual(page.rowRoute(Object.assign({ words_for: { shop: "gh", locale: "en-GH", place: "ghana" } }, row)), ["product", "PIM-PM-00001", "step-3", "gh", "en-GH", "ghana"]);
	assert.deepEqual(page.rowRoute(Object.assign({ words_for: { shop: "gh", locale: "en-GH", place: "" } }, row)), ["product", "PIM-PM-00001", "step-3", "gh", "en-GH"]);
	// Words for a place and no one shop keep the shop's seat in the address.
	assert.deepEqual(page.rowRoute(Object.assign({ words_for: { shop: "", locale: "fr-CI", place: "abidjan" } }, row)), ["product", "PIM-PM-00001", "step-3", "-", "fr-CI", "abidjan"]);
});

test("a row from a server without steps opens as it always did", () => {
	assert.deepEqual(page.rowRoute({ name: "PIM-PM-00001" }), ["product", "PIM-PM-00001"]);
	assert.deepEqual(page.rowRoute({ name: "PIM-PM-00001", part: "pictures" }), ["product", "PIM-PM-00001", "pictures"]);
	assert.equal(page.rowStepWords({ name: "PIM-PM-00001" }), "");
	assert.equal(page.rowNext({ name: "PIM-PM-00001", stage: { key: "draft" } }, ""), "");
	const html = page.rowHtml({ name: "PIM-PM-00001", product_name: "Toothbrush", stage: { key: "draft", label: "Draft", tone: "gray" } });
	assert.ok(!html.includes("data-route"));
	assert.ok(!html.includes("pim-row-step"));
});

test("a row says its step in the words the product's own page uses", () => {
	assert.equal(page.rowStepWords({ step: step("words") }), "Step 3 of 4 · Prepare a shop and market");
	assert.equal(page.rowStepWords({ step: step("publish") }), "Review and publish");
});

test("a row says what to do, by who is reading it", () => {
	const draft = { key: "draft" };
	assert.equal(page.rowNext({ step: step("source"), stage: draft }, "yours"), "Add its photos and check what the pack says");
	assert.equal(page.rowNext({ step: step("general"), stage: draft }, "yours"), "Fill in the general details and finish them");
	assert.equal(page.rowNext({ step: step("publish"), stage: draft }, "yours"), "Look at what is open and send it for review");
	assert.equal(page.rowNext({ step: step("publish"), stage: { key: "sent_back" } }, "back"), "Read why it came back and put it right");
	// The same product waits for a different thing from its checker than from its writer.
	assert.equal(page.rowNext({ step: step("publish"), stage: { key: "check" } }, "check"), "Check it, then pass it on or request changes");
	assert.equal(page.rowNext({ step: step("publish"), stage: { key: "check" } }, ""), "A second person is checking it");
	assert.equal(page.rowNext({ step: step("publish"), stage: { key: "approve" } }, "approve"), "Approve it or request changes");
	assert.equal(page.rowNext({ step: step("publish"), stage: { key: "approve" } }, ""), "It waits for a PIM Manager to approve it");
	// An approved product asks nothing of anybody.
	assert.equal(page.rowNext({ step: step("publish"), stage: { key: "approved" } }, ""), "");
});

test("a row of a shop's words says what those words wait for", () => {
	const words = { shop: "gh", locale: "en-GH", place: "" };
	assert.equal(page.rowNext({ step: step("words"), words_for: words, stage: { key: "check" } }, "local_check"), "Check these words");
	assert.equal(page.rowNext({ step: step("words"), words_for: words, stage: { key: "sent_back" } }, "local_back"), "Put these words right and send them again");
	assert.equal(page.rowNext({ step: step("words"), words_for: words, stage: { key: "draft" } }, "local_phrases"), "Add search phrases for this shop");
});

test("a row is a link to its step, and carries the same address for the page's own router", () => {
	const html = page.rowHtml({ name: "PIM-PM-00001", product_name: "Tooth & brush", stage: { key: "draft", label: "Draft", tone: "gray" }, step: step("words") }, "yours");
	assert.ok(html.includes('href="/desk/pim-home/product/PIM-PM-00001/step-3"'));
	assert.ok(html.includes("data-route=\"[&quot;product&quot;,&quot;PIM-PM-00001&quot;,&quot;step-3&quot;]\""));
	assert.ok(html.includes('<span class="pim-row-step">Step 3 of 4 · Prepare a shop and market</span>'));
	assert.ok(html.includes('<span class="pim-row-next">Choose a shop and write its words</span>'));
	assert.ok(html.includes("Tooth &amp; brush"));
});

test("the list draws its rows on their own, so that the search box keeps what is typed", () => {
	const row = { name: "PIM-PM-00001", product_name: "Toothbrush", stage: { key: "draft", label: "Draft", tone: "gray" }, step: step("general") };
	const rows = page.listRowsHtml({ rows: [row], search: "tooth", more: true });
	assert.ok(rows.startsWith('<div class="pim-list-rows">'));
	assert.ok(!rows.includes("<form"));
	assert.ok(rows.includes("step-2"));
	assert.ok(rows.includes('data-act="more"'));
	const none = page.listRowsHtml({ rows: [], search: "zzz", more: false });
	assert.ok(none.includes("No product matches “zzz”."));
	assert.ok(!none.includes('data-act="more"'));
	// The whole list holds exactly that piece.
	assert.ok(page.productsHtml({ rows: [row], search: "tooth", stage: "", more: true, can_add: false }).includes(rows));
});

test("My Work shows what its search box found without leaving My Work", () => {
	const row = { name: "PIM-PM-00001", product_name: "Toothbrush", stage: { key: "draft", label: "Draft", tone: "gray" }, step: step("general") };
	const found = page.foundHtml("tooth", { rows: [row], more: true });
	assert.ok(found.includes("Products that match “tooth”"));
	assert.ok(found.includes("step-2"));
	assert.ok(found.includes('data-act="found-all"'));
	assert.ok(!page.foundHtml("tooth", { rows: [row], more: false }).includes("found-all"));
	assert.ok(page.foundHtml("zzz", { rows: [], more: false }).includes("No product matches “zzz”."));
});

// ---- The way back, and a product that is not there --------------------------------------------

test("the way back names the list the person came from", () => {
	assert.equal(page.leaveWords({ from: "products" }), "Return to All products");
	assert.equal(page.leaveWords({ from: "home" }), "Return to My Work");
	assert.equal(page.leaveWords({}), "Return to My Work");
	assert.equal(page.leaveWords(undefined), "Return to My Work");
	// Step 1 has no step before it: its way back is the list.
	assert.ok(page.pathFootHtml(view("source", {}, { from: "products" })).includes("Return to All products"));
	assert.ok(page.pathFootHtml(view("source")).includes("Return to My Work"));
});

test("a link to a product that is not there says so, with two ways on and one dark button", () => {
	const html = page.missingHtml('PIM-PM-<9>"');
	assert.ok(html.includes("This product is not here"));
	assert.ok(html.includes("Nothing was changed."));
	assert.ok(html.includes("PIM-PM-&lt;9&gt;&quot;"));
	assert.ok(html.includes('data-go="home"'));
	assert.ok(html.includes('data-go="products"'));
	assert.equal(dark(html), 1);
});

// ---- The page's own freshness -----------------------------------------------------------------

test("the mark of a script is the one services/page_script.py works out", () => {
	// Worked out with the server's formula: length, sum, and a sum weighted by place.
	assert.equal(page.scriptMark(""), "0.0.0");
	assert.equal(page.scriptMark("abc"), "3.294.590");
	assert.equal(page.scriptMark("Step 3 of 4 · “é” 😀"), "20.129966.2463449");
	assert.equal(page.scriptMark("x".repeat(600)), "600.72000.8172360");
});

test("two letters that changed places give another mark", () => {
	assert.equal(page.scriptMark("acb"), "3.294.589");
	assert.notEqual(page.scriptMark("abc"), page.scriptMark("acb"));
});

test("My Work says that the browser shows the page from before only when that is so", () => {
	const data = { first_name: "Tester", groups: [], counts: {}, can_add: false, checks: false };
	assert.ok(!page.homeHtml(data).includes("pim-updated"));
	const stale = page.homeHtml(Object.assign({ updated: true }, data));
	assert.ok(stale.includes("this browser still shows the page from before"));
	assert.ok(stale.includes('data-act="reload-page"'));
	assert.ok(stale.indexOf("pim-updated") < stale.indexOf("Hello Tester"));
	assert.equal(page.updatedHtml().match(/data-act=/g).length, 1);
});

// ---- Step 2 after the pack text was checked ---------------------------------------------------

test("a checked pack text is said at the head of Step 2, also after a refresh", () => {
	assert.equal(page.pathCheckedHtml(view("general")), "");
	assert.equal(page.pathCheckedHtml(view("general", {}, { source: { checked: false } })), "");
	const html = page.pathCheckedHtml(view("general", {}, { source: { checked: true, checked_by: "An Editor", checked_day: "26 Dec", sent: false } }));
	assert.ok(html.includes("The pack text is checked."));
	assert.ok(html.includes("An Editor, 26 Dec"));
	assert.ok(html.includes("It stays beside you in every step."));
	assert.ok(!html.includes("the AI writes from it"));
	assert.ok(page.pathCheckedHtml(view("general", {}, { source: { checked: true, checked_by: "An Editor", checked_day: "26 Dec", sent: true } })).includes("and the AI writes from it."));
});

// ---- Step 4: for which shop -------------------------------------------------------------------

test("Step 4 says for which shop the pictures are chosen, with the way to another shop", () => {
	const chosen = page.picturesForHtml(view("pictures", {}, { dest: { shop: "gh", shopName: "Ghana shop" } }));
	assert.ok(chosen.includes("<strong>Ghana shop</strong>"));
	assert.ok(chosen.includes("Choose another shop in Step 3"));
	assert.equal(dark(chosen), 0);
	const none = page.picturesForHtml(view("pictures"));
	assert.ok(none.includes("No shop chosen"));
	assert.ok(none.includes("Choose a shop in Step 3"));
	assert.deepEqual(acts(none), ["pictures-shop-other"]);
});

test("Step 4 asks for the main picture, and for the chosen shop's pictures by its name", () => {
	const pictures = [{ name: "m1", is_main: false, alt_text: "" }];
	const rows = (v) => page.pathToDo(v, "pictures", true);
	const before = rows(view("pictures", { pictures: pictures }));
	assert.equal(before[0].text, "Choose the main picture");
	assert.equal(before[0].done, false);
	const shops = { files: [{ name: "m1" }], rows: [{ surface: "gh", shown: { pictures: ["m1"] } }, { surface: "web", shown: { pictures: [] } }] };
	const withShop = rows(view("pictures", { pictures: [{ name: "m1", is_main: true, alt_text: "A brush" }], shops: shops }, { dest: { shop: "gh", shopName: "Ghana shop" } }));
	assert.equal(withShop[0].done, true);
	const check = withShop.filter((row) => row.text === "Check the pictures Ghana shop shows")[0];
	assert.ok(check);
	assert.equal(check.done, true);
	// A shop that shows none has that line open; it is advice and holds nothing up.
	const empty = rows(view("pictures", { pictures: [{ name: "m1", is_main: true, alt_text: "A brush" }], shops: shops }, { dest: { shop: "web", shopName: "Second shop" } }));
	const open = empty.filter((row) => row.text === "Check the pictures Second shop shows")[0];
	assert.equal(open.done, false);
	assert.ok(open.maybe);
	// Without a shop the line asks the general question.
	assert.ok(rows(view("pictures", { pictures: pictures, shops: shops })).some((row) => row.text === "Say which shop shows which pictures, where they differ"));
});

// ---- Review and publish: what is open, and the one thing to do --------------------------------

test("Review and publish lists what is open in each of the four steps", () => {
	const open = page.publishOpen(view("publish"));
	assert.deepEqual(
		open.map((one) => one.step.key),
		["source", "general", "words", "pictures"]
	);
	assert.ok(open[0].open.some((row) => row.text === "Add the photos of the product"));
	assert.ok(open.every((one) => one.open.every((row) => !row.done && !row.maybe)));
});

test("an editor with things open gets one dark button: the next open thing", () => {
	const html = page.publishActHtml(view("publish"));
	assert.equal(dark(html), 1);
	assert.ok(/class="pim-btn primary big wide" data-act="publish-open" data-step="source" data-part="photos">Next: Add the photos of the product</.test(html));
	// Sending is still possible where the server requires nothing more, and is the plain button.
	assert.ok(/class="pim-btn big wide" data-act="send">Send for review as it is</.test(html));
	assert.ok(html.includes("things are still open"));
	assert.ok(html.includes("Somebody else checks it: a PIM Reviewer."));
});

test("where the server still requires something, sending is not offered", () => {
	const html = page.publishActHtml(view("publish", { left: [{ part: "basics", text: "Choose its category" }] }));
	assert.ok(!acts(html).includes("send"));
	assert.ok(html.includes("It can be sent for review once this is done."));
	assert.equal(dark(html), 1);
});

test("each open line opens its step at the place where it is done", () => {
	const html = page.publishActHtml(view("publish"));
	assert.ok(html.includes('data-act="publish-open" data-step="general" data-part="basics">Choose its category<'));
	assert.ok(html.includes('data-act="path-go" data-step="general">Step 2: Set up the product for sale<'));
});

test("the receipt of a press is said once, in the words of what the server confirmed", () => {
	const sent = page.publishActHtml(view("publish", reader({ stage: { key: "check", label: "Being checked", tone: "blue" }, own_submission: true }), { did: "sent" }));
	assert.ok(sent.includes('role="status"><strong>Sent for review.</strong>'));
	assert.ok(!page.publishActHtml(view("publish", reader({ stage: { key: "check", label: "Being checked", tone: "blue" }, own_submission: true }))).includes("pim-receipt"));
	const approved = page.publishActHtml(view("publish", reader({ stage: { key: "approved", label: "Approved", tone: "green" }, shop_copies: { approved: 1, ready: 1 } }), { did: "approved_ready" }));
	assert.ok(approved.includes("Approved, and made ready for the shops."));
	// A word the page does not know says nothing rather than something untrue.
	assert.ok(!page.publishActHtml(view("publish", {}, { did: "something_else" })).includes("pim-receipt"));
});

test("whoever sent it sees who has it now and how the outcome is learnt, with no dark button", () => {
	const html = page.publishActHtml(view("publish", reader({ stage: { key: "check", label: "Being checked", tone: "blue" }, own_submission: true, checkers: ["A Reviewer"] })));
	assert.ok(html.includes("It is being checked: it is with A Reviewer"));
	assert.ok(html.includes("You sent this one yourself, so someone else checks it."));
	assert.ok(html.includes("How you learn the outcome"));
	assert.equal(dark(html), 0);
	assert.deepEqual(acts(html), ["leave"]);
	// The way to take it back is there only where the server allows it.
	const may = page.publishActHtml(view("publish", reader({ stage: { key: "check", label: "Being checked", tone: "blue" }, own_submission: true, can_send_back: true })));
	assert.ok(may.includes('data-act="back">Take it back<'));
});

test("whoever checks is told who approves next, not who checks beside them", () => {
	const checking = { stage: { key: "check", label: "Being checked", tone: "blue" }, can_pass: true, passes_to: "Reviewed", can_send_back: true, checkers: ["A Reviewer", "Another Reviewer"] };
	const named = page.publishActHtml(view("publish", reader(Object.assign({ approvers: ["A Manager"] }, checking))));
	assert.ok(named.includes("It then goes to A Manager for approval."));
	assert.ok(!named.includes("It then goes to A Reviewer"));
	// Without a name it is the role, never the people it is with now.
	const role = page.publishActHtml(view("publish", reader(checking)));
	assert.ok(role.includes("It then goes to a PIM Manager for approval."));
});

test("a checker who passed it on is not told how a sender learns the outcome", () => {
	const html = page.publishActHtml(view("publish", reader({ stage: { key: "approve", label: "Waits for approval", tone: "blue" }, checkers: ["A Manager"] }), { did: "passed", after: { name: "p2", product_name: "Lantern" } }));
	assert.ok(html.includes("Passed on for approval."));
	assert.ok(html.includes("It waits for approval: it is with A Manager"));
	assert.ok(html.includes("There is nothing for you to do here."));
	assert.ok(!html.includes("How you learn the outcome"));
	// The one dark button is the next product that waits for this person.
	assert.equal(dark(html), 1);
	assert.ok(html.includes("Next to check: Lantern"));
});

test("a reviewer gets the question, one dark button to pass it on, and the other answer beside it", () => {
	const html = page.publishActHtml(view("publish", reader({ stage: { key: "check", label: "Being checked", tone: "blue" }, can_pass: true, can_send_back: true, passes_to: "Waiting for approval" })));
	assert.ok(html.includes("Would you buy from this page?"));
	assert.equal(dark(html), 1);
	assert.ok(/class="pim-btn primary big" data-act="pass">Pass on for approval</.test(html));
	assert.ok(/class="pim-btn big" data-act="back">Request changes</.test(html));
	assert.ok(html.includes("It then goes to a PIM Manager for approval."));
	// What is open in the steps is read here, not pressed: changing is the editor's.
	assert.ok(html.includes("Still open in the steps. It stops nothing"));
	assert.ok(!acts(html).includes("publish-open"));
});

test("a manager is asked whether it is right, and told what approving does", () => {
	const base = reader({ stage: { key: "approve", label: "Waits for approval", tone: "blue" }, can_pass: true, can_send_back: true, passes_to: "Approved" });
	const readies = page.publishActHtml(view("publish", Object.assign({ approving_readies: true }, base)));
	assert.ok(readies.includes("Is it right?"));
	assert.ok(/class="pim-btn primary big" data-act="pass">Approve</.test(readies));
	assert.ok(readies.includes("Approving also makes it ready for the shops"));
	assert.equal(dark(readies), 1);
	const alone = page.publishActHtml(view("publish", base));
	assert.ok(alone.includes("After approving, “Make it ready for the shops” is one more press here."));
});

test("an approved product that the shops have not got offers that one press", () => {
	const html = page.publishActHtml(view("publish", reader({ stage: { key: "approved", label: "Approved", tone: "green" }, shop_copies: { approved: 2, ready: 1, why: ["A price is missing"] }, can_reopen: true })));
	assert.ok(html.includes("The shops have not got this approved version yet."));
	assert.ok(html.includes("A price is missing"));
	assert.ok(/class="pim-btn primary big wide" data-act="shops">Make it ready for the shops</.test(html));
	// Opening it again is never the dark button: it undoes an approval.
	assert.ok(/class="pim-btn wide" data-act="reopen">Open it for changes</.test(html));
	assert.equal(dark(html), 1);
});

test("an approved product that is ready says so and has no dark button", () => {
	const html = page.publishActHtml(view("publish", reader({ stage: { key: "approved", label: "Approved", tone: "green" }, shop_copies: { approved: 2, ready: 2 }, can_reopen: true })));
	assert.ok(html.includes("It is ready for the shops."));
	assert.ok(!acts(html).includes("shops"));
	assert.equal(dark(html), 0);
	// It does not say that any shop shows it: that is each shop's own line, below.
	assert.ok(!/visible|accepted/i.test(html));
});

test("whoever has just sent it back is told it is with its editor, also where they may change it themselves", () => {
	// A PIM Manager may edit too: the editor's list of what is open is not put before them as theirs.
	const back = { stage: { key: "sent_back", label: "Sent back", tone: "red" }, sent_back: { by: "A Manager", reason: "The title is wrong." } };
	const html = page.publishActHtml(view("publish", back, { did: "sent_back", after: { name: "p2", product_name: "Lantern" } }));
	assert.ok(html.includes("Sent back with what has to change."));
	assert.ok(html.includes("It is back with its editor, who puts it right and sends it for review again."));
	assert.ok(!html.includes("still open"));
	assert.ok(!acts(html).includes("send"));
	// The way on is the next product that waits, and it is the one dark button.
	assert.equal(dark(html), 1);
	assert.ok(/class="pim-btn primary wide" data-go="product" data-name="p2">Next to check: Lantern</.test(html));
	// Once the page is read again they see what an editor sees: they may change it.
	assert.ok(page.publishActHtml(view("publish", back)).includes("still open"));
});

test("whoever sent one is led on to the next of their list, at the step it stands at", () => {
	const sent = reader({ stage: { key: "check", label: "Being checked", tone: "blue" }, own_submission: true });
	const after = { name: "p2", product_name: "Lantern", step: { number: 2 }, list: "Sent back to you", count: 3 };
	const html = page.publishActHtml(view("publish", sent, { did: "sent", after: after }));
	assert.equal(dark(html), 1);
	assert.ok(html.includes('class="pim-btn primary wide" data-go="product" data-name="p2" data-route="[&quot;product&quot;,&quot;p2&quot;,&quot;step-2&quot;]">Next: Lantern<'));
	assert.ok(html.includes("Still open in “Sent back to you”: 3"));
	// Nothing else is open: the way back stands there already, once.
	const last = page.publishActHtml(view("publish", sent, { did: "sent", after: undefined }));
	assert.equal(dark(last), 0);
	assert.equal(acts(last).filter((act) => act === "leave").length, 1);
});

test("the next product to check is the plain button while this one still asks something", () => {
	// Somebody who checks and approves: after passing it on, approving it is theirs too.
	const both = reader({ stage: { key: "approve", label: "Waits for approval", tone: "blue" }, can_pass: true, can_send_back: true, passes_to: "Approved" });
	const html = page.publishActHtml(view("publish", both, { did: "passed", after: { name: "p2", product_name: "Lantern" } }));
	assert.equal(dark(html), 1);
	assert.ok(/class="pim-btn primary big" data-act="pass">Approve</.test(html));
	assert.ok(/class="pim-btn wide" data-go="product" data-name="p2">Next to check: Lantern</.test(html));
	// Approved, and one more press makes it ready for the shops: that press is the dark one.
	const ready = reader({ stage: { key: "approved", label: "Approved", tone: "green" }, shop_copies: { approved: 1, ready: 0, why: [] }, can_reopen: true });
	const after = page.publishActHtml(view("publish", ready, { did: "approved", after: { name: "p2", product_name: "Lantern" } }));
	assert.equal(dark(after), 1);
	assert.ok(/class="pim-btn primary big wide" data-act="shops"/.test(after));
	assert.ok(/class="pim-btn wide" data-go="product" data-name="p2"/.test(after));
});

test("no state of Review and publish has two dark buttons", () => {
	const stages = {
		draft: { key: "draft", label: "Draft", tone: "gray" },
		sent_back: { key: "sent_back", label: "Sent back", tone: "red" },
		check: { key: "check", label: "Being checked", tone: "blue" },
		approve: { key: "approve", label: "Waits for approval", tone: "blue" },
		approved: { key: "approved", label: "Approved", tone: "green" },
	};
	const people = [
		{},
		{ left: [{ part: "basics", text: "Choose its category" }] },
		{ can_pass: true, can_send_back: true, passes_to: "Approved" },
		reader(),
		reader({ own_submission: true, can_send_back: true }),
		reader({ can_pass: true, can_send_back: true, passes_to: "Waiting for approval" }),
		reader({ can_pass: true, can_send_back: true, passes_to: "Approved", approving_readies: true }),
		reader({ can_reopen: true, shop_copies: { approved: 1, ready: 0, why: [] } }),
		reader({ can_reopen: true, shop_copies: { approved: 1, ready: 1 } }),
	];
	const pressed = [undefined, "sent", "passed", "approved", "approved_ready", "sent_back", "taken_back", "ready", "reopened"];
	let drawn = 0;
	Object.keys(stages).forEach((key) => {
		people.forEach((person, at) => {
			[undefined, null, { name: "p2", product_name: "Lantern" }].forEach((after) => {
				pressed.forEach((did) => {
					const more = Object.assign(after === undefined ? {} : { after: after }, did ? { did: did } : {});
					const html = page.publishActHtml(view("publish", Object.assign({}, person, { stage: stages[key] }), more));
					assert.ok(dark(html) <= 1, key + " / person " + at + " / after " + did + " has " + dark(html) + " dark buttons");
					drawn += 1;
				});
			});
		});
	});
	assert.equal(drawn, 5 * 9 * 3 * 9);
});

// ---- Review and publish: how far it is in each shop -------------------------------------------

const FIVE = [
	{ key: "prepared", label: "Prepared", number: 1, state: "done", note: "" },
	{ key: "queued", label: "On the send list", number: 2, state: "here", note: "Not sent yet" },
	{ key: "accepted", label: "Accepted by the shop", number: 3, state: "todo", note: "" },
	{ key: "seen", label: "Seen at the shop", number: 4, state: "todo", note: "" },
	{ key: "visible", label: "Visible to buy", number: 5, state: "todo", note: "" },
];

function shopRow(changes) {
	return Object.assign({ shop: "Shop One", title: "Shop One", key: "waiting", label: "Not sent yet", tone: "gray", note: "" }, changes || {});
}

test("a shop's line from a store app without steps is drawn as it always was", () => {
	const html = page.publishShopsHtml(view("publish", { in_shops: [shopRow({ note: "It goes with the next round." })] }));
	assert.ok(html.includes("How far it is in each shop"));
	assert.ok(html.includes("<strong>Shop One</strong>"));
	assert.ok(html.includes("Not sent yet"));
	assert.ok(html.includes("It goes with the next round."));
	assert.ok(!html.includes("pim-path"));
	assert.equal(page.publishShopsHtml(view("publish")), "");
});

test("a shop's line with the store app's five steps shows them, each in words", () => {
	const html = page.publishShopsHtml(view("publish", { in_shops: [shopRow({ stage: "queued", stages: FIVE, last: { result: "Waiting for the next round", when: "26 Dec, 17:05" }, who: "Sales staff" })] }));
	assert.ok(html.includes('aria-label="How far it is at Shop One"'));
	FIVE.forEach((one) => assert.ok(html.includes(one.label)));
	assert.ok(html.includes("Last known: Waiting for the next round, 26 Dec, 17:05"));
	// Who puts it right is named only where something went wrong.
	assert.ok(!html.includes("Who puts it right"));
	// The steps are read, not pressed.
	assert.ok(!html.includes("<button"));
});

test("nothing says accepted, seen or visible as done unless the shop's line says so", () => {
	const html = page.publishShopsHtml(view("publish", { stage: { key: "approved", label: "Approved", tone: "green" }, in_shops: [shopRow({ stage: "queued", stages: FIVE })] }));
	const done = html.match(/<li class="done[^"]*">.*?<\/li>/g) || [];
	assert.equal(done.length, 1);
	assert.ok(done[0].includes("Prepared"));
	["Accepted by the shop", "Seen at the shop", "Visible to buy"].forEach((label) => {
		const item = html.match(new RegExp('<li class="([^"]*)">(?:(?!</li>).)*' + label))[1];
		assert.equal(item, "todo");
	});
});

test("a shop the product is not for has no steps drawn under it", () => {
	const html = page.publishShopsHtml(view("publish", { in_shops: [shopRow({ title: "Shop Two", stage: "not_for_shop", label: "Not for this shop", stages: FIVE.map((one) => Object.assign({}, one, { state: "todo", note: "" })) })] }));
	assert.ok(html.includes("Not for this shop"));
	assert.ok(!html.includes("pim-path"));
});

test("each shop goes by the name Step 3 gave it, with the connection it is sent through beside it", () => {
	const places = [
		{ surface: "gh", label: "Ghana shop", on: true },
		{ surface: "tg", label: "Togo shop", on: false },
		{ surface: "web", label: "Web shop", on: true },
		{ surface: "till", label: "Accra till", on: true, in_person: true },
	];
	const rows = [shopRow({ stage: "accepted", label: "The shop has it", stages: FIVE, surfaces: ["gh", "tg"] }), shopRow({ shop: "Shop Two", title: "Shop Two", stage: "not_for_shop", label: "Not for this shop", surfaces: [] })];
	const html = page.publishShopsHtml(view("publish", { places: places, in_shops: rows }));
	assert.ok(html.includes("<strong>Ghana shop</strong>"));
	assert.ok(html.includes("Sent through Shop One"));
	assert.ok(!html.includes("Togo shop"));
	// A shop it sells in that no connection serves is said, not left out. A till is sent nothing.
	assert.ok(/<strong>Web shop<\/strong><\/p><p class="pim-muted">No connection of the store app serves this shop yet/.test(html));
	assert.ok(!html.includes("Accra till"));
	// Shops it is not for are folded away under the ones it is for.
	assert.ok(html.indexOf("Shops it is not for (1)") > html.indexOf("Ghana shop"));
	assert.ok(html.indexOf("<strong>Shop Two</strong>") > html.indexOf("Shops it is not for (1)"));
	// An older store app that names no shops of Step 3: its lines stand as they did, and nothing is missed.
	const older = page.publishShopsHtml(view("publish", { places: places, in_shops: [shopRow()] }));
	assert.ok(older.includes("<strong>Shop One</strong>"));
	assert.ok(!older.includes("No connection"));
	assert.ok(!older.includes("Sent through"));
});

test("the approved page says how it went for the shop it was prepared for", () => {
	const approved = { stage: { key: "approved", label: "Approved", tone: "green" }, shop_copies: { approved: 1, ready: 1 }, can_reopen: true, places: [{ surface: "gh", label: "Ghana shop", on: true }] };
	const went = page.publishActHtml(view("publish", reader(Object.assign({}, approved, { in_shops: [shopRow({ stage: "accepted", label: "The shop has it", note: "Last update: 26 Dec, 21:59", surfaces: ["gh"] })] }))));
	assert.ok(went.includes("It is ready for the shops. How it went:"));
	assert.ok(/<li><strong>Ghana shop<\/strong> .*The shop has it.*Last update: 26 Dec, 21:59/.test(went));
	assert.ok(!went.includes("next round"));
	const waits = page.publishActHtml(view("publish", reader(Object.assign({}, approved, { in_shops: [shopRow({ stage: "queued", surfaces: ["gh"] })] }))));
	assert.ok(waits.includes("on its next round. Where it stands now:"));
	// No line of the store app: nothing is said about how it went.
	const unknown = page.publishActHtml(view("publish", reader(approved)));
	assert.ok(unknown.includes("It is ready for the shops."));
	assert.ok(!unknown.includes("How it went"));
});

test("a change that failed says who puts it right, and offers the retry only where the store app gives one", () => {
	const failed = shopRow({ stage: "failed", label: "Refused by the shop", tone: "red", stages: FIVE, who: "Sales staff", note: "The shop refused the price." });
	const without = page.publishShopsHtml(view("publish", { in_shops: [failed] }));
	assert.ok(without.includes("Who puts it right: Sales staff."));
	assert.ok(!without.includes("publish-retry"));
	const withRetry = page.publishShopsHtml(view("publish", { in_shops: [Object.assign({}, failed, { retry: { label: "Send it again", method: "some.method", args: { shop: "Shop One" }, confirm: "" } })] }));
	assert.ok(/data-act="publish-retry" data-shop="Shop One" data-label="Shop One">Send it again</.test(withRetry));
	assert.equal(dark(withRetry), 0);
	// A retry without a method is not a button.
	assert.ok(!page.publishShopsHtml(view("publish", { in_shops: [Object.assign({}, failed, { retry: { label: "Send it again" } })] })).includes("publish-retry"));
});

test("sending it to the shop again leads where that helps; otherwise the line says what is put right first", () => {
	const approved = { stage: { key: "approved", label: "Approved", tone: "green" }, shop_copies: { approved: 1, ready: 1 } };
	const retry = { label: "Try again", method: "some.method", args: { shop: "Shop One" }, confirm: "" };
	const failed = (changes) => shopRow(Object.assign({ stage: "failed", label: "The shop did not take it", tone: "orange", stages: FIVE, who: "A PIM Manager", note: "The shop did not answer.", surfaces: ["gh"] }, changes));
	const shown = (row, more) => page.publishActHtml(view("publish", reader(Object.assign({}, approved, { in_shops: [row] })), more));
	const helps = shown(failed({ retry: Object.assign({ helps: true }, retry) }));
	assert.match(helps, /class="pim-btn primary big wide" data-act="publish-retry" data-shop="Shop One" data-label="Shop One">Send it to Shop One again</);
	assert.equal(dark(helps), 1);
	// Whoever has the button is not told that somebody else puts it right.
	assert.doesNotMatch(helps, /Who puts it right/);
	const refused = shown(failed({ note: "The shop did not accept our key.", retry: Object.assign({ helps: false }, retry) }));
	assert.equal(dark(refused), 0);
	assert.match(refused, /The shop did not accept our key\./);
	// An editor reads why, and who puts it right.
	const editor = shown(failed({}));
	assert.equal(dark(editor), 0);
	assert.match(editor, /Who puts it right: A PIM Manager\./);
	// Nobody knows whether it arrived: the way to where that is said.
	const unsure = shown(failed({ stage: "unsure", go: { label: "Look at the update", address: "/desk/update/1" } }));
	assert.match(unsure, /<a class="pim-btn primary big wide" href="\/desk\/update\/1">Shop One: Look at the update<\/a>/);
	// Afterwards the store app's words stay on the page, and the way on is the person's own list.
	const after = shown(failed({ stage: "queued", label: "The shop has it", who: "" }), { did: { again: "1 update goes to Shop One again." } });
	assert.match(after, /<p class="pim-receipt pim-publish-did" role="status"><strong>1 update goes to Shop One again\.<\/strong><\/p>/);
	assert.match(after, /class="pim-btn primary big wide" data-go="home">Return to My Work</);
	assert.equal(dark(after), 1);
	assert.equal(page.rowNext({ step: step("publish"), stage: { key: "approved" }, not_taken: { shops: ["Shop One"], unsure: [] } }, "not_taken"), "Read why Shop One did not take it, and send it again");
	assert.equal(page.rowNext({ step: step("publish"), stage: { key: "approved" }, not_taken: { shops: [], unsure: ["Shop One"] } }, "not_taken"), "Look whether Shop One has it, and say so");
});

// ---- Review and publish: the words written for each shop --------------------------------------

function shopWords(texts, changes) {
	return Object.assign({ may_write: true, fewest: 10, shops: [{ value: "gh", label: "Ghana shop", texts: texts }] }, changes || {});
}

function text(changes) {
	return Object.assign({ place: "", locale: "en-GH", label: "English (Ghana)", phrases: 3, own_words: true, stage: { key: "draft", label: "Draft", tone: "gray" } }, changes || {});
}

test("each shop's words say how far they are, and open in Step 3 with shop and language", () => {
	const html = page.publishWordsHtml(view("publish", {}, { shops: shopWords([text()]) }));
	assert.ok(html.includes("The words written for each shop"));
	assert.ok(html.includes("English (Ghana) · 3 of 10 search phrases"));
	assert.ok(/data-act="publish-words" data-shop="gh" data-label="Ghana shop" data-place="" data-locale="en-GH">Open in Step 3</.test(html));
	assert.equal(dark(html), 0);
	assert.equal(page.publishWordsHtml(view("publish")), "");
	assert.equal(page.publishWordsHtml(view("publish", {}, { shops: shopWords([]) })), "");
});

test("words are offered for checking only where something is written and the person may write", () => {
	const send = (v) => acts(page.publishWordsHtml(v)).includes("publish-words-send");
	assert.equal(send(view("publish", {}, { shops: shopWords([text()]) })), true);
	assert.equal(send(view("publish", {}, { shops: shopWords([text({ stage: { key: "sent_back", label: "Sent back", tone: "red" } })]) })), true);
	// Nothing of its own written: the shop shows the main words, and there is nothing to send.
	const empty = view("publish", {}, { shops: shopWords([text({ own_words: false, phrases: 0 })]) });
	assert.equal(send(empty), false);
	assert.ok(page.publishWordsHtml(empty).includes("no words of its own yet, so it shows the main words"));
	// Search phrases alone are the shop's too: they are sent, and it goes on showing the main words.
	const phrases = view("publish", {}, { shops: shopWords([text({ own_words: false, phrases: 10 })]) });
	assert.equal(send(phrases), true);
	assert.ok(page.publishWordsHtml(phrases).includes("no words of its own yet, so it shows the main words"));
	// Already with a checker, or approved: not sent twice.
	assert.equal(send(view("publish", {}, { shops: shopWords([text({ stage: { key: "check", label: "Being checked", tone: "blue" } })]) })), false);
	assert.equal(send(view("publish", {}, { shops: shopWords([text({ stage: { key: "approved", label: "Approved", tone: "green" } })]) })), false);
	// Somebody who may not write these words only opens them.
	assert.equal(send(view("publish", {}, { shops: shopWords([text()], { may_write: false }) })), false);
});

test("a shop's own words lead before the product is sent, and the product can go without them", () => {
	// Everything in the steps is there: what is left is the words written for one shop, still a draft.
	const ready = {
		primary_category: "Toothbrushes",
		pictures: [{ name: "m1", product_media: "m1", url: "/files/a.png", is_main: 1, label: "Front", alt_text: "Front" }],
		text: { title: "Brush", short_description: "A brush.", long_description: "A good brush.", long_html: "", formatted: false },
		versions: [{ name: "v1", item_code: "J-1", item_label: "J-1", choices: [] }],
		general: { done: { by: "Ama", on: "26 Dec" }, can_press: false, company_skus: {}, companies: [], without_code: 0 },
	};
	const more = (texts) => ({ source: { name: "s1", text: "Brush", checked: { by: "Ama", on: "26 Dec" } }, shops: shopWords(texts) });
	const nothing = page.publishActHtml(view("publish", ready, more([])));
	assert.ok(nothing.includes("Nothing is open. It can go for review."), nothing);
	assert.ok(/class="pim-btn big wide primary" data-act="send">Send for review</.test(nothing));
	const html = page.publishActHtml(view("publish", ready, more([text()])));
	assert.equal(dark(html), 1);
	assert.ok(/class="pim-btn primary big wide" data-act="publish-words-send"[^>]*>Next: Send the words for Ghana shop for checking</.test(html));
	assert.ok(/class="pim-btn big wide" data-act="send">Send for review without them</.test(html));
	// Sent, and with their checker: the product itself is the next thing.
	const waits = page.publishActHtml(view("publish", ready, more([text({ stage: { key: "check", label: "Being checked", tone: "blue" } })])));
	assert.ok(/class="pim-btn big wide primary" data-act="send">Send for review</.test(waits));
});

test("whoever sent the product still finds the words of a shop to send", () => {
	const sent = reader({ stage: { key: "check", label: "Being checked", tone: "blue" }, own_submission: true });
	const html = page.publishActHtml(view("publish", sent, { shops: shopWords([text()]) }));
	assert.equal(dark(html), 1);
	assert.ok(acts(html).includes("publish-words-send"));
	assert.ok(html.includes("are still a draft. They have their own check"));
	assert.ok(!html.includes("There is nothing for you to do until then"));
	// Search phrases alone are named for what they are.
	const alone = page.publishActHtml(view("publish", sent, { shops: shopWords([text({ own_words: false, phrases: 10 })]) }));
	assert.equal(dark(alone), 1);
	assert.ok(/data-act="publish-words-send"[^>]*>Next: Send the search phrases for Ghana shop for checking</.test(alone));
	assert.ok(alone.includes("and that shop gets them once they are approved."));
	assert.equal(page.publishWordsNext(view("publish", sent, { shops: shopWords([text({ own_words: false, phrases: 0 })]) })), null);
	// Refused once: the next press opens them, because the same press would be refused again.
	const one = page.publishWordsNext(view("publish", sent, { shops: shopWords([text()]) }));
	const refused = page.publishActHtml(view("publish", sent, { shops: shopWords([text()]), words_refused: page.publishWordsWhere(one) }));
	assert.ok(!acts(refused).includes("publish-words-send"));
	assert.ok(/data-act="publish-words"[^>]*>Next: Put the words for .* right</.test(refused));
	// Words for a shop the product is not sold in: nobody reads them there, so nobody is asked for them.
	const elsewhere = shopWords([]);
	elsewhere.shops = [{ value: "tg", label: "Togo shop", on: false, texts: [text()] }, { value: "gh", label: "Ghana shop", on: true, texts: [text()] }];
	assert.equal(page.publishWordsNext(view("publish", sent, { shops: elsewhere })).shop.value, "gh");
	elsewhere.shops.pop();
	assert.equal(page.publishWordsNext(view("publish", sent, { shops: elsewhere })), null);
	// Somebody else's product, or words that were sent: nothing is asked.
	assert.equal(dark(page.publishActHtml(view("publish", sent, { shops: shopWords([text({ stage: { key: "check", label: "Being checked", tone: "blue" } })]) }))), 0);
	assert.equal(dark(page.publishActHtml(view("publish", Object.assign({}, sent, { own_submission: false }), { shops: shopWords([text()]) }))), 0);
});

test("after the approval the words that wait for this person are the next thing", () => {
	const approved = reader({ stage: { key: "approved", label: "Approved", tone: "green" }, shop_copies: { approved: 1, ready: 1 }, can_reopen: true });
	const waits = text({ stage: { key: "check", label: "Being checked", tone: "blue" }, yours: true });
	const html = page.publishActHtml(view("publish", approved, { shops: shopWords([waits]), did: "approved_ready", after: { name: "p2", product_name: "Lantern" } }));
	assert.equal(dark(html), 1);
	assert.ok(/class="pim-btn primary big wide" data-act="publish-words"[^>]*>Next: Check the words for /.test(html));
	assert.ok(html.includes("Approving the product did not approve them"));
	assert.ok(/class="pim-btn wide" data-go="product" data-name="p2"/.test(html));
	assert.ok(page.publishWordsHtml(view("publish", approved, { shops: shopWords([waits]) })).includes(">Check these words<"));
	// No other product waits: with words that do, the way back does not say that nothing is waiting.
	const last = page.publishActHtml(view("publish", approved, { shops: shopWords([waits]), did: "approved_ready", after: null }));
	assert.ok(last.includes(">Back to your work<"));
	assert.ok(!last.includes("Nothing else is waiting"));
	// They wait for somebody else: there is nothing to press here, and the page says with whom they are.
	const theirs = page.publishActHtml(view("publish", approved, { shops: shopWords([text({ stage: waits.stage, yours: false })]) }));
	assert.equal(dark(theirs), 0);
	assert.ok(theirs.includes("The words written for Ghana shop are being checked by a PIM Manager."));
	assert.ok(!page.publishActHtml(view("publish", approved, { shops: shopWords([]) })).includes("are being checked by a PIM Manager"));
	// The shops have not got the approved product: that press comes first.
	const first = page.publishActHtml(view("publish", Object.assign({}, approved, { shop_copies: { approved: 1, ready: 0, why: [] } }), { shops: shopWords([waits]) }));
	assert.equal(dark(first), 1);
	assert.ok(/primary big wide" data-act="shops"/.test(first));
});

test("whoever wrote it reads how it went, and sends a shop's words, without the press that is a Manager's", () => {
	const approved = reader({
		stage: { key: "approved", label: "Approved", tone: "green" },
		places: [{ surface: "gh", label: "Ghana shop", on: true }],
		in_shops: [shopRow({ stage: "accepted", label: "The shop has it", surfaces: ["gh"] })],
	});
	const html = page.publishActHtml(view("publish", approved, { shops: shopWords([text()]) }));
	assert.ok(html.includes("Where it stands in each shop:"));
	assert.ok(html.includes("pim-publish-outcome"));
	// Whether it was made ready for the shops is not known to this login, so nothing is said of it.
	assert.ok(!html.includes("ready for the shops"));
	assert.equal(dark(html), 1);
	assert.ok(acts(html).includes("publish-words-send"));
	assert.ok(html.includes("ask a PIM Manager to open it again"));
	// Stopped: no words are asked for.
	const stopped = Object.assign({ selling: { stopped: true } }, approved);
	assert.equal(dark(page.publishActHtml(view("publish", stopped, { shops: shopWords([text()]) }))), 0);
});

test("search phrases on Review and publish are counted, never demanded", () => {
	const html = page.publishWordsHtml(view("publish", {}, { shops: shopWords([text({ phrases: 0 })]) }));
	assert.ok(html.includes("0 of 10 search phrases"));
	assert.ok(!/must|required|needs/i.test(html));
	// Too few phrases keep no step open on Review and publish.
	const open = page.publishOpen(view("publish", {}, { shops: shopWords([text({ phrases: 0 })]) }));
	assert.ok(open.every((one) => one.open.every((row) => !/search phrases/.test(row.text))));
});

// ---- A product that was sent back -------------------------------------------------------------

test("the reason a product came back is on every step, with the way to send it again", () => {
	const back = { sent_back: { by: "A Reviewer", reason: "The title is wrong.\nSee the pack." }, stage: { key: "sent_back", label: "Sent back", tone: "red" } };
	assert.equal(page.sentBackHtml(view("words")), "");
	const onStep = page.sentBackHtml(view("words", back));
	assert.ok(onStep.includes("A Reviewer sent it back:"));
	assert.ok(onStep.includes("The title is wrong.<br>See the pack."));
	assert.ok(/data-act="path-go" data-step="publish">Go to Review and publish</.test(onStep));
	// On Review and publish each of the four steps is one press away, and none is the dark one.
	const onReview = page.sentBackHtml(view("publish", back));
	["source", "general", "words", "pictures"].forEach((key) => assert.ok(onReview.includes('data-act="path-go" data-step="' + key + '"')));
	assert.ok(!onReview.includes('data-step="publish"'));
	assert.equal(dark(onReview), 0);
	assert.ok(onReview.includes("send it for review again from here"));
	// Somebody who may change it and not send it is not told to send it.
	const mayNotSend = page.sentBackHtml(view("publish", Object.assign({ can_send: false }, back)));
	assert.ok(mayNotSend.includes("A PIM Editor sends it for review again."));
	assert.ok(!mayNotSend.includes("from here"));
	assert.ok(page.sentBackHtml(view("words", Object.assign({ can_send: false }, back))).includes("a PIM Editor sends it again:"));
	// Whoever cannot change it reads the reason and is offered no way to repair it.
	const reads = page.sentBackHtml(view("publish", reader(back)));
	assert.ok(reads.includes("The title is wrong."));
	assert.ok(!reads.includes("<button"));
});

test("a product on which nothing was changed since it was sent back says so before it is sent again", () => {
	const back = (changes) => ({ sent_back: Object.assign({ by: "A Reviewer", reason: "The title is wrong.", step: "words", unchanged: true }, changes || {}), stage: { key: "sent_back", label: "Sent back", tone: "red" } });
	const said = "Nothing on the product itself has changed since it was sent back.";
	const same = page.publishActHtml(view("publish", back()));
	assert.ok(same.includes(said));
	// It is said, not refused, and sending is not the dark button.
	assert.ok(/class="pim-btn big wide" data-act="send">Send for review as it is</.test(same));
	assert.equal(dark(same), 1);
	assert.ok(!page.publishActHtml(view("publish", back({ unchanged: false }))).includes(said));
	assert.ok(!page.publishActHtml(view("publish")).includes(said));
	// Where nobody said a step there is none to lead to.
	assert.ok(!page.publishActHtml(view("publish", back({ step: null }))).includes("Put it right in"));
	assert.ok(dark(page.publishActHtml(view("publish", back({ step: null })))) <= 1);
});

test("a product sent back about a step names that step and leads there in one press", () => {
	const back = { sent_back: { by: "A Reviewer", reason: "The pack of 6 has no picture.", step: "pictures" }, stage: { key: "sent_back", label: "Sent back", tone: "red" } };
	// From Review and publish: the step is named, it is the only one offered, and it is not dark.
	const onReview = page.sentBackHtml(view("publish", back));
	assert.ok(onReview.includes("It is about Step 4: Choose and check pictures."));
	assert.ok(/data-act="path-go" data-step="pictures">Open Step 4: Choose and check pictures</.test(onReview));
	["source", "general", "words"].forEach((key) => assert.ok(!onReview.includes('data-step="' + key + '"')));
	assert.ok(onReview.includes("Put it right there, and send it for review again from here."));
	assert.equal(dark(onReview), 0);
	// On another step the way to the named step is offered, beside the way to send it again.
	const elsewhere = page.sentBackHtml(view("general", back));
	assert.ok(elsewhere.includes("It is about Step 4: Choose and check pictures."));
	assert.ok(elsewhere.includes('data-act="path-go" data-step="pictures"'));
	assert.ok(elsewhere.includes('data-step="publish">Go to Review and publish<'));
	// On the step itself nothing leads away but the way to send it again.
	const there = page.sentBackHtml(view("pictures", back));
	assert.ok(there.includes("It is about this step."));
	assert.ok(!there.includes('data-step="pictures"'));
	assert.ok(there.includes('data-step="publish">Go to Review and publish<'));
	// Whoever cannot change it reads which step and is offered no button.
	const reads = page.sentBackHtml(view("publish", reader(back)));
	assert.ok(reads.includes("It is about Step 4: Choose and check pictures."));
	assert.ok(!reads.includes("<button"));
	// A step the page does not have, or the review, is read as "not said".
	["nothing", "publish"].forEach((step) => {
		const unsaid = page.sentBackHtml(view("publish", { sent_back: { by: "A Reviewer", reason: "x", step: step } }));
		assert.ok(!unsaid.includes("It is about"));
		assert.ok(unsaid.includes('data-step="source"'));
	});
});

test("the window that asks what has to change offers the four numbered steps and not being sure, with none chosen", () => {
	const steps = page.reasonSteps(view("publish"));
	assert.deepEqual(steps.map((one) => one.value), ["", "source", "general", "words", "pictures", "unsure"]);
	assert.equal(steps[0].label, "Choose the step");
	assert.equal(steps[5].label, "More than one step, or I am not sure");
	assert.equal(steps[4].label, "Step 4: Choose and check pictures");
});

test("a reason with markup in it is shown as text", () => {
	const html = page.sentBackHtml(view("general", { sent_back: { by: "<b>R</b>", reason: "<script>x</script>" } }));
	assert.ok(!html.includes("<script>"));
	assert.ok(html.includes("&lt;script&gt;"));
	assert.ok(html.includes("&lt;b&gt;R&lt;/b&gt; sent it back:"));
});

// ---- Review and publish as a whole ------------------------------------------------------------

test("under its card Review and publish shows the shops first, then each shop's words", () => {
	const html = page.publishBodyHtml(view("publish", { in_shops: [shopRow()] }, { shops: shopWords([text()]) }));
	assert.ok(html.indexOf("pim-publish-shops") !== -1);
	assert.ok(html.indexOf("pim-publish-shops") < html.indexOf("pim-publish-words"));
});

test("the page of Review and publish has one dark button for an editor, and its way back is Step 4", () => {
	const html = page.stagedHtml(view("publish", { in_shops: [shopRow({ stage: "queued", stages: FIVE })] }, { shops: shopWords([text()]) }));
	assert.equal(dark(html), 1);
	assert.ok(html.includes("Back to Step 4: Choose and check pictures"));
	assert.ok(html.includes("Review and publish"));
});

test("the whole page of Review and publish has one dark button for whoever checks, and none for whoever waits", () => {
	const checks = reader({ stage: { key: "check", label: "Being checked", tone: "blue" }, can_pass: true, can_send_back: true, passes_to: "Waiting for approval" });
	const asked = page.stagedHtml(view("publish", checks, { after: { name: "p2", product_name: "Lantern" }, did: "passed" }));
	assert.equal(dark(asked), 1);
	assert.ok(asked.includes("Would you buy from this page?"));
	const waits = page.stagedHtml(view("publish", reader({ stage: { key: "check", label: "Being checked", tone: "blue" }, own_submission: true })));
	assert.equal(dark(waits), 0);
	assert.ok(waits.includes("Return to My Work"));
});
