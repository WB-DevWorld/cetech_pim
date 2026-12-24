const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

global.__ = (value) => value;
global.frappe = {
	ui: { form: { on() {} } },
	workflow: { get_document_state_roles() { return ["PIM Editor"]; } },
};
const api = require("../../public/js/pim_form_guidance.js");

function form(doc = {}, controls = true) {
	const panels = {};
	const intros = [];
	const fields = controls ? {
		pim_working_guidance: { $wrapper: [] },
		pim_specification_guidance: { $wrapper: [] },
	} : {};
	return {
		doc: Object.assign({ doctype: "PIM Product Model", name: "training_scissors", product_family: "scissors", editorial_state: "Draft", attribute_values: [] }, doc),
		panels, intros, fields,
		get_field(name) { return fields[name]; },
		set_df_property(name, property, value) { if (property === "options") panels[name] = value; },
		set_intro(html, color) { intros.push({ html, color }); },
		set_query() {},
		is_new() { return false; },
		is_dirty() { return false; },
		set_value() { throw Error("guidance cannot write answers"); },
		save() { throw Error("guidance cannot save"); },
		add_child() { throw Error("guidance cannot create specification rows"); },
	};
}

function review(overrides = {}) {
	return Object.assign({
		state: "Draft", actions: ["Begin Enrichment"], approval_current: null,
		lines: [
			"Lifecycle Draft and editorial Draft describe different fields.",
			"Saving stores this working copy; it does not approve or publish it.",
			"Your actions in Draft: Begin Enrichment.",
			"Approve is not your action from Draft.",
			"Request Changes is not your action from Draft.",
		],
	}, overrides);
}

function services(response = review(), spec = { missing: [], assessed: true }) {
	return { call(options) {
		if (options.method.endsWith("read_specification_guidance")) options.callback({ message: spec });
		else options.callback({ message: response });
	} };
}

function visibleLead(html) { return html.split("<details")[0]; }

test("normal metadata uses compact HTML fields and never replaces native introductions", () => {
	const frm = form();
	frm.read_only = true;
	const before = JSON.stringify(frm.doc);
	api.attachProduct(frm, services());
	assert.equal(frm.intros.length, 0);
	const top = frm.panels[api.workingField];
	assert.match(visibleLead(top), /Next step: Actions → Begin Enrichment/);
	assert.match(visibleLead(top), /At this stage the record can be changed by: PIM Editor\./);
	assert.doesNotMatch(top, /Ask a PIM Manager to check which role/);
	assert.doesNotMatch(visibleLead(top), /Approve is not your action|Request Changes is not your action|No required family/);
	assert.match(top, /<details[^>]*data-pim-help="review">/);
	assert.doesNotMatch(top, /<details[^>]*\sopen(?:[\s>])/);
	assert.match(top, /Approve is not your action/);
	assert.match(frm.panels[api.specificationField], /No required family specification/);
	assert.equal(JSON.stringify(frm.doc), before);
});

test("missing specifications appear by the table rather than in the next-step panel", () => {
	const frm = form();
	api.attachProduct(frm, services(review(), {
		missing: [{ attribute: "length", attribute_name: "Overall length", data_type: "Measurement", enabled: 1 }],
		assessed: true, reason: "Zero and false are real answers, not blank placeholders.",
	}));
	assert.doesNotMatch(frm.panels[api.workingField], /Overall length|placeholder/);
	assert.match(frm.panels[api.specificationField], /Overall length/);
	assert.match(frm.panels[api.specificationField], /<details[^>]*data-pim-help="specifications">/);
	assert.match(frm.panels[api.specificationField], /Zero and false/);
});

test("someone with no step at this stage is told whose turn it is, and no action is invented", () => {
	const frm = form();
	api.attachProduct(frm, services(review({ actions: [] })));
	const lead = visibleLead(frm.panels[api.workingField]);
	assert.match(lead, /This record is still a draft\. A PIM Editor starts the work on it with Begin Enrichment\./);
	assert.match(lead, /Nothing is needed from you at this stage\./);
	assert.doesNotMatch(lead, /Actions → Begin/);
	// Nothing is wrong with the person's login, so nobody is sent to have it checked.
	assert.doesNotMatch(frm.panels[api.workingField], /Check your PIM role|No review action is available|Ask a PIM Manager to check/);
});

test("each stage names who it is waiting for", () => {
	const expected = {
		"Enrichment": /A PIM Editor is working on this record and sends it for review when it is ready\./,
		"Ready for Review": /This record is waiting for a PIM Reviewer\./,
		"Reviewed": /This record is waiting for a PIM Manager to approve it\./,
		"Approved": /This record is approved\. Nothing is needed from you\./,
		"Some Later Stage": /Nothing is needed from you at this stage of this record\./,
	};
	for (const [state, sentence] of Object.entries(expected)) {
		const frm = form({ editorial_state: state });
		api.attachProduct(frm, services(review({ state, actions: [] })));
		assert.match(visibleLead(frm.panels[api.workingField]), sentence, state);
	}
	// A listing has the same stages and reads the same way.
	const listing = form({ doctype: "PIM Listing", name: "PIM-LIST-00001", editorial_state: "Ready for Review" });
	api.attachListing(listing, services(review({ state: "Ready for Review", actions: [] })));
	assert.match(visibleLead(listing.panels[api.workingField]), /waiting for a PIM Reviewer/);
});

test("a form closed at this stage says who it is open to, or that it is closed", () => {
	const open = form();
	open.read_only = true;
	api.attachProduct(open, services(review({ actions: [] })));
	assert.match(open.panels[api.workingField], /At this stage the record can be changed by: PIM Editor\./);
	const before = global.frappe.workflow.get_document_state_roles;
	global.frappe.workflow.get_document_state_roles = () => [];
	try {
		const closed = form();
		closed.read_only = true;
		api.attachProduct(closed, services(review({ actions: [] })));
		assert.match(closed.panels[api.workingField], /This record cannot be changed at this stage\./);
	} finally {
		global.frappe.workflow.get_document_state_roles = before;
	}
});

test("new and dirty copies ask for save without claiming a current approval", () => {
	for (const state of ["new", "dirty"]) {
		const frm = form({ editorial_state: "Approved" });
		frm.is_new = () => state === "new";
		frm.is_dirty = () => state === "dirty";
		api.attachProduct(frm, services(review({ state: "Approved", actions: ["Reopen"], approval_current: false })));
		assert.match(visibleLead(frm.panels[api.workingField]), /Save/);
		assert.doesNotMatch(visibleLead(frm.panels[api.workingField]), /Next step: Actions|approval is no longer current/);
	}
});

test("stale approval remains visible without expanding reference text", () => {
	const frm = form({ editorial_state: "Approved" });
	api.attachProduct(frm, services(review({ state: "Approved", actions: ["Reopen"], approval_current: false })));
	assert.match(
		visibleLead(frm.panels[api.workingField]),
		/This product was approved, then changed\. A PIM Manager reopens it with Actions → Reopen/
	);
});

test("failed and partial specification reads never announce completed requirements", () => {
	const frm = form();
	api.attachProduct(frm, { call(options) { options.error(); } });
	assert.match(frm.panels[api.specificationField], /could not be loaded/);
	assert.doesNotMatch(frm.panels[api.specificationField], /No required family/);
	api.attachProduct(frm, services(review(), { missing: [], assessed: false }));
	assert.match(frm.panels[api.specificationField], /could not be read/);
	assert.doesNotMatch(frm.panels[api.specificationField], /No required family/);
});

test("server text is escaped in compact summaries and expanded help", () => {
	const frm = form();
	api.attachProduct(frm, services(review({
		actions: ['<img src=x onerror="alert(1)">'], lines: ["<script>bad()</script>"],
	}), { missing: [{ attribute: "x", attribute_name: "<svg onload=bad()>", data_type: "Text", enabled: 1 }] }));
	const combined = Object.values(frm.panels).join("");
	assert.doesNotMatch(combined, /<img|<script|<svg/);
	assert.match(combined, /&lt;img/);
	assert.match(combined, /&lt;script/);
	assert.match(combined, /&lt;svg/);
});

test("a dirty listing is not reassessed from the saved database row", () => {
	const frm = form({ doctype: "PIM Listing", name: "PIM-LIST-00001", editorial_state: "Approved" });
	frm.is_dirty = () => true;
	const calls = [];
	api.attachListing(frm, { call(options) { calls.push(options.method); options.callback({ message: review() }); } });
	assert.deepEqual(calls, ["cetech_pim.services.form_guidance.read_review_guidance"]);
	assert.match(visibleLead(frm.panels[api.workingField]), /Save your changes/);
	assert.doesNotMatch(frm.panels[api.workingField], /When it was last saved, this listing was/);
});

test("listing preparation blockers are visible while detailed explanations stay expandable", () => {
	const frm = form({ doctype: "PIM Listing", name: "PIM-LIST-00001", editorial_state: "Approved" });
	api.attachListing(frm, { call(options) {
		options.callback({ message: options.method.endsWith("read_review_guidance") ? review({ actions: ["Reopen"] }) : {
			lines: ["The product approval is missing or stale."],
			facts: { listing_readiness: "Ready", eligible: false },
		} });
	} });
	const html = frm.panels[api.workingField];
	assert.match(html, /When it was last saved, this listing was: Ready/);
	assert.match(html, /It cannot be prepared for the shop yet/);
	assert.match(html, /data-pim-help="listing-checks"/);
	assert.equal(frm.intros.length, 0);
});

test("a listing that is not ready says why, without anything to unfold", () => {
	const frm = form({ doctype: "PIM Listing", name: "PIM-LIST-00001", editorial_state: "Draft" });
	api.attachListing(frm, { call(options) {
		options.callback({ message: options.method.endsWith("read_review_guidance") ? review() : {
			lines: ["Details."],
			facts: { listing_readiness: "Not Ready", eligible: false, not_ready_because: ["<b>Short Description</b> is missing for en-GH."] },
		} });
	} });
	const open = frm.panels[api.workingField].replace(/<details[\s\S]*?<\/details>/g, "");
	assert.match(open, /Not ready yet, because:/);
	assert.match(open, /<li>&lt;b&gt;Short Description&lt;\/b&gt; is missing for en-GH\.<\/li>/);
});

test("late listing data is ignored after the current form changes", () => {
	const frm = form({ doctype: "PIM Listing", name: "PIM-LIST-00001" });
	const calls = [];
	api.attachListing(frm, { call(options) { calls.push(options); } });
	frm.doc.name = "PIM-LIST-00002";
	calls[0].callback({ message: review() });
	assert.equal(calls.length, 1);
	assert.doesNotMatch(frm.panels[api.workingField], /Actions → Begin/);
});

test("earlier metadata still receives a compact fallback with accessible specification help", () => {
	const frm = form({}, false);
	api.attachProduct(frm, services());
	const last = frm.intros.at(-1);
	assert.equal(last.color, "white");
	assert.match(last.html, /data-pim-help="legacy-specifications"/);
	assert.match(last.html, /No required family specification/);
	assert.doesNotMatch(visibleLead(last.html), /No required family specification/);
});

function disclosureForm() {
	const frm = form();
	const ownerDocument = { activeElement: null };
	let details = [];
	const wrapper = {
		ownerDocument,
		querySelectorAll() { return details; },
		querySelector(selector) {
			const key = selector.match(/data-pim-help="([a-z0-9_-]+)"/)[1];
			return details.find((detail) => detail.key === key)?.firstElementChild;
		},
	};
	frm.fields[api.workingField].$wrapper = [wrapper];
	frm.set_df_property = (name, property, html) => {
		assert.equal(property, "options");
		frm.panels[name] = html;
		details = [...html.matchAll(/<details[^>]*data-pim-help="([a-z0-9_-]+)"([^>]*)>/g)].map((match) => {
			const summary = { focus() { ownerDocument.activeElement = summary; } };
			return {
				key: match[1], open: /\bopen\b/.test(match[2]), firstElementChild: summary,
				getAttribute() { return this.key; },
			};
		});
	};
	frm.details = () => details;
	frm.ownerDocument = ownerDocument;
	return frm;
}

test("refresh preserves an open disclosure and its focused summary on the same record", () => {
	const frm = disclosureForm();
	const first = api.renderReview(review(), frm);
	api.writePanel(frm, api.workingField, first);
	frm.details()[0].open = true;
	frm.details()[0].firstElementChild.focus();
	api.writePanel(frm, api.workingField, first);
	assert.equal(frm.details()[0].open, true);
	assert.equal(frm.ownerDocument.activeElement, frm.details()[0].firstElementChild);
});

test("open help and summary focus are not carried to a different record or family", () => {
	for (const changedField of ["name", "product_family"]) {
		const frm = disclosureForm();
		const originalValue = frm.doc[changedField];
		const html = api.renderReview(review(), frm);
		api.writePanel(frm, api.workingField, html);
		frm.details()[0].open = true;
		frm.details()[0].firstElementChild.focus();
		frm.doc[changedField] = "other";
		api.writePanel(frm, api.workingField, html);
		assert.equal(frm.details()[0].open, false);
		assert.notEqual(frm.ownerDocument.activeElement, frm.details()[0].firstElementChild);
		frm.doc[changedField] = originalValue;
		api.writePanel(frm, api.workingField, html);
		assert.equal(frm.details()[0].open, true);
	}
});

test("schema additions are HTML-only and specification guidance is beside the table", () => {
	const root = path.resolve(__dirname, "..", "..");
	for (const stem of ["pim_product_model", "pim_listing"]) {
		const meta = JSON.parse(fs.readFileSync(path.join(root, "pim", "doctype", stem, stem + ".json"), "utf8"));
		// The first thing on the first tab.
		assert.equal(meta.fields[0].fieldtype, "Tab Break");
		assert.equal(meta.field_order[1], api.workingField);
		assert.equal(meta.fields.find((field) => field.fieldname === api.workingField).fieldtype, "HTML");
		if (stem === "pim_product_model") {
			assert.equal(meta.field_order.indexOf(api.specificationField) + 1, meta.field_order.indexOf("attribute_values"));
			assert.equal(meta.fields.find((field) => field.fieldname === api.specificationField).fieldtype, "HTML");
		}
	}
});

// W23 (checker, 30 Nov 2026): an imported product nobody has worked on says what to check.
test("an imported product tells the person who works on it what to check before review", () => {
	const frm = form();
	api.attachProduct(frm, services(review({ imported: { store: "CETECH staging shop", on: "29-11-2026" } })));
	const lead = visibleLead(frm.panels[api.workingField]);
	assert.match(lead, /Taken in from CETECH staging shop on 29-11-2026\. Its name, text, pictures, specifications and items are as the store wrote them, and nobody has checked them yet\./);
	assert.match(lead, /Before you send it for review, check each of them and correct what is wrong or missing\./);
	assert.match(lead, /What the take-in could not read, and the products it held back, are listed in the store app with the reason, for a PIM Manager to deal with\./);
	// The PIM names no store app screen.
	assert.doesNotMatch(lead, /Intake Exceptions|Commerce Bridge/);
	// Without a store or a date it still reads as a sentence.
	assert.match(api.importedNote({ imported: { store: "", on: "" } }), /Taken in from a store\. Its name/);
	// The store's name is text, not HTML.
	assert.match(api.importedNote({ imported: { store: "<b>Shop</b>", on: "" } }), /Taken in from &lt;b&gt;Shop&lt;\/b&gt;\./);
});

test("a product that is not imported, or a Reviewer's, gets no line about the take-in", () => {
	const frm = form();
	api.attachProduct(frm, services(review({ imported: null })));
	assert.doesNotMatch(frm.panels[api.workingField], /Taken in from/);
	assert.equal(api.importedNote(review()), "");
});

// W27 (checker, 30 Nov 2026): the names a listing leaves in English, on its panel.
function listingForm() {
	const frm = form({ doctype: "PIM Listing", name: "PIM-LIST-00007", editorial_state: "Approved" });
	return frm;
}

const listingFacts = { listing_readiness: "Ready", eligible: true, listing_approval_current: true, product_approval_current: true };

test("a listing in another language names what stays in English, in staff words", () => {
	const frm = listingForm();
	api.paintListing(frm, { lines: [] }, {
		facts: listingFacts,
		lines: [],
		names_in_english: [
			{ kind: "attribute", name: "Example Material" },
			{ kind: "option", name: "L" },
			{ kind: "unit", name: "Litre" },
			{ kind: "offer", name: "1 pair" },
		],
	});
	const lead = visibleLead(frm.panels[api.workingField]);
	assert.match(lead, /These names stay in English in this listing, as none is written in its language: Example Material \(specification\), L \(choice\), Litre \(unit\), 1 pair \(offer\)\./);
	assert.match(lead, /A PIM Manager writes those of specifications, choices and units, and a PIM Editor or Manager those of offers: open it and press Names in other languages\./);
});

test("one name left in English is said in the singular; none, or unknown, says nothing", () => {
	assert.match(
		api.namesInEnglishNote({ names_in_english: [{ kind: "offer", name: "1 pair" }] }),
		/This name stays in English in this listing, as none is written in its language: 1 pair \(offer\)\./
	);
	assert.equal(api.namesInEnglishNote({ names_in_english: [] }), "");
	assert.equal(api.namesInEnglishNote({ names_in_english: null }), "");
	assert.equal(api.namesInEnglishNote({ names_in_english: [{ kind: "product", name: "x" }] }), "");
	const frm = listingForm();
	api.paintListing(frm, { lines: [] }, { facts: listingFacts, lines: [] });
	assert.doesNotMatch(frm.panels[api.workingField], /stay in English|stays in English/);
	assert.match(api.namesInEnglishNote({ names_in_english: [{ kind: "attribute", name: "<i>Size</i>" }] }), /&lt;i&gt;Size&lt;\/i&gt; \(specification\)/);
});
