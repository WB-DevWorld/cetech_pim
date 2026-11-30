// Write-ups by AI: the Write-up menu on a product, the proposal page, Write proposals in the
// product list, and the settings page. Nothing is said to be done before the server answers.

const test = require("node:test");
const assert = require("node:assert/strict");

global.frappe = { ui: { form: { on() {} } } };
global.__ = function (text) {
	return text;
};

const writeup = require("../../public/js/pim_ai_writeup.js");
const list = require("../../public/js/pim_ai_writeup_list.js");
const proposal = require("../../pim/doctype/pim_ai_proposal/pim_ai_proposal.js");
const aiSettings = require("../../pim/doctype/pim_ai_settings/pim_ai_settings.js");

function form(doc, flags = {}) {
	const buttons = [];
	return {
		doc,
		buttons,
		fields_dict: flags.fields || {},
		is_new: () => !!flags.isNew,
		add_custom_button(label, handler, group) {
			buttons.push({ label, handler, group });
		},
		disable_save() {
			this.saveDisabled = true;
		},
		set_value(field, value) {
			this.doc[field] = value;
		},
		reload_doc() {},
	};
}

function services(options = {}) {
	const log = { calls: [], alerts: [], messages: [], confirms: [], dialogs: [], routes: [], listeners: [] };
	return {
		log,
		roles: () => options.roles || ["PIM Editor"],
		call(callOptions) {
			log.calls.push(callOptions);
			if (options.answer && callOptions.callback) callOptions.callback({ message: options.answer(callOptions) });
		},
		alert: (message) => log.alerts.push(message),
		message: (message) => log.messages.push(message),
		msgprint: (message) => log.messages.push(message),
		confirm(message, yes) {
			log.confirms.push(message);
			if (options.confirm !== false) yes();
		},
		dialog(definition) {
			const dialog = { definition, show() {}, hide() {}, fields_dict: {} };
			log.dialogs.push(dialog);
			return dialog;
		},
		prompt: (fields) => log.dialogs.push({ definition: { fields } }),
		route: (...args) => log.routes.push(args),
		listen: (event, handler) => log.listeners.push({ event, handler }),
	};
}

test("an Editor gets the four entries of the Write-up menu", () => {
	const frm = form({ name: "PIM-PM-00001" });
	const desk = services();
	assert.equal(writeup.mount(frm, desk), true);
	assert.deepEqual(
		frm.buttons.map((button) => button.label),
		["Evidence", "Write a proposal", "Proposals", "Cleaned copies of the pictures"]
	);
	assert.ok(frm.buttons.every((button) => button.group === "Write-up"));
	frm.buttons[2].handler();
	assert.deepEqual(desk.log.routes[0], ["List", "PIM AI Proposal", { product_model: "PIM-PM-00001" }]);
});

test("a Reviewer is not offered Write a proposal, and a new product gets no menu", () => {
	const frm = form({ name: "PIM-PM-00001" });
	writeup.mount(frm, services({ roles: ["PIM Reviewer"] }));
	assert.ok(!frm.buttons.some((button) => button.label === "Write a proposal"));
	const fresh = form({ name: "new-pim-product-model-1" }, { isNew: true });
	assert.equal(writeup.mount(fresh, services()), false);
	assert.equal(fresh.buttons.length, 0);
});

test("Write a proposal counts what is ticked in words that agree, and starts only after the yes", () => {
	assert.equal(writeup.pieces(1), "1 piece of evidence");
	assert.equal(writeup.pieces(3), "3 pieces of evidence");
	const frm = form({ name: "PIM-PM-00001" });
	const desk = services({
		answer: (call) =>
			call.method.endsWith("product_evidence") ? { evidence: [], chosen: 2 } : { run: "PIM-AIR-00001", products: 1 },
	});
	writeup.writeProposal(frm, desk);
	assert.match(desk.log.confirms[0], /2 pieces of evidence/);
	assert.equal(desk.log.calls[1].method, "cetech_pim.services.ai.proposals.start_write_up");
	assert.match(desk.log.alerts[0], /has started/);
});

test("with nothing ticked, no run is started and the Editor is told what to do", () => {
	const desk = services({ answer: () => ({ evidence: [], chosen: 0 }) });
	writeup.writeProposal(form({ name: "PIM-PM-00001" }), desk);
	assert.equal(desk.log.calls.length, 1);
	assert.match(desk.log.messages[0], /Write-up > Evidence/);
});

test("nothing is said to have started when the server refuses", () => {
	const desk = services({ answer: () => null });
	writeup.start(form({ name: "PIM-PM-00001" }), desk);
	assert.equal(desk.log.alerts.length, 0);
});

test("the evidence list shows ticks, and a Reviewer's ticks cannot change", () => {
	const rows = [
		{ name: "PIM-EVI-00001", kind: "Shop text", summary: "TOTAL drill 18V", source: "Staging shop", use_in_write_ups: 1 },
		{ name: "PIM-EVI-00002", kind: "Picture", summary: "Drill <main>", source: "", use_in_write_ups: 0, picture_url: "/private/files/d.png" },
	];
	const html = writeup.evidenceHtml({ evidence: rows, can_change: true });
	assert.match(html, /data-evidence="PIM-EVI-00001" checked/);
	assert.doesNotMatch(html, /data-evidence="PIM-EVI-00002" checked/);
	assert.match(html, /Drill &lt;main&gt;/);
	assert.match(writeup.evidenceHtml({ evidence: rows, can_change: false }), /disabled/);
	assert.match(writeup.evidenceHtml({ evidence: [] }), /No evidence yet/);
});

test("cleaned copies are shown beside the originals, with no buttons while the product is locked", () => {
	const copy = { name: "PIM-PCP-00001", kind: "Main picture", original_url: "/o.png", copy_url: "/c.jpg", notes: "The background was not removed." };
	const open = writeup.copiesHtml({ copies: [copy], may_decide: true, lock: "" });
	assert.match(open, /Accept the copy/);
	assert.match(open, /The background was not removed/);
	const locked = writeup.copiesHtml({ copies: [copy], may_decide: true, lock: "This product is at the stage Reviewed" });
	assert.doesNotMatch(locked, /Accept the copy/);
	assert.match(locked, /stage Reviewed/);
});

test("making copies says how many, in words that agree", () => {
	const desk = services({ answer: (call) => (call.method.endsWith("make_picture_copies") ? { made: 1, unreadable: 2 } : { copies: [] }) });
	writeup.makeCopies(form({ name: "PIM-PM-00001" }), desk);
	assert.equal(desk.log.alerts[0], "1 cleaned copy was made. 2 pictures could not be read and have no copy.");
});

const VIEW = {
	proposal: "PIM-AIP-00001",
	product_name: "Total Drill",
	stage: "Enrichment",
	approved_note: "",
	locks: [],
	may_decide: true,
	waiting: 2,
	questions: [{ label: "Weight", question: "What does the drill weigh?" }],
	values: [
		{
			row: "r1",
			label: "Voltage",
			proposed: "18 Volt",
			proposed_value: "18",
			proposed_unit: "Volt",
			current: "",
			takes_unit: true,
			evidence: [{ kind: "Note", summary: "Label: 18 V", source: "Box label" }],
			risk: "Electrical rating",
			decision: "Waiting",
			lock: "",
			may_accept: false,
			may_refuse: true,
		},
		{
			row: "r2",
			label: "Short description (English)",
			proposed: "<b>A drill</b>",
			proposed_value: "<b>A drill</b>",
			current: "Old text",
			is_long: true,
			evidence: [],
			risk: "",
			decision: "Waiting",
			lock: "",
			may_accept: true,
			may_refuse: true,
		},
		{
			row: "r3",
			label: "Colour",
			proposed: "cream",
			current: "",
			evidence: [],
			risk: "",
			decision: "Accepted",
			decided_by: "Amanda",
			final: "cream",
			may_accept: false,
			may_refuse: false,
		},
	],
};

test("the proposal page shows each value, its evidence and its marks, as text", () => {
	const html = proposal.viewHtml(VIEW);
	assert.match(html, /2 values wait for a decision\./);
	assert.match(html, /For a specialist: Electrical rating/);
	assert.match(html, /Label: 18 V \(Box label\)/);
	assert.match(html, /&lt;b&gt;A drill&lt;\/b&gt;/);
	assert.doesNotMatch(html, /<b>A drill<\/b>/);
	assert.match(html, /Accepted by Amanda/);
	assert.match(html, /What does the drill weigh\?/);
	// An Editor may refuse the value for a specialist but not accept it.
	assert.doesNotMatch(html, /data-row="r1" data-decision="accept"/);
	assert.match(html, /data-row="r1" data-decision="refuse"/);
	assert.match(html, /data-row="r2" data-decision="accept"/);
	assert.doesNotMatch(html, /data-row="r3" data-decision/);
	assert.equal(proposal.waitingLine(1), "1 value waits for a decision.");
	assert.equal(proposal.waitingLine(0), "Every value has been decided.");
});

test("a Reviewer reads the proposal and is told who decides", () => {
	const html = proposal.viewHtml({ ...VIEW, may_decide: false, values: [] });
	assert.match(html, /A PIM Editor or a PIM Manager decides/);
	assert.match(html, /No value could be proposed/);
});

test("Accept sends at once; a value for a specialist asks for a note first; Refuse asks first", () => {
	const frm = form({ name: "PIM-AIP-00001" });
	const desk = services({ answer: () => VIEW });
	assert.equal(proposal.act(frm, desk, VIEW.values[1], "accept"), "sent");
	assert.equal(desk.log.calls[0].args.decision, "accept");
	assert.match(desk.log.alerts[0], /put on the product/);
	const dialog = proposal.act(frm, desk, { ...VIEW.values[0], may_accept: true }, "accept");
	const note = dialog.definition.fields.find((field) => field.fieldname === "note");
	assert.equal(note.reqd, 1);
	const change = proposal.act(frm, desk, VIEW.values[0], "change");
	assert.ok(change.definition.fields.some((field) => field.fieldname === "unit" && field.options === "UOM"));
	assert.equal(proposal.act(frm, desk, VIEW.values[1], "refuse"), "confirm");
	assert.match(desk.log.confirms[0], /Refuse Short description/);
});

test("the proposal form is not saved by hand", () => {
	const frm = form({ name: "PIM-AIP-00001" });
	proposal.mount(frm, services());
	assert.equal(frm.saveDisabled, true);
});

test("Write proposals is in the product list's Actions for an Editor, not for a Reviewer", () => {
	const items = [];
	const listview = {
		page: { add_actions_menu_item: (label, handler) => items.push({ label, handler }) },
		get_checked_items: () => ["PIM-PM-00001", "PIM-PM-00002"],
		clear_checked_items() {
			this.cleared = true;
		},
	};
	assert.equal(list.mount(listview, services({ roles: ["PIM Reviewer"] })), false);
	const desk = services({ answer: () => ({ run: "PIM-AIR-00002", products: 1, left_out: [{ product: "PIM-PM-00002", reason: "No evidence is ticked." }] }) });
	assert.equal(list.mount(listview, desk), true);
	assert.equal(items[0].label, "Write proposals");
	items[0].handler();
	assert.match(desk.log.confirms[0], /for 2 products/);
	assert.deepEqual(desk.log.calls[0].args.products, ["PIM-PM-00001", "PIM-PM-00002"]);
	assert.match(desk.log.messages[0].message, /started for 1 product\./);
	assert.match(desk.log.messages[0].message, /1 product was left out:/);
	assert.equal(listview.cleared, true);
});

test("choosing the other provider puts in its suggested model and prices, not over one's own model", () => {
	const frm = form({ provider: "OpenAI", model: "claude-haiku-5-5" });
	assert.equal(aiSettings.applyDefaults(frm), true);
	assert.equal(frm.doc.model, "gpt-6-luna");
	const own = form({ provider: "Anthropic", model: "gpt-5-mini-custom" });
	assert.equal(aiSettings.applyDefaults(own), false);
	assert.equal(own.doc.model, "gpt-5-mini-custom");
});
