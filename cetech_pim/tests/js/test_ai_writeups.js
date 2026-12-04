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
	const log = { calls: [], alerts: [], notices: [], messages: [], confirms: [], dialogs: [], routes: [], listeners: [] };
	return {
		log,
		roles: () => options.roles || ["PIM Editor"],
		call(callOptions) {
			log.calls.push(callOptions);
			if (options.answer && callOptions.callback) callOptions.callback({ message: options.answer(callOptions) });
		},
		alert: (message) => log.alerts.push(message),
		notice: (message) => log.notices.push(message),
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
			call.method.endsWith("write_up_state") ? { switched_on: true, chosen: 2 } : { run: "PIM-AIR-00001", products: 1 },
	});
	writeup.writeProposal(frm, desk);
	assert.equal(desk.log.calls[0].method, "cetech_pim.services.ai.proposals.write_up_state");
	assert.match(desk.log.confirms[0], /2 pieces of evidence\? The AI provider reads them /);
	assert.match(desk.log.confirms[0], /This costs money, within the limits in AI Settings\./);
	assert.equal(desk.log.calls[1].method, "cetech_pim.services.ai.proposals.start_write_up");
	assert.match(desk.log.alerts[0], /has started/);
});

test("with nothing ticked, no run is started and the Editor is told what to do", () => {
	const desk = services({ answer: () => ({ switched_on: true, chosen: 0 }) });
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

test("an empty evidence window tells only a login that may add evidence to add it (W48)", () => {
	const editor = writeup.evidenceHtml({ evidence: [], can_change: true });
	assert.match(editor, /No evidence yet\. Add the product&#39;s pictures and documents, or a note/);
	for (const answer of [{ evidence: [], can_change: false }, { evidence: [] }]) {
		const reviewer = writeup.evidenceHtml(answer);
		assert.match(reviewer, /No evidence yet\. A PIM Editor or Manager adds the product&#39;s pictures and documents, or a note/);
		assert.doesNotMatch(reviewer, /No evidence yet\. Add /);
	}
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
	assert.match(html, /Label: 18 V<div class="text-muted small">Where it came from: Box label<\/div>/);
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
	const desk = services({
		answer: (call) =>
			call.method.endsWith("write_up_state")
				? { switched_on: true, message: "" }
				: { run: "PIM-AIR-00002", products: 1, left_out: [{ product: "PIM-PM-00002", reason: "No evidence is ticked." }] },
	});
	assert.equal(list.mount(listview, desk), true);
	assert.equal(items[0].label, "Write proposals");
	items[0].handler();
	assert.match(desk.log.confirms[0], /for 2 products/);
	assert.match(desk.log.confirms[0], /This costs money, within the limits in AI Settings\. Nothing on a product changes/);
	assert.deepEqual(desk.log.calls[1].args.products, ["PIM-PM-00001", "PIM-PM-00002"]);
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

// ---- The checker's look of 30 Nov 2026 (faults 2, 3, 5, 6; W33, W36 to W38, W42, W43, W45)

test("a long description is shown formatted from the server's cleaned HTML; other text stays text", () => {
	const html = proposal.viewHtml({
		...VIEW,
		values: [
			{
				row: "r9",
				label: "Long description (English)",
				rich: true,
				proposed: "<p>Leather boots.</p><ul><li><strong>Material:</strong> leather</li></ul>",
				proposed_html: "<p>Leather boots.</p><ul><li><strong>Material:</strong> leather</li></ul>",
				current: "",
				current_html: "",
				evidence: [],
				risk: "",
				decision: "Waiting",
				lock: "",
				may_accept: true,
				may_refuse: true,
			},
			VIEW.values[1],
		],
	});
	assert.match(
		html,
		/<div class="pim-rich-text"><p>Leather boots\.<\/p><ul><li><strong>Material:<\/strong> leather<\/li><\/ul><\/div>/
	);
	assert.doesNotMatch(html, /&lt;p&gt;Leather/);
	// The short description is plain: what tags it holds are shown as text, never run.
	assert.match(html, /&lt;b&gt;A drill&lt;\/b&gt;/);
});

test("Change opens a text editor for a long description and a plain box for the rest", () => {
	const frm = form({ name: "PIM-AIP-00001" });
	const desk = services();
	const rich = proposal.act(frm, desk, { ...VIEW.values[1], label: "Long description (English)", rich: true }, "change");
	assert.equal(rich.definition.fields[0].fieldtype, "Text Editor");
	const plain = proposal.act(frm, desk, VIEW.values[1], "change");
	assert.equal(plain.definition.fields[0].fieldtype, "Small Text");
	const title = proposal.act(frm, desk, { ...VIEW.values[1], is_long: false }, "change");
	assert.equal(title.definition.fields[0].fieldtype, "Data");
});

test("the Change window keeps the typed text until the server has accepted it", () => {
	const frm = form({ name: "PIM-AIP-00001", status: "Waiting for decisions" });
	let refuse = true;
	const desk = services();
	desk.call = (options) => {
		desk.log.calls.push(options);
		if (refuse) {
			if (options.error) options.error();
		} else {
			options.callback({ message: { ...VIEW, status: "Waiting for decisions" } });
		}
		if (options.always) options.always();
	};
	const dialog = proposal.act(frm, desk, VIEW.values[1], "change");
	let hidden = 0;
	dialog.hide = () => {
		hidden += 1;
	};
	// Refused (for example: the text names a rating): the window stays open with the text.
	dialog.definition.primary_action({ value: "A cordless drill, 18 V." });
	assert.equal(hidden, 0);
	assert.equal(desk.log.alerts.length, 0);
	assert.equal(desk.log.calls[0].args.value, "A cordless drill, 18 V.");
	// Accepted: the window closes and the page says so.
	refuse = false;
	dialog.definition.primary_action({ value: "A cordless drill." });
	assert.equal(hidden, 1);
	assert.match(desk.log.alerts[0], /put on the product/);
});

test("when the last value is decided, the form is loaded again so its status reads All decided", () => {
	const frm = form({ name: "PIM-AIP-00001", status: "Waiting for decisions" });
	let reloads = 0;
	frm.reload_doc = () => {
		reloads += 1;
	};
	const answered = { ...VIEW, waiting: 1, status: "Waiting for decisions" };
	proposal.send(frm, services({ answer: () => answered }), VIEW.values[1], "refuse");
	assert.equal(reloads, 0);
	const last = { ...VIEW, waiting: 0, status: "All decided" };
	proposal.send(frm, services({ answer: () => last }), VIEW.values[1], "refuse");
	assert.equal(reloads, 1);
});

test("a decided value drops the line on who may accept it, and a refusal is grey, not green", () => {
	const accepted = proposal.valueHtml({ ...VIEW.values[0], decision: "Accepted", decided_by: "Jeremy", final: "18 Volt" });
	assert.doesNotMatch(accepted, /A PIM Manager accepts this value/);
	assert.match(accepted, /For a specialist: Electrical rating/);
	assert.match(accepted, /alert alert-success/);
	const refused = proposal.valueHtml({ ...VIEW.values[1], decision: "Refused", decided_by: "Amanda" });
	assert.match(refused, /alert alert-secondary/);
	assert.doesNotMatch(refused, /alert-success/);
	assert.match(refused, /Refused by Amanda\. Nothing was put on the product\./);
	const waiting = proposal.valueHtml(VIEW.values[0]);
	assert.match(waiting, /A PIM Manager accepts this value, with a note\. An Editor may refuse it\./);
});

const OFF =
	"Write-ups by AI are switched off. A PIM Manager switches them on in AI Settings (Write-ups by AI > AI Settings), once the key and the limits are filled in.";

test("while write-ups are switched off, Write a proposal says so instead of asking", () => {
	const desk = services({ answer: () => ({ switched_on: false, message: OFF, chosen: 2 }) });
	writeup.writeProposal(form({ name: "PIM-PM-00001" }), desk);
	assert.equal(desk.log.confirms.length, 0);
	assert.equal(desk.log.calls.length, 1);
	// Shown as HTML, so the menu's ">" is written as &gt; and reads as > on screen.
	assert.equal(desk.log.messages[0], OFF.replace(">", "&gt;"));
});

test("Write a proposal from one piece of evidence says it, not them", () => {
	const desk = services({
		answer: (call) => (call.method.endsWith("write_up_state") ? { switched_on: true, chosen: 1 } : { run: "PIM-AIR-00003" }),
	});
	writeup.writeProposal(form({ name: "PIM-PM-00001" }), desk);
	assert.match(desk.log.confirms[0], /from 1 piece of evidence\? The AI provider reads it and proposes values/);
	assert.match(desk.log.confirms[0], /This costs money, within the limits in AI Settings\./);
});

test("while write-ups are switched off, Write proposals in the list says so instead of asking", () => {
	const items = [];
	const listview = {
		page: { add_actions_menu_item: (label, handler) => items.push({ label, handler }) },
		get_checked_items: () => ["PIM-PM-00001"],
	};
	const desk = services({ answer: () => ({ switched_on: false, message: OFF }) });
	list.mount(listview, desk);
	items[0].handler();
	assert.equal(desk.log.confirms.length, 0);
	assert.equal(desk.log.calls.length, 1);
	assert.match(desk.log.messages[0].message, /switched off\. A PIM Manager switches them on/);
});

function answering(method, result) {
	return services({ answer: (call) => (call.method.endsWith(method) ? result : { evidence: [], copies: [] }) });
}

test("nothing added or made is not shown as a success, and says why", () => {
	const none = answering("add_product_files", { added: 0, already: 0 });
	writeup.addFiles(form({ name: "PIM-PM-00001" }), none);
	assert.equal(none.log.alerts.length, 0);
	assert.match(none.log.notices[0], /This product has no pictures or documents yet\. Add them with Pictures > Add main picture/);
	const already = answering("add_product_files", { added: 0, already: 2 });
	writeup.addFiles(form({ name: "PIM-PM-00001" }), already);
	assert.match(already.log.notices[0], /already in the evidence/);
	const noPictures = answering("make_picture_copies", { made: 0, already: 0, unreadable: 0 });
	writeup.makeCopies(form({ name: "PIM-PM-00001" }), noPictures);
	assert.equal(noPictures.log.alerts.length, 0);
	assert.equal(
		noPictures.log.notices[0],
		"This product has no pictures yet, so there is nothing to copy. Add one with Pictures > Add main picture."
	);
	const added = answering("add_product_files", { added: 2, already: 0 });
	writeup.addFiles(form({ name: "PIM-PM-00001" }), added);
	assert.equal(added.log.alerts[0], "2 pictures and documents were added as evidence.");
});

test("a Reviewer is not told to untick evidence; an Editor is", () => {
	const rows = [{ name: "PIM-EVI-00001", kind: "Note", summary: "Label", source: "", use_in_write_ups: 1 }];
	const reviewer = writeup.evidenceHtml({ evidence: rows, can_change: false });
	assert.doesNotMatch(reviewer, /Untick a row/);
	assert.match(reviewer, /A PIM Editor or Manager chooses which rows are ticked\./);
	assert.match(writeup.evidenceHtml({ evidence: rows, can_change: true }), /Untick a row to leave it out\./);
});

test("the settings page says Switched on or Switched off, as its box does", () => {
	assert.deepEqual(aiSettings.indicator({ enabled: 0 }), ["Switched off", "gray", "enabled,=,0"]);
	assert.deepEqual(aiSettings.indicator({ enabled: 1 }), ["Switched on", "green", "enabled,=,1"]);
});
