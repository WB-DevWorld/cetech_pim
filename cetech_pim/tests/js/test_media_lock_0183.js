// 0.18.3: the Pictures and the Documents and videos menus are offered only while the product is
// open for work (Draft or Enrichment), as its fields are. Seen in the second team's pilot on
// 24 Nov 2026: the menus were still offered after the Sika was sent for review.

const test = require("node:test");
const assert = require("node:assert/strict");

global.frappe = { ui: { form: { on() {} } } };
global.__ = function (text) {
	return text;
};

const api = require("../../pim/doctype/pim_product_model/pim_product_model.js");

function form(state) {
	const buttons = [];
	return {
		doctype: "PIM Product Model",
		doc: { name: "lock_drill", editorial_state: state },
		buttons,
		is_new: () => false,
		is_dirty: () => false,
		add_custom_button(label, handler, group) {
			buttons.push({ label, group });
		},
		reload_doc() {},
	};
}

function services(answer) {
	return {
		canCreate: () => true,
		count: () => Promise.resolve(0),
		call(options) {
			options.callback({ message: answer });
		},
		section() {
			return { on() {} };
		},
	};
}

const tick = () => new Promise((resolve) => setImmediate(resolve));
const OPEN = [undefined, "", "Draft", "Enrichment"];
const CLOSED = ["Ready for Review", "Reviewed", "Approved"];

test("the menus are offered while the product is in Draft or Enrichment", async () => {
	for (const state of OPEN) {
		const frm = form(state);
		assert.equal(api.isOpen(frm), true, String(state));
		assert.equal(api.canShow(frm, services({})), true, String(state));
		api.mount(frm, services({}));
		await tick();
		assert.deepEqual(
			frm.buttons.map((button) => button.label),
			["Add more pictures", "Add main picture"],
			String(state)
		);
	}
});

test("no Pictures menu once the product is sent for review, reviewed or approved", async () => {
	for (const state of CLOSED) {
		const frm = form(state);
		assert.equal(api.isOpen(frm), false, state);
		assert.equal(api.canShow(frm, services({})), false, state);
		api.mount(frm, services({}));
		api.mountPictures(
			frm,
			services({ pictures: [], kinds: [{ media_role: "packaging_image", name: "Packaging Image" }] })
		);
		await tick();
		assert.deepEqual(frm.buttons, [], state);
	}
});

test("no Documents and videos menu once the product is sent for review, reviewed or approved", () => {
	for (const state of CLOSED) {
		const frm = form(state);
		api.mountDocuments(
			frm,
			services({
				documents: [],
				kinds: [{ media_role: "datasheet", name: "Datasheet" }],
				can_add_video: true,
				can_change: false,
			})
		);
		assert.deepEqual(frm.buttons, [], state);
	}
	const open = form("Enrichment");
	api.mountDocuments(
		open,
		services({
			documents: [],
			kinds: [{ media_role: "datasheet", name: "Datasheet" }],
			can_add_video: true,
			can_change: true,
		})
	);
	assert.deepEqual(
		open.buttons.map((button) => button.label),
		["Add a document", "Use a document already in the PIM", "Add a video"]
	);
});
