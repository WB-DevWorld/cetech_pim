const test = require("node:test");
const assert = require("node:assert/strict");

const registered = {};
global.frappe = {
	ui: {
		form: {
			on(doctype, events) {
				registered[doctype] = events;
			},
		},
	},
};
global.__ = function (text) {
	return text;
};

const api = require("../../pim/doctype/pim_product_model/pim_product_model.js");

function form(doc, flags = {}) {
	const buttons = [];
	let reloads = 0;
	return {
		doctype: "PIM Product Model",
		doc: doc,
		buttons: buttons,
		get reloads() {
			return reloads;
		},
		is_new: () => !!flags.isNew,
		is_dirty: () => !!flags.dirty,
		add_custom_button(label, handler, group) {
			buttons.push({ label, handler, group });
		},
		reload_doc() {
			reloads += 1;
		},
	};
}

function services(options = {}) {
	const log = { uploads: [], calls: [], alerts: [], messages: [], counts: [] };
	return {
		log,
		canCreate: (doctype) => (options.creatable || ["PIM Product Media", "PIM Media Asset"]).includes(doctype),
		count(doctype, filters) {
			log.counts.push({ doctype, filters });
			return Promise.resolve(options.mainPictures || 0);
		},
		upload(uploadOptions) {
			log.uploads.push(uploadOptions);
		},
		call(callOptions) {
			log.calls.push(callOptions);
		},
		alert: (message) => log.alerts.push(message),
		message: (message) => log.messages.push(message),
	};
}

const tick = () => new Promise((resolve) => setImmediate(resolve));

test("the picture buttons register on the product form", () => {
	assert.ok(registered["PIM Product Model"].refresh);
});

test("an editor on a saved product with no main picture gets both buttons", async () => {
	const frm = form({ name: "drill" });
	const desk = services();
	api.mount(frm, desk);
	await tick();
	assert.deepEqual(
		frm.buttons.map((b) => [b.label, b.group]),
		[
			["Add another picture", "Pictures"],
			["Add main picture", "Pictures"],
		]
	);
	assert.deepEqual(desk.log.counts[0], {
		doctype: "PIM Product Media",
		filters: { product_model: "drill", media_role: "primary_image", enabled: 1 },
	});
});

test("a product that already has a main picture is only offered another picture", async () => {
	const frm = form({ name: "drill" });
	api.mount(frm, services({ mainPictures: 1 }));
	await tick();
	assert.deepEqual(frm.buttons.map((b) => b.label), ["Add another picture"]);
});

test("no button on a new product, or for someone who cannot create media", async () => {
	const unsaved = form({ name: "new-pim-product-model-1" }, { isNew: true });
	api.mount(unsaved, services());
	await tick();
	assert.equal(unsaved.buttons.length, 0);

	const reviewer = form({ name: "drill" });
	api.mount(reviewer, services({ creatable: [] }));
	await tick();
	assert.equal(reviewer.buttons.length, 0);

	const halfway = form({ name: "drill" });
	api.mount(halfway, services({ creatable: ["PIM Product Media"] }));
	await tick();
	assert.equal(halfway.buttons.length, 0);
});

test("adding a picture uploads to this product, then asks the PIM to place it, then reloads", async () => {
	const frm = form({ name: "drill" });
	const desk = services();
	api.mount(frm, desk);
	await tick();
	frm.buttons.find((b) => b.label === "Add main picture").handler();

	assert.equal(desk.log.uploads.length, 1);
	const upload = desk.log.uploads[0];
	assert.equal(upload.doctype, "PIM Product Model");
	assert.equal(upload.docname, "drill");
	assert.equal(upload.allow_multiple, false);
	assert.deepEqual(upload.restrictions, { allowed_file_types: ["image/*"] });
	assert.equal(desk.log.calls.length, 0);

	upload.on_success({ name: "abc123", file_url: "/private/files/drill.png" });
	assert.equal(desk.log.calls.length, 1);
	const call = desk.log.calls[0];
	assert.equal(call.method, "cetech_pim.services.media.add_product_picture");
	assert.deepEqual(call.args, { product_model: "drill", file: "abc123", media_role: "primary_image" });
	assert.equal(frm.reloads, 0);

	call.callback({ message: { media_asset: "drill_main", product_media: "PIM-PMED-00001" } });
	assert.deepEqual(desk.log.alerts, ["Picture added"]);
	assert.equal(frm.reloads, 1);
});

test("another picture uses the alternate role", async () => {
	const frm = form({ name: "drill" });
	const desk = services({ mainPictures: 1 });
	api.mount(frm, desk);
	await tick();
	frm.buttons[0].handler();
	desk.log.uploads[0].on_success({ name: "def456" });
	assert.equal(desk.log.calls[0].args.media_role, "alternate_image");
});

test("unsaved changes are saved first: nothing is uploaded", () => {
	const frm = form({ name: "drill" }, { dirty: true });
	const desk = services();
	api.addPicture(frm, desk, "primary_image");
	assert.equal(desk.log.uploads.length, 0);
	assert.deepEqual(desk.log.messages, ["Save the product first, then add the picture."]);
});

test("a refused placement or an empty upload answer does not claim success", () => {
	const frm = form({ name: "drill" });
	const desk = services();
	api.addPicture(frm, desk, "primary_image");
	desk.log.uploads[0].on_success(null);
	assert.equal(desk.log.calls.length, 0);
	desk.log.uploads[0].on_success({ name: "abc123" });
	desk.log.calls[0].callback({});
	assert.deepEqual(desk.log.alerts, []);
	assert.equal(frm.reloads, 0);
});
