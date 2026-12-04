// After 0.20.2: the "+" in the side panel's list of attachments follows the product's lock, as the
// remove mark does since 0.20.2. Found after that release: the "+" still took a new file on a
// product waiting for review or approved, although the Pictures and Documents menus were gone.

const test = require("node:test");
const assert = require("node:assert/strict");

global.frappe = { ui: { form: { on() {} } } };
global.__ = function (text) {
	return text;
};

const api = require("../../pim/doctype/pim_product_model/pim_product_model.js");

// Frappe's own list, as in `form/sidebar/attachments.js`: its `refresh` shows the "+" to whoever
// may change the record and has not reached the record type's limit of files.
function sidebar(mayWrite, limitReached = false) {
	const button = {
		shown: null,
		toggle(show) {
			this.shown = !!show;
			return this;
		},
	};
	return {
		button,
		refreshed: 0,
		add_attachment_wrapper: {
			find(selector) {
				assert.equal(selector, ".add-attachment-btn");
				return button;
			},
		},
		can_delete_attachment() {
			return mayWrite;
		},
		refresh() {
			this.refreshed += 1;
			this.add_attachment_wrapper.find(".add-attachment-btn").toggle(!limitReached && mayWrite);
			this.offered = this.can_delete_attachment();
		},
	};
}

function form(state, mayWrite = true, limitReached = false) {
	return {
		doctype: "PIM Product Model",
		doc: { name: "lock_drill", editorial_state: state },
		attachments: sidebar(mayWrite, limitReached),
	};
}

test("the + is kept while the product is open for work", () => {
	for (const state of ["", "Draft", "Enrichment"]) {
		const frm = form(state);
		assert.equal(api.lockAttachments(frm), true);
		assert.equal(frm.attachments.button.shown, true, state);
	}
});

test("the + is gone once the product is sent for review, reviewed or approved", () => {
	for (const state of ["Ready for Review", "Reviewed", "Approved"]) {
		const frm = form(state);
		api.lockAttachments(frm);
		assert.equal(frm.attachments.button.shown, false, state);
		assert.equal(frm.attachments.offered, false, state);
	}
});

test("Frappe's own reasons still hide the + in Draft", () => {
	const noRight = form("Draft", false);
	api.lockAttachments(noRight);
	assert.equal(noRight.attachments.button.shown, false);

	const full = form("Enrichment", true, true);
	api.lockAttachments(full);
	assert.equal(full.attachments.button.shown, false);
});

test("every later refresh of the list keeps the + away, and it returns when the product is sent back", () => {
	const frm = form("Enrichment");
	api.lockAttachments(frm);
	const wrapped = frm.attachments.refresh;
	assert.equal(frm.attachments.button.shown, true);

	// Submit for Review reloads the same form; its refresh runs again and wraps nothing twice.
	frm.doc = { name: "lock_drill", editorial_state: "Ready for Review" };
	api.lockAttachments(frm);
	assert.equal(frm.attachments.refresh, wrapped);
	assert.equal(frm.attachments.button.shown, false);

	// Frappe refreshes the list by itself, after a file is uploaded or the side panel is reloaded.
	frm.attachments.refresh();
	assert.equal(frm.attachments.button.shown, false);
	assert.equal(frm.attachments.refreshed, 3);

	// Request Changes sends it back: the + returns.
	frm.doc = { name: "lock_drill", editorial_state: "Enrichment" };
	api.lockAttachments(frm);
	assert.equal(frm.attachments.button.shown, true);
});

test("a list drawn without its + is left as it is", () => {
	const frm = form("Approved");
	delete frm.attachments.add_attachment_wrapper;
	frm.attachments.refresh = function () {
		this.refreshed += 1;
	};
	assert.equal(api.lockAttachments(frm), true);
	assert.equal(frm.attachments.refreshed, 1);
});
