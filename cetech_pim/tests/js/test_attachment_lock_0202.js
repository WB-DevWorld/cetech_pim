// 0.20.2: the remove mark in the side panel's list of attachments follows the product's lock.
// Seen on the live site by the checker on 4 Dec 2026: after the product was sent for review, the
// list still offered the mark on its picture file, although the Pictures menu was gone.

const test = require("node:test");
const assert = require("node:assert/strict");

global.frappe = { ui: { form: { on() {} } } };
global.__ = function (text) {
	return text;
};

const api = require("../../pim/doctype/pim_product_model/pim_product_model.js");

// Frappe's own rule, as in `form/sidebar/attachments.js`: whoever may change the record.
function sidebar(mayWrite) {
	return {
		refreshed: 0,
		can_delete_attachment() {
			return mayWrite;
		},
		refresh() {
			this.refreshed += 1;
			this.offered = this.can_delete_attachment();
		},
	};
}

function form(state, mayWrite = true) {
	return {
		doctype: "PIM Product Model",
		doc: { name: "lock_drill", editorial_state: state },
		attachments: sidebar(mayWrite),
	};
}

test("the remove mark is kept while the product is open for work", () => {
	for (const state of ["", "Draft", "Enrichment"]) {
		const frm = form(state);
		assert.equal(api.lockAttachments(frm), true);
		assert.equal(frm.attachments.offered, true, state);
		assert.equal(frm.attachments.can_delete_attachment(), true, state);
	}
});

test("the remove mark is gone once the product is sent for review, reviewed or approved", () => {
	for (const state of ["Ready for Review", "Reviewed", "Approved"]) {
		const frm = form(state);
		api.lockAttachments(frm);
		assert.equal(frm.attachments.offered, false, state);
		assert.equal(frm.attachments.can_delete_attachment(), false, state);
	}
});

test("someone Frappe does not let change the record gets no mark in Draft either", () => {
	const frm = form("Draft", false);
	api.lockAttachments(frm);
	assert.equal(frm.attachments.offered, false);
});

test("the mark follows the stage the form shows now, and the rule is wrapped only once", () => {
	const frm = form("Enrichment");
	api.lockAttachments(frm);
	const wrapped = frm.attachments.can_delete_attachment;
	assert.equal(frm.attachments.offered, true);

	// Submit for Review reloads the same form with the new stage, and its refresh runs again.
	frm.doc = { name: "lock_drill", editorial_state: "Ready for Review" };
	api.lockAttachments(frm);
	assert.equal(frm.attachments.can_delete_attachment, wrapped);
	assert.equal(frm.attachments.offered, false);
	assert.equal(frm.attachments.refreshed, 2);

	// Request Changes sends it back: the mark returns.
	frm.doc = { name: "lock_drill", editorial_state: "Enrichment" };
	api.lockAttachments(frm);
	assert.equal(frm.attachments.offered, true);
});

test("a form whose side panel is not drawn yet is left alone", () => {
	assert.equal(api.lockAttachments({ doc: { editorial_state: "Draft" } }), false);
	assert.equal(api.lockAttachments(null), false);
});
