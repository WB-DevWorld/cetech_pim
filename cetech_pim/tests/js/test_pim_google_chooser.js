// Choosing a Google category (D58): what the window draws, what it answers, and the buttons that open it.

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const chooser = require("../../public/js/pim_google_chooser.js");
const forms = require("../../public/js/pim_google_category.js");
const home = require("../../pim/page/pim_home/pim_home.js");

const anvils = { id: "1169", name: "Anvils", above: "Hardware > Tools", path: "Hardware > Tools > Anvils", path_fr: "Quincaillerie > Outils > Enclumes", opens: false, count: 0, examples: ["Anvil 10 kg"] };
const drills = { id: "1217", name: "Drills", above: "Hardware > Tools", path: "Hardware > Tools > Drills", path_fr: "", opens: true, count: 5, examples: [] };
const tools = { id: "1167", name: "Tools", path: "Hardware > Tools", path_fr: "", up: "632", may_be_exception: true };

function state(changes) {
	return Object.assign({ mode: "start", from: "start", exceptions: true, note: "", suggestions: [], found: null, level: null }, changes);
}

test("the reasons are the server's own", () => {
	const server = fs.readFileSync(path.join(__dirname, "../../services/google_categories.py"), "utf8");
	chooser.reasons.forEach((reason) => assert.ok(server.includes('"' + reason + '"'), reason));
});

test("an end category is used by pressing it, a parent opens and says how many are inside", () => {
	const html = chooser.bodyHtml(state({ mode: "level", level: { parent: tools, rows: [drills, anvils] } }));
	assert.match(html, /data-id="1217" data-opens="1"/);
	assert.match(html, /Drills \(5\)/);
	assert.match(html, /data-id="1169" data-opens="0"/);
	assert.equal(html.match(/Use this one/g).length, 1);
	assert.match(html, /Such as Anvil 10 kg/);
});

test("a suggestion says where it comes from, and names are escaped", () => {
	const html = chooser.bodyHtml(state({ suggestions: [Object.assign({}, anvils, { name: "<b>", from: ["Chosen for similar products"] })] }));
	assert.match(html, /Chosen for similar products/);
	assert.ok(!html.includes("<b>"));
});

test("a search never ends in nothing: the list and the way out stay", () => {
	const none = chooser.bodyHtml(state({ mode: "found", found: { rows: [], headings: [], loose: false, more: false } }));
	assert.match(none, /Look through the list/);
	assert.match(none, /None of these fits/);
	const loose = chooser.bodyHtml(state({ mode: "found", found: { rows: [anvils], headings: [drills], loose: true, more: true } }));
	assert.match(loose, /some of them/);
	assert.match(loose, /Look inside/);
});

test("the category map offers no way round an exact category", () => {
	const html = chooser.bodyHtml(state({ exceptions: false, mode: "level", level: { parent: tools, rows: [drills] } }));
	assert.ok(!html.includes("None of these fits"));
});

test("inside a parent the broad one may be asked for, with a reason and a note", () => {
	const inside = state({ mode: "none", from: "level", level: { parent: tools, rows: [] } });
	assert.match(chooser.bodyHtml(inside), /It belongs under Hardware &gt; Tools/);
	assert.equal(typeof chooser.noneChoice(inside, { answer: "broader", reason: chooser.reasons[0], note: " " }), "string");
	assert.deepEqual(chooser.noneChoice(inside, { answer: "broader", reason: chooser.reasons[0], note: " Palm nut tool " }), {
		category: "1167",
		path: "Hardware > Tools",
		reason: chooser.reasons[0],
		note: "Palm nut tool",
		none_fits: 0,
	});
	assert.equal(chooser.noneChoice(inside, { answer: "none", note: "A stool" }).none_fits, 1);
});

test("at the top of the list only 'nothing fits' is left", () => {
	const top = state({ mode: "none", from: "level", level: { parent: Object.assign({}, tools, { may_be_exception: false }), rows: [] } });
	assert.ok(!chooser.bodyHtml(top).includes('name="answer"'));
	assert.deepEqual(chooser.noneChoice(top, { answer: "broader", note: "A stool" }).none_fits, 1);
});

function form(doc, roles) {
	const buttons = {};
	const calls = [];
	const frm = { doc: Object.assign({ name: "P1", editorial_state: "Draft" }, doc), is_new: () => false, is_dirty: () => false, add_custom_button: (label, press) => (buttons[label] = press) };
	const services = {
		user: () => ({ name: "a@example.com", roles }),
		call: (options) => calls.push(options),
		alert() {},
		msgprint() {},
		choose: () => Promise.resolve({ category: "1169", reason: "", note: "", none_fits: 0 }),
		prompt: (field, done) => done({ note: "Look under Hammers" }),
	};
	return { frm, services, buttons, calls };
}

test("on the product form an Editor chooses, and only a Manager decides on a broad one", async () => {
	const broad = { google_category: "1167", google_category_state: "Proposed", google_category_fit: "Broader" };
	const editor = form(broad, ["PIM Editor"]);
	forms.mountForm(editor.frm, editor.services);
	forms.mountChooser(editor.frm, editor.services);
	assert.deepEqual(Object.keys(editor.buttons), [forms.chooseLabel]);
	editor.buttons[forms.chooseLabel]();
	await Promise.resolve();
	assert.deepEqual(editor.calls[0].args, { product: "P1", category: "1169", reason: "", note: "", none_fits: 0 });

	const manager = form(broad, ["PIM Manager"]);
	forms.mountForm(manager.frm, manager.services);
	forms.mountChooser(manager.frm, manager.services);
	assert.deepEqual(Object.keys(manager.buttons), [forms.confirmLabel, forms.sendBackLabel, forms.chooseLabel]);
	manager.buttons[forms.sendBackLabel]();
	assert.equal(manager.calls[0].args.note, "Look under Hammers");

	const reviewer = form(broad, ["PIM Reviewer"]);
	assert.equal(forms.mountChooser(reviewer.frm, reviewer.services), false);
	const approved = form(Object.assign({}, broad, { editorial_state: "Approved" }), ["PIM Editor"]);
	assert.equal(forms.mountChooser(approved.frm, approved.services), false);
});

const shown = { path: "Hardware > Tools", path_fr: "", mark: { label: "Broad, waiting for a Manager", tone: "orange" }, reason: "R", note: "N", sent_back: false, waiting: true, can_choose: true, can_confirm: false, can_decide: false };

test("the simple page says what stands there and shows only what the person may do", () => {
	const editor = home.googleHtml({ google: shown });
	assert.match(editor, /You can carry on with the product/);
	assert.match(editor, /google-choose/);
	assert.ok(!editor.includes("google-confirm"));
	assert.match(home.googleHtml({ google: Object.assign({}, shown, { can_decide: true }) }), /google-back/);
	const reader = home.googleHtml({ google: Object.assign({}, shown, { can_choose: false }) });
	assert.ok(!reader.includes("<button"));
	assert.equal(home.googleHtml({}), "");
});

test("the Manager's list has the reason, the three answers and what else is worth a look", () => {
	const row = { name: "P1", product_name: "Palm <nut>", path: "Hardware > Tools", reason: "R", note: "N", by: "Ama", confirmed_by: "", alone: false };
	const html = home.googleListHtml({ waiting: [row], look: [{ title: "Broad and confirmed", rows: [Object.assign({}, row, { alone: true })] }] });
	["google-confirm", "google-choose", "google-back"].forEach((act) => assert.ok(html.includes(act), act));
	assert.match(html, /R: N/);
	assert.match(html, /Nobody else has looked/);
	assert.ok(!html.includes("<nut>"));
	assert.match(home.googleListHtml({ waiting: [], look: [] }), /Nothing is waiting/);
});
