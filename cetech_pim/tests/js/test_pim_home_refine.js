// The simple pages and pictures refined by AI (D78): the pictures to tick, each result beside its
// photo with its four buttons, and nothing at all while it is switched off.

const test = require("node:test");
const assert = require("node:assert/strict");

const page = require("./support/pim_home_page.js");

const prompts = [{ name: "PIM-AIP-00007", title: "A wooden table as the background", note: "For kitchen goods." }];

function refine(changes) {
	return Object.assign(
		{
			may_start: true,
			most: 10,
			prompts: prompts,
			pictures: [
				{ product_media: "m1", state: "" },
				{ product_media: "m2", state: "" },
				{ product_media: "m3", state: "web" },
			],
			working: 0,
			waits: "",
			message: "",
			results: [],
		},
		changes || {}
	);
}

function product(changes) {
	return Object.assign(
		{
			name: "p1",
			can_edit: true,
			documents: [],
			pictures: [
				{ product_media: "m1", label: "Main picture", alt_text: "A red kettle", url: "/files/kettle.jpg", is_main: true },
				{ product_media: "m2", label: "Picture 2", alt_text: "", url: "/files/side.jpg" },
				{ product_media: "m3", label: "Picture 3", alt_text: "", url: "https://pictures.example.test/back.jpg" },
			],
			refine: refine(),
		},
		changes || {}
	);
}

const result = { name: "PIM-PC-0001", product_media: "m1", label: "A red kettle", original_url: "/files/kettle.jpg", copy_url: "/private/files/kettle-refined.jpg", how: "A wooden table as the background", added: "Warm light.", asked_by: "editor@example.test" };

function view(changes, more) {
	return Object.assign({ product: product(changes) }, more || {});
}

test("nothing is drawn while refining is switched off, or for somebody who cannot change the product", () => {
	assert.equal(page.refineHtml(view({ refine: undefined })), "");
	assert.equal(page.refineHtml(view({ can_edit: false })), "");
	assert.doesNotMatch(page.partBody(view({ refine: undefined }), "pictures"), /refine/i);
});

test("one button offers it, under the product's pictures", () => {
	const html = page.partBody(view(), "pictures");
	assert.match(html, /data-act="refine-choose"[^>]*>Refine pictures with AI</);
	assert.doesNotMatch(html, /type="checkbox"/);
	// Nothing to offer without a picture that is on the product, and nothing to start when the person may not.
	assert.equal(page.refineHtml(view({ pictures: [] })), "");
	assert.equal(page.refineHtml(view({ refine: refine({ may_start: false }) })), "");
});

test("the pictures are ticked one by one, with why one cannot be", () => {
	const html = page.refineHtml(view({}, { refine_choosing: true, refine_ticked: { m2: true } }));
	assert.equal(html.match(/type="checkbox"/g).length, 3);
	assert.match(html, /<legend>Refine these pictures<\/legend>/);
	assert.match(html, /data-picture="m2" checked>/);
	assert.match(html, /data-picture="m1">/);
	assert.match(html, /data-picture="m3" disabled>[\s\S]*kept at a web address, so it cannot be sent/);
	assert.match(html, /never the goods/);
	assert.match(html, /At most 10 at a time\./);
	assert.match(html, /How should it be done\?/);
	assert.match(html, /A wooden table as the background/);
	assert.match(html, /data-act="refine-start"[^>]*>Refine what is ticked</);
	assert.match(html, /data-act="refine-close"[^>]*>Not now</);
});

test("a picture that is being refined, or whose result waits, cannot be ticked again", () => {
	const busy = refine({ pictures: [{ product_media: "m1", state: "busy" }, { product_media: "m2", state: "result" }], working: 1 });
	const html = page.refineHtml(view({ refine: busy }, { refine_choosing: true, refine_ticked: { m1: true, m2: true } }));
	assert.match(html, /data-picture="m1" disabled>[\s\S]*being refined now/);
	assert.match(html, /data-picture="m2" disabled>[\s\S]*its refined picture waits above/);
	assert.doesNotMatch(html, / checked/);
});

test("only what is ticked and can still be sent is sent", () => {
	const ticked = { m1: true, m3: true, gone: true };
	assert.deepEqual(page.refineTicked(view({}, { refine_ticked: ticked })), ["m1"]);
	assert.deepEqual(page.refineTicked(view({})), []);
});

test("each result stands beside its photo with its four buttons", () => {
	const html = page.refineHtml(view({ refine: refine({ results: [result] }) }));
	assert.match(html, /src="\/files\/kettle\.jpg"[\s\S]*<figcaption>The photo<\/figcaption>/);
	assert.match(html, /src="\/private\/files\/kettle-refined\.jpg"[\s\S]*<figcaption>Refined by AI<\/figcaption>/);
	assert.match(html, /Are the goods the same/);
	assert.match(html, /Asked for: A wooden table as the background\. Added: Warm light\./);
	assert.match(html, /data-copy="PIM-PC-0001" data-decision="keep" data-shops="every">Keep it for every shop</);
	assert.match(html, /data-copy="PIM-PC-0001" data-decision="keep" data-shops="chosen">Keep it for the shops I choose</);
	assert.match(html, /data-copy="PIM-PC-0001" data-decision="reject">Do not keep it</);
	assert.match(html, /data-act="refine-again-open" data-copy="PIM-PC-0001">Do this one again</);
	// Both pictures say what they are to somebody who cannot see them.
	assert.match(html, /alt="The photo as it is: A red kettle"/);
	assert.match(html, /alt="The picture refined by AI: A red kettle"/);
});

test("a result made as usual says so, and one that may not be started again has no such button", () => {
	const plain = Object.assign({}, result, { how: "", added: "" });
	const html = page.refineHtml(view({ refine: refine({ results: [plain], may_start: false }) }));
	assert.match(html, /Asked for: As usual\./);
	assert.doesNotMatch(html, /Added:/);
	assert.doesNotMatch(html, /refine-again-open/);
	assert.match(html, /Keep it for every shop/);
	assert.doesNotMatch(html, /refine-choose/);
});

test("doing one again asks how, for that one only", () => {
	const two = [result, Object.assign({}, result, { name: "PIM-PC-0002", product_media: "m2", label: "Picture 2" })];
	const html = page.refineHtml(view({ refine: refine({ results: two }) }, { refine_again: "PIM-PC-0002", opened: { "how-refine-again": true } }));
	assert.equal(html.match(/class="pim-refine-again"/g).length, 1);
	assert.match(html, /data-act="refine-again" data-copy="PIM-PC-0002">Do it again</);
	assert.match(html, /data-act="refine-again-close">Leave it</);
	assert.match(html, /data-how="refine-again"/);
	assert.match(html, /The picture above is then not kept\./);
	// The other result keeps its own button.
	assert.match(html, /data-act="refine-again-open" data-copy="PIM-PC-0001"/);
	assert.doesNotMatch(html, /data-act="refine-again-open" data-copy="PIM-PC-0002"/);
});

test("the page says that the AI is at work, that it waits, or why nothing came", () => {
	assert.match(page.refineHtml(view({ refine: refine({ working: 1 }) })), /role="status">The AI is refining 1 picture\. You can go on meanwhile\./);
	assert.match(page.refineHtml(view({ refine: refine({ working: 3 }) })), /The AI is refining 3 pictures\./);
	const waits = page.refineHtml(view({ refine: refine({ working: 2, waits: "The AI is busy. The PIM tries again in 2 minutes." }) }));
	assert.match(waits, /The AI is busy\. The PIM tries again in 2 minutes\./);
	assert.doesNotMatch(waits, /is refining/);
	const failed = page.refineHtml(view({ refine: refine({ message: "1 was not refined: Main picture: the provider declined." }) }));
	assert.match(failed, /class="pim-sub pim-note">1 was not refined/);
});

test("what staff typed or what a file is called cannot break the page", () => {
	const odd = Object.assign({}, result, { label: '<img src=x onerror="alert(1)">', how: "<b>bold</b>", added: '"quoted"' });
	const html = page.refineHtml(view({ refine: refine({ results: [odd] }) }));
	assert.doesNotMatch(html, /<img src=x/);
	assert.doesNotMatch(html, /<b>bold<\/b>/);
	assert.match(html, /&lt;b&gt;bold&lt;\/b&gt;/);
});

test("a picture refined by AI says so in the strip, and one picture's background can be made white on its own", () => {
	const p = product({ refine: undefined });
	p.pictures[1].made_with_ai = true;
	const strip = page.pictureStrip(p);
	assert.equal(strip.match(/Refined with AI/g).length, 1);
	assert.doesNotMatch(strip, /white-one/);
	const on = page.pictureStrip(Object.assign({}, p, { white_backgrounds: { may: true, copies: [] } }));
	assert.equal(on.match(/data-act="white-one"/g).length, 3);
	assert.match(on, /aria-label="Make the background of A red kettle white"/);
	// While copies wait to be chosen, or for somebody who may not decide, the button is not there.
	assert.doesNotMatch(page.pictureStrip(Object.assign({}, p, { white_backgrounds: { may: true, copies: [{ name: "c1" }] } })), /white-one/);
	assert.doesNotMatch(page.pictureStrip(Object.assign({}, p, { white_backgrounds: { may: false, copies: [] } })), /white-one/);
});
