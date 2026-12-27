// The simple pages and the AI's work (D72): "How should it be done?" beside each button that
// starts it, and the panel "What the pack and papers say".

const test = require("node:test");
const assert = require("node:assert/strict");

const page = require("./support/pim_home_page.js");

const prompts = [
	{ name: "PIM-AIP-00001", title: "Read everything on the pack", note: "For a pack with much small print." },
	{ name: "PIM-AIP-00002", title: 'Read a "data" sheet', note: "" },
];

function product(changes) {
	return Object.assign(
		{
			name: "p1",
			product_name: "Hammer",
			stage: { key: "draft", label: "Draft", tone: "gray" },
			text: { title: "Hammer", short_description: "", long_description: "", long_html: "", formatted: false },
			details: [],
			pictures: [{ name: "m1", url: "/files/a.png" }],
			documents: [],
			versions: [],
			differs_by: [],
			places: [],
			left: [],
			later: [],
			given_to: [],
			can_edit: true,
		},
		changes || {}
	);
}

function source(changes) {
	return Object.assign(
		{
			name: "",
			html: "",
			seen: "",
			checked: false,
			checked_by: "",
			checked_day: "",
			sent: false,
			can_change: true,
			notes: 0,
			new_notes: 0,
			theirs: false,
			most: 40000,
			most_sources: 12,
			reads: true,
			reading: { state: "", message: "" },
			sources: [],
			prompts: prompts,
		},
		changes || {}
	);
}

function view(changes, more) {
	return Object.assign({ name: "product", id: "p1", product: product(), source: source(changes) }, more || {});
}

test("nothing chosen and nothing typed sends nothing with the start of a run", () => {
	assert.deepEqual(page.wishes(undefined), {});
	assert.deepEqual(page.wishes({}), {});
	assert.deepEqual(page.wishes({ prompt: "", more: "  \n " }), {});
	// So the request is the one the page has always sent.
	assert.deepEqual(Object.assign({ product: "p1" }, page.wishes({})), { product: "p1" });
});

test("what was chosen and typed is sent under the names the server reads", () => {
	assert.deepEqual(page.wishes({ prompt: "PIM-AIP-00001" }), { prompt: "PIM-AIP-00001" });
	assert.deepEqual(page.wishes({ more: " Keep the French as printed. " }), { extra_instructions: "Keep the French as printed." });
	assert.deepEqual(page.wishes({ prompt: "PIM-AIP-00002", more: "Sizes too" }), { prompt: "PIM-AIP-00002", extra_instructions: "Sizes too" });
});

test("the choice is closed, begins with As usual, and has a box for anything to add", () => {
	const html = page.howHtml(prompts, "photos", {});
	assert.match(html, /^<details class="pim-how" data-keep-open="how-photos"><summary>How should it be done\?<\/summary>/);
	assert.doesNotMatch(html, /<details[^>]* open/);
	const options = [...html.matchAll(/<option value="([^"]*)"( selected)?>([^<]*)</g)].map((match) => [match[1], match[3]]);
	assert.deepEqual(options, [
		["", "As usual"],
		["PIM-AIP-00001", "Read everything on the pack"],
		["PIM-AIP-00002", "Read a &quot;data&quot; sheet"],
	]);
	assert.doesNotMatch(html, / selected/);
	// The line that opens it names the choice, so the list itself is named for a screen reader only.
	assert.match(html, /<select id="pim-how-photos" aria-label="How should it be done\?" data-how="photos" data-how-part="prompt">/);
	assert.match(html, /<label for="pim-how-photos-more">Anything to add\?<\/label><textarea id="pim-how-photos-more" rows="2" maxlength="1000" data-how="photos" data-how-part="more"><\/textarea>/);
});

test("with no prompt in the library there is only the box to type in", () => {
	for (const none of [[], undefined, null]) {
		const html = page.howHtml(none, "write", {});
		assert.doesNotMatch(html, /<select/);
		assert.match(html, /Anything to add\?/);
	}
});

test("drawing the page again keeps what was chosen, typed and opened", () => {
	const kept = { how: { local: { prompt: "PIM-AIP-00001", more: "Say <b>Lomé</b>" } }, opened: { "how-local": true } };
	const html = page.howHtml(prompts, "local", kept);
	assert.match(html, /<details class="pim-how" data-keep-open="how-local" open>/);
	assert.match(html, /<option value="PIM-AIP-00001" selected>/);
	assert.match(html, /data-how-note>For a pack with much small print\.<\/p>/);
	assert.match(html, />Say &lt;b&gt;Lomé&lt;\/b&gt;<\/textarea>/);
	// Another button's choice is its own.
	assert.doesNotMatch(page.howHtml(prompts, "write", kept), / selected| open>/);
});

test("each button that starts the AI on the simple pages has the choice beside it", () => {
	const ai = { writing: false, rows: [], questions: [], can_ask: true, message: "", prompts: prompts };
	const banner = page.aiBanner({ product: product(), ai: ai });
	assert.match(banner, /data-act="ask-ai"[\s\S]*data-keep-open="how-write"/);
	// While it writes, or with suggestions waiting, nothing can be started, so nothing is asked.
	assert.doesNotMatch(page.aiBanner({ product: product(), ai: Object.assign({}, ai, { writing: true }) }), /pim-how/);
	const words = { suggest_state: "ask", suggest_note: "", place_name: "Togo" };
	const local = page.localAskHtml(words, { ai: ai });
	assert.match(local, /data-act="local-suggest"[\s\S]*data-keep-open="how-local"/);
	assert.match(local, /Read everything on the pack/);
	assert.doesNotMatch(page.localAskHtml(Object.assign({}, words, { suggest_state: "writing" }), { ai: ai }), /pim-how/);
	assert.equal(page.localAskHtml(Object.assign({}, words, { suggest_state: "" }), { ai: ai }), "");
	// The suggestions have not arrived yet: the button is there, with the box to type in.
	assert.match(page.localAskHtml(words, { ai: null }), /Anything to add\?/);
});

test("the photos to read have the choice under Read the photos, and not once they are read", () => {
	const photos = (changes) => ({
		name: "photos",
		typing: false,
		form: { product_name: "", family: "", brand: "", manufacturer_model: "" },
		page: Object.assign(
			{
				reads: true,
				slots: [{ slot: "pack_front", label: "Front of the pack", help: "" }],
				many: [],
				name: "c1",
				photos: [{ photo: "x", slot: "pack_front", label: "Front of the pack", url: "/private/files/a.jpg", text: "", take_again: "" }],
				read_state: "Not read",
				same: [],
				read: { versions: [] },
				prompts: prompts,
			},
			changes || {}
		),
	});
	assert.match(page.photosHtml(photos()), /data-act="read-photos"[\s\S]*data-keep-open="how-photos"[\s\S]*Read everything on the pack/);
	assert.doesNotMatch(page.photosHtml(photos({ read_state: "Reading" })), /pim-how/);
	assert.doesNotMatch(page.photosHtml(photos({ reads: false, prompts: [] })), /pim-how/);
});

test("the panel is not there until there is something to show or to read", () => {
	assert.equal(page.sourceTextHtml({ product: product(), source: null }), "");
	// The AI is off and nothing was ever read: the page is as it was.
	assert.equal(page.sourceTextHtml(view({ reads: false, prompts: [] })), "");
	// Nothing to read from.
	assert.equal(page.sourceTextHtml(view({}, { product: product({ pictures: [] }) })), "");
	// Somebody who may not change it has nothing to do there before there is a text.
	assert.equal(page.sourceTextHtml(view({ can_change: false })), "");
	assert.match(page.sourceTextHtml(view()), /^<details class="pim-card pim-source" data-keep-open="source"><summary><span>What the pack and papers say<\/span><\/summary>/);
	assert.match(page.sourceTextHtml(view({ reads: false, notes: 2 })), /What the pack and papers say/);
});

test("it is closed until somebody opens it, and stays open when the page is drawn again", () => {
	assert.doesNotMatch(page.sourceTextHtml(view()), /<details class="pim-card pim-source"[^>]* open/);
	assert.match(page.sourceTextHtml(view({}, { opened: { source: true } })), /<details class="pim-card pim-source" data-keep-open="source" open>/);
});

test("what was read is offered to be put together, or the text is written by hand", () => {
	const none = page.sourceTextHtml(view());
	assert.match(none, /Nothing has been read from the pack or the papers yet\./);
	assert.doesNotMatch(none, /data-act="source-together"/);
	assert.match(none, /data-act="source-edit">Type what the pack says</);
	const read = page.sourceTextHtml(view({ notes: 3, new_notes: 3 }));
	assert.match(read, /3 notes of what was read/);
	assert.match(read, /<button class="pim-btn primary" data-act="source-together">Put together what was read</);
	assert.doesNotMatch(read, /source-check|source-again/);
});

test("a text nobody has checked says so, and the check is one press", () => {
	const html = page.sourceTextHtml(view({ name: "PIM-EVI-00009", html: "<h3>Front of the pack</h3><p>CLAW HAMMER</p>", notes: 2 }));
	assert.match(html, /<span class="pim-pill pim-orange">Not checked yet<\/span>/);
	assert.match(html, /<div class="pim-formatted pim-source-text"><h3>Front of the pack<\/h3><p>CLAW HAMMER<\/p><\/div>/);
	assert.match(html, /Nobody has checked this text yet, so the AI is not given it\./);
	assert.match(html, /<button class="pim-btn primary" data-act="source-check">I have checked this text</);
	assert.match(html, /data-act="source-edit">Change the text</);
	assert.match(html, /data-act="source-again">Start again from what was read</);
	assert.doesNotMatch(html, /Add what was read later/);
});

test("a checked text names who checked it, and what was read since can be added", () => {
	const html = page.sourceTextHtml(
		view({ name: "PIM-EVI-00009", html: "<p>CLAW HAMMER</p>", notes: 3, new_notes: 1, checked: true, checked_by: "Ama <Example>", checked_day: "26-12-2026", sent: true })
	);
	assert.match(html, /<span class="pim-pill pim-green">Checked<\/span>/);
	assert.match(html, /Checked by Ama &lt;Example&gt; on 26-12-2026\./);
	assert.doesNotMatch(html, /source-check|not given it/);
	assert.match(html, /data-act="source-together">Add what was read later</);
	assert.match(html, /1 more note was read since this text was put together\./);
	const unticked = page.sourceTextHtml(view({ name: "x", html: "<p>A</p>", checked: true, checked_by: "Ama", checked_day: "26-12-2026", sent: false }));
	assert.match(unticked, /It is unticked under Use in Write-ups, so the AI is not given it\./);
});

test("who may not change it reads it and has no button", () => {
	const html = page.sourceTextHtml(view({ name: "x", html: "<p>CLAW HAMMER</p>", can_change: false, reads: false, checked: true, checked_by: "Ama", checked_day: "26-12-2026", sent: true }));
	assert.match(html, /CLAW HAMMER/);
	assert.doesNotMatch(html, /<button|<input|<select|<textarea/);
});

test("the pictures and papers are ticked, with the choice, before anything is read", () => {
	const sources = [
		{ evidence: "PIM-EVI-00001", kind: "Document", label: 'data "sheet".pdf', picture: "", read: true },
		{ evidence: "PIM-EVI-00002", kind: "Picture", label: "Front of the pack", picture: "/files/a.png", read: false },
	];
	const closed = page.sourceTextHtml(view({ sources: sources }));
	assert.match(closed, /<button class="pim-btn" data-act="source-choose">Read these pictures and papers</);
	assert.doesNotMatch(closed, /type="checkbox"|source-read"|pim-how/);
	const open = page.sourceTextHtml(view({ sources: sources }, { source_choosing: true, source_ticked: { "PIM-EVI-00002": true } }));
	assert.match(open, /<legend>Read these pictures and papers<\/legend>/);
	assert.match(open, /data-act="source-tick" data-evidence="PIM-EVI-00001"><span>data &quot;sheet&quot;\.pdf <span class="pim-muted">read already<\/span>/);
	assert.match(open, /data-act="source-tick" data-evidence="PIM-EVI-00002" checked><img/);
	assert.match(open, /At most 12 at a time\./);
	assert.match(open, /data-keep-open="how-source"[\s\S]*data-act="source-read">Read what is ticked</);
	// With nothing to tick the person is told where pictures are added.
	assert.match(page.sourceTextHtml(view({ notes: 1 }, { source_choosing: true })), /no pictures and no PDF documents to read yet/);
});

test("while the AI reads, the page says so; a reading that failed says why and can be started again", () => {
	const reading = page.sourceTextHtml(view({ reading: { state: "reading", message: "" } }, { source_choosing: true }));
	assert.match(reading, /<div class="pim-ai" role="status">The AI is reading the pictures and papers\. You can go on meanwhile\.<\/div>/);
	assert.doesNotMatch(reading, /source-choose|source-read"|type="checkbox"/);
	const busy = page.sourceTextHtml(view({ reading: { state: "reading", message: "The provider is busy. The PIM tries again soon." } }));
	assert.match(busy, /The provider is busy\. The PIM tries again soon\./);
	const failed = page.sourceTextHtml(view({ reading: { state: "failed", message: "1 could not be read: <the limit>" } }));
	assert.match(failed, /<div class="pim-note">1 could not be read: &lt;the limit&gt;<\/div><button class="pim-btn" data-act="source-choose">/);
	// With the AI off the text is still written and checked by hand.
	const off = page.sourceTextHtml(view({ reads: false, prompts: [], notes: 1 }));
	assert.doesNotMatch(off, /source-choose/);
	assert.match(off, /source-together/);
});

// ---- Is the value really in the source? (D72)

test("a suggestion whose words are not in its source says so, and can still be used", () => {
	const tip = { head: "Suggested", value: "24 Volt", may_use: true, data: 'data-act="answer" data-row="r1"', read_from: [{ label: "Box label", picture: "" }] };
	const plain = page.tipHtml(tip);
	assert.doesNotMatch(plain, /Not found in the source/);
	const marked = page.tipHtml(Object.assign({}, tip, { not_found: true }));
	assert.match(marked, /<p class="pim-help pim-not-found">Not found in the source: check it yourself\.<\/p><span class="pim-from">Box label<\/span>/);
	assert.match(marked, /<p>24 Volt<\/p>/);
	assert.match(marked, /data-use="1">Use<[\s\S]*data-use="0">Leave out</);
});

test("the full proposal page says the same beside the value", () => {
	const proposal = require("../../pim/doctype/pim_ai_proposal/pim_ai_proposal.js");
	const value = { row: "r1", label: "Voltage", target: "spec", proposed: "24 Volt", current: "", evidence: [], risk: "", decision: "Waiting", may_accept: true, may_refuse: true, lock: "" };
	assert.doesNotMatch(proposal.valueHtml(value), /Not found in the source/);
	const marked = proposal.valueHtml(Object.assign({}, value, { not_found: true }));
	assert.match(marked, /Not found in the source: check it yourself\./);
	assert.match(marked, /24 Volt/);
});
