// Three display faults the checker found on the live site on a product waiting for review
// (4 and 5 Dec 2026): the remove mark in the side panel's list of attachments showed for a moment
// before it went; the Pictures strip showed twice right after Actions > Submit for Review; the
// cleaned copies window offered "Make cleaned copies" beside the line saying the pictures cannot be
// changed now (W52).

const test = require("node:test");
const assert = require("node:assert/strict");

const registered = {};
global.frappe = {
	ui: {
		form: {
			on(doctype, events) {
				registered[doctype] = Object.assign(registered[doctype] || {}, events);
			},
		},
	},
};
global.__ = function (text) {
	return text;
};

const api = require("../../pim/doctype/pim_product_model/pim_product_model.js");
const writeup = require("../../public/js/pim_ai_writeup.js");

// ---- The remove mark -------------------------------------------------------------------------

// Frappe's list of attachments, as in `form/sidebar/attachments.js`: `refresh` draws the rows and
// asks `can_delete_attachment` for each one.
function attachmentList(mayWrite = true) {
	return {
		drawn: [],
		can_delete_attachment() {
			return mayWrite;
		},
		refresh() {
			this.drawn.push(this.can_delete_attachment());
		},
	};
}

// What `render_form` does every time it draws the page: a new side panel, whose `make_attachments`
// hands a new list to the form and draws it at once, before any `refresh` of the page script runs.
function drawSidePanel(frm, mayWrite = true) {
	frm.attachments = attachmentList(mayWrite);
	frm.attachments.refresh();
	return frm.attachments;
}

function productForm(state) {
	return { doctype: "PIM Product Model", doc: { name: "rld_drill", editorial_state: state } };
}

test("the product form guards its list of attachments from setup, before the page is drawn", () => {
	const events = registered["PIM Product Model"];
	assert.equal(typeof events.setup, "function");
	const frm = productForm("Ready for Review");
	events.setup(frm);
	assert.deepEqual(drawSidePanel(frm).drawn, [false]);
});

test("on a locked product the very first drawing of the list has no remove mark", () => {
	for (const state of ["Ready for Review", "Reviewed", "Approved"]) {
		const frm = productForm(state);
		assert.equal(api.guardAttachments(frm), true);
		const list = drawSidePanel(frm);
		assert.deepEqual(list.drawn, [false], state);
	}
});

test("while the product is open for work the mark is drawn as Frappe decides", () => {
	for (const state of ["", "Draft", "Enrichment"]) {
		const frm = productForm(state);
		api.guardAttachments(frm);
		assert.deepEqual(drawSidePanel(frm).drawn, [true], state);
		const other = productForm(state);
		api.guardAttachments(other);
		assert.deepEqual(drawSidePanel(other, false).drawn, [false], `${state}, no right to change`);
	}
});

test("every new list Frappe makes is guarded, and the mark follows the stage shown now", () => {
	const frm = productForm("Enrichment");
	api.guardAttachments(frm);
	assert.deepEqual(drawSidePanel(frm).drawn, [true]);

	// Submit for Review: Frappe draws the page again with a new side panel and a new list.
	frm.doc = { name: "rld_drill", editorial_state: "Ready for Review" };
	const second = drawSidePanel(frm);
	assert.deepEqual(second.drawn, [false]);
	assert.equal(frm.attachments, second);

	// Request Changes sends it back: the next list offers the mark again.
	frm.doc = { name: "rld_drill", editorial_state: "Enrichment" };
	assert.deepEqual(drawSidePanel(frm).drawn, [true]);
});

test("the guard is put on once, a list there already is guarded too, and the old lock still works", () => {
	const frm = productForm("Ready for Review");
	frm.attachments = attachmentList();
	assert.equal(api.guardAttachments(frm), true);
	assert.equal(api.guardAttachments(frm), false);
	const rule = frm.attachments.can_delete_attachment;
	assert.equal(rule(), false);

	// `lockAttachments` from the page's refresh finds the lock already on and wraps nothing twice.
	assert.equal(api.lockAttachments(frm), true);
	assert.equal(frm.attachments.can_delete_attachment, rule);
	assert.deepEqual(frm.attachments.drawn, [false]);
	frm.doc = { name: "rld_drill", editorial_state: "Enrichment" };
	frm.attachments.refresh();
	assert.deepEqual(frm.attachments.drawn, [false, true]);
});

test("no form, or a form with no list yet, is left alone", () => {
	assert.equal(api.guardAttachments(null), false);
	const frm = productForm("Draft");
	assert.equal(api.guardAttachments(frm), true);
	assert.equal(frm.attachments, undefined);
	frm.attachments = { refresh() {} };
	assert.equal(typeof frm.attachments.refresh, "function");
});

// ---- The Pictures and Documents strips -------------------------------------------------------

function stripServices() {
	const log = { calls: [], sections: [] };
	return {
		log,
		canCreate: () => true,
		call(options) {
			log.calls.push(options);
		},
		section(frm, html, label, key) {
			log.sections.push({ html, label, key });
			return { on() {} };
		},
	};
}

function savedForm(state) {
	return {
		doctype: "PIM Product Model",
		doc: { name: "rld_drill", editorial_state: state },
		is_new: () => false,
		add_custom_button() {},
	};
}

const PICTURES = { pictures: [{ placement: "PM-1", url: "/a.png", kind: "Main picture" }], can_change: false, kinds: [] };
const DOCUMENTS = {
	documents: [{ product_media: "PM-2", url: "/manual.pdf", label: "Manual", kind: "Manual" }],
	can_change: false,
	kinds: [],
};

test("two refreshes in quick succession draw the Pictures strip once, from the newest answer", () => {
	const frm = savedForm("Ready for Review");
	const desk = stripServices();
	api.mountPictures(frm, desk); // the step's own refresh
	api.mountPictures(frm, desk); // the site tells the page the product changed
	assert.equal(desk.log.calls.length, 2);

	// Both answers arrive after the second clearing of the top of the page.
	desk.log.calls[0].callback({ message: PICTURES });
	desk.log.calls[1].callback({ message: PICTURES });
	assert.equal(desk.log.sections.length, 1);
	assert.equal(desk.log.sections[0].key, api.picturesKey);

	// In the other order too: the older answer, arriving last, is not drawn.
	const later = stripServices();
	api.mountPictures(frm, later);
	api.mountPictures(frm, later);
	later.log.calls[1].callback({ message: PICTURES });
	later.log.calls[0].callback({ message: PICTURES });
	assert.equal(later.log.sections.length, 1);
});

test("the Documents strip is drawn once in the same case", () => {
	const frm = savedForm("Ready for Review");
	const desk = stripServices();
	api.mountDocuments(frm, desk);
	api.mountDocuments(frm, desk);
	desk.log.calls[0].callback({ message: DOCUMENTS });
	desk.log.calls[1].callback({ message: DOCUMENTS });
	assert.equal(desk.log.sections.length, 1);
	assert.equal(desk.log.sections[0].key, api.documentsKey);
	assert.notEqual(api.picturesKey, api.documentsKey);
});

// A jQuery-like stand-in for the top of the page: sections carry classes; `find(".x").remove()`
// takes away those with that class.
function dashboard() {
	const sections = [];
	function wrapper(entry) {
		return {
			addClass(name) {
				entry.classes.push(name);
				return this;
			},
		};
	}
	return {
		sections,
		shown: 0,
		parent: {
			find(selector) {
				const name = selector.replace(/^\./, "");
				return {
					remove() {
						for (let index = sections.length - 1; index >= 0; index -= 1) {
							if (sections[index].classes.includes(name)) sections.splice(index, 1);
						}
					},
				};
			},
		},
		add_section(html, label) {
			const entry = { html, label, classes: ["custom"] };
			sections.push(entry);
			return {
				parent: () => wrapper(entry),
			};
		},
		show() {
			this.shown += 1;
		},
	};
}

test("a strip drawn under a key replaces the one drawn before under that key", () => {
	const desk = api.desk({ frappe: global.frappe });
	const frm = { dashboard: dashboard() };
	desk.section(frm, "<p>first</p>", "Pictures", api.picturesKey);
	desk.section(frm, "<p>docs</p>", "Documents", api.documentsKey);
	desk.section(frm, "<p>second</p>", "Pictures", api.picturesKey);
	const labels = frm.dashboard.sections.map((entry) => `${entry.label}: ${entry.html}`);
	assert.deepEqual(labels, ["Documents: <p>docs</p>", "Pictures: <p>second</p>"]);
	// Frappe's own class stays, so its clearing at each refresh and the open or closed state still work.
	assert.ok(frm.dashboard.sections.every((entry) => entry.classes[0] === "custom"));

	// Without a key nothing is taken away, as before.
	desk.section(frm, "<p>other</p>", "Other");
	assert.equal(frm.dashboard.sections.length, 3);
});

// ---- The cleaned copies window (W52) ---------------------------------------------------------

const LOCK =
	"This product is at the stage Ready for Review, so its pictures, documents and videos cannot be changed now. They can be changed while the product is in Draft or Enrichment: ask a PIM Reviewer to send it back with Actions > Request Changes.";

function windowServices() {
	const log = { dialogs: [] };
	return {
		log,
		dialog(definition) {
			const html = [];
			const dialog = {
				definition,
				html,
				show() {},
				hide() {},
				fields_dict: { copies: { $wrapper: { html: (value) => html.push(value), on() {} } } },
			};
			log.dialogs.push(dialog);
			return dialog;
		},
		call() {},
	};
}

test("while the product is locked the window says only why, and offers no Make cleaned copies", () => {
	const html = writeup.copiesHtml({ copies: [], may_decide: true, lock: LOCK });
	assert.match(html, /ask a PIM Reviewer to send it back/);
	assert.doesNotMatch(html, /Make cleaned copies/);
	assert.doesNotMatch(html, /No cleaned copy is waiting/);

	const desk = windowServices();
	writeup.showCopies({ doc: { name: "rld_drill" } }, desk, { copies: [], may_decide: true, lock: LOCK });
	const dialog = desk.log.dialogs[0];
	assert.equal(dialog.definition.primary_action_label, undefined);
	assert.equal(dialog.definition.primary_action, undefined);
	assert.match(dialog.html[0], /ask a PIM Reviewer/);
});

test("in Draft or Enrichment the window still offers Make cleaned copies", () => {
	const html = writeup.copiesHtml({ copies: [], may_decide: true, lock: "" });
	assert.match(html, /No cleaned copy is waiting\. Make cleaned copies sets each picture/);

	const desk = windowServices();
	writeup.showCopies({ doc: { name: "rld_drill" } }, desk, { copies: [], may_decide: true, lock: "" });
	assert.equal(desk.log.dialogs[0].definition.primary_action_label, "Make cleaned copies");
	assert.equal(typeof desk.log.dialogs[0].definition.primary_action, "function");
});

test("a copy made before the lock is still shown while locked, with no button", () => {
	const copy = { name: "PIM-PCP-00001", kind: "Main picture", original_url: "/o.png", copy_url: "/c.jpg", notes: "The background was not removed." };
	const html = writeup.copiesHtml({ copies: [copy], may_decide: true, lock: LOCK });
	assert.match(html, /The background was not removed/);
	assert.doesNotMatch(html, /Accept the copy/);
	const desk = windowServices();
	writeup.showCopies({ doc: { name: "rld_drill" } }, desk, { copies: [copy], may_decide: true, lock: LOCK });
	assert.equal(desk.log.dialogs[0].definition.primary_action_label, undefined);
});
