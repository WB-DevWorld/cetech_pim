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
		confirm(message, yes) {
			log.confirms = (log.confirms || []).concat([message]);
			if (options.confirm !== false) yes();
		},
		section(frm, html, label) {
			const handlers = [];
			log.sections = (log.sections || []).concat([{ html, label, handlers }]);
			return {
				on(event, selector, handler) {
					handlers.push({ event, selector, handler });
				},
			};
		},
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
			["Add more pictures", "Pictures"],
			["Add main picture", "Pictures"],
		]
	);
	assert.deepEqual(desk.log.counts[0], {
		doctype: "PIM Product Media",
		filters: { product_model: "drill", media_role: "primary_image", enabled: 1 },
	});
});

test("a product that already has a main picture is offered another picture or a replacement", async () => {
	const frm = form({ name: "drill" });
	const desk = services({ mainPictures: 1 });
	api.mount(frm, desk);
	await tick();
	assert.deepEqual(frm.buttons.map((b) => b.label), ["Add more pictures", "Replace main picture"]);

	frm.buttons[1].handler();
	desk.log.uploads[0].on_success({ name: "new123" });
	const call = desk.log.calls[0];
	assert.equal(call.method, "cetech_pim.services.media.replace_main_picture");
	assert.deepEqual(call.args, { product_model: "drill", file: "new123" });
	call.callback({ message: { product_media: "PIM-PMED-00002", replaced: ["PIM-PMED-00001"] } });
	call.always();
	assert.deepEqual(desk.log.alerts, ["Main picture replaced"]);
	assert.equal(frm.reloads, 1);
});

const PICTURES = [
	{ product_media: "PIM-PMED-00001", is_main: true, label: 'Drill "18 V" (Primary Image)', url: "/private/files/drill.png" },
	{ product_media: "PIM-PMED-00002", is_main: false, label: "Drill (Alternate Image)", url: "/private/files/side.png" },
];

test("the pictures are shown on the page, main picture first and larger, text escaped", () => {
	const html = api.picturesHtml(PICTURES, false);
	assert.ok(html.indexOf("drill.png") < html.indexOf("side.png"));
	assert.match(html, /Main picture/);
	assert.match(html, /height:120px/);
	assert.match(html, /height:88px/);
	assert.match(html, /alt="Drill &quot;18 V&quot; \(Primary Image\)"/);
	assert.doesNotMatch(html, /pim-picture-remove/);
	assert.equal((api.picturesHtml(PICTURES, true).match(/pim-picture-remove/g) || []).length, 2);
});

test("someone who may only read sees the pictures and no Remove", () => {
	const frm = form({ name: "drill" });
	const desk = services();
	api.mountPictures(frm, desk);
	assert.equal(desk.log.calls[0].method, "cetech_pim.services.media.product_pictures");
	desk.log.calls[0].callback({ message: { pictures: PICTURES, can_change: false } });
	assert.equal(desk.log.sections.length, 1);
	assert.equal(desk.log.sections[0].label, "Pictures");
	assert.equal(desk.log.sections[0].handlers.length, 0);
	assert.doesNotMatch(desk.log.sections[0].html, /Remove/);
});

test("a product with no picture, and a new product, get no strip", () => {
	const frm = form({ name: "drill" });
	const desk = services();
	api.mountPictures(frm, desk);
	desk.log.calls[0].callback({ message: { pictures: [], can_change: true } });
	assert.equal(desk.log.sections, undefined);

	const unsaved = services();
	api.mountPictures(form({ name: "new-1" }, { isNew: true }), unsaved);
	assert.equal(unsaved.log.calls.length, 0);
});

test("Remove asks first, then takes the picture off and reloads", () => {
	const frm = form({ name: "drill" });
	const desk = services();
	api.mountPictures(frm, desk);
	desk.log.calls[0].callback({ message: { pictures: PICTURES, can_change: true } });
	const click = desk.log.sections[0].handlers[0];
	assert.equal(click.selector, ".pim-picture-remove");
	const attributes = { "data-placement": "PIM-PMED-00001", "data-main": "1" };
	click.handler({ preventDefault() {}, currentTarget: { getAttribute: (name) => attributes[name] } });

	assert.match(desk.log.confirms[0], /Remove the main picture/);
	const call = desk.log.calls[1];
	assert.equal(call.method, "cetech_pim.services.media.remove_product_picture");
	assert.deepEqual(call.args, { product_media: "PIM-PMED-00001" });
	call.callback({ message: { product_media: "PIM-PMED-00001" } });
	assert.deepEqual(desk.log.alerts, ["Picture removed"]);
	assert.equal(frm.reloads, 1);
});

test("saying no to the question removes nothing", () => {
	const desk = services({ confirm: false });
	api.removePicture(form({ name: "drill" }), desk, "PIM-PMED-00002", false);
	assert.match(desk.log.confirms[0], /Remove this picture/);
	assert.equal(desk.log.calls.length, 0);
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

	// The main picture is one file.
	assert.equal(desk.log.uploads[0].allow_multiple, false);
	call.callback({ message: { media_asset: "drill_main", product_media: "PIM-PMED-00001" } });
	assert.equal(frm.reloads, 0);
	call.always();
	assert.deepEqual(desk.log.alerts, ["Picture added"]);
	assert.equal(frm.reloads, 1);
});

test("more pictures use the alternate role and can be chosen several at a time", async () => {
	const frm = form({ name: "drill" });
	const desk = services({ mainPictures: 1 });
	api.mount(frm, desk);
	await tick();
	frm.buttons[0].handler();
	const upload = desk.log.uploads[0];
	assert.equal(upload.allow_multiple, true);
	// Three files arrive one after the other. They are placed one at a time: two placements
	// on one product at the same moment get in each other's way on the server.
	upload.on_success({ name: "one" });
	upload.on_success({ name: "two" });
	upload.on_success({ name: "three" });
	assert.deepEqual(
		desk.log.calls.map((call) => [call.args.file, call.args.media_role]),
		[["one", "alternate_image"]]
	);
	desk.log.calls[0].callback({ message: { product_media: "PIM-PMED-00002" } });
	desk.log.calls[0].always();
	assert.equal(desk.log.calls[1].args.file, "two");
	// The second is refused by the server; the third still gets its turn.
	desk.log.calls[1].always();
	assert.equal(desk.log.calls[2].args.file, "three");
	// Nothing is said, and the page is not reloaded, while one is still on its way.
	assert.deepEqual(desk.log.alerts, []);
	assert.equal(frm.reloads, 0);
	desk.log.calls[2].callback({ message: { product_media: "PIM-PMED-00003" } });
	desk.log.calls[2].always();
	assert.equal(desk.log.calls.length, 3);
	assert.deepEqual(desk.log.alerts, ["2 pictures added"]);
	assert.equal(frm.reloads, 1);

	// The main picture is replaced by one file.
	frm.buttons[1].handler();
	assert.equal(desk.log.uploads[1].allow_multiple, false);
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
	desk.log.calls[0].always();
	assert.deepEqual(desk.log.alerts, []);
	assert.equal(frm.reloads, 0);
});

// ---- Several items in one table, and listings for all offers ----

const PAINT = [
	{ attribute: "volume", attribute_name: "Volume", data_type: "Measurement", in_table: true, units: ["Litre"] },
	{ attribute: "colour", attribute_name: "Colour", data_type: "Select", in_table: true, units: [] },
	{ attribute: "batch", attribute_name: "Batch Date", data_type: "Date", in_table: false, units: [] },
];

test("the table has a column for the Item and for each thing items differ by", () => {
	const columns = api.itemColumns(PAINT);
	assert.deepEqual(
		columns.map((c) => [c.fieldname, c.fieldtype, c.options || ""]),
		[
			["erp_item", "Link", "Item"],
			["v_volume", "Float", ""],
			["u_volume", "Link", "UOM"],
			["v_colour", "Link", "PIM Attribute Option"],
		]
	);
	assert.deepEqual(columns[0].get_query(), { query: "cetech_pim.services.sku.item_link_query" });
	assert.equal(columns[2].default, "Litre");
	assert.deepEqual(columns[2].get_query(), { query: "cetech_pim.services.attributes.unit_query", filters: { attribute: "volume" } });
	assert.deepEqual(columns[3].get_query(), { filters: { attribute: "colour", enabled: 1 } });
	// A product whose items differ by nothing still has the Item column.
	assert.deepEqual(api.itemColumns([]).map((c) => c.fieldname), ["erp_item"]);
	const kinds = api.itemColumns([
		{ attribute: "size", attribute_name: "Size", data_type: "Integer", in_table: true },
		{ attribute: "ratio", attribute_name: "Ratio", data_type: "Decimal", in_table: true },
		{ attribute: "lined", attribute_name: "Lined", data_type: "Boolean", in_table: true },
		{ attribute: "note", attribute_name: "Note", data_type: "Text", in_table: true },
	]);
	assert.deepEqual(kinds.slice(1).map((c) => c.fieldtype), ["Int", "Float", "Check", "Data"]);
});

test("filled lines are sent with their values, empty lines are not", () => {
	const rows = [
		{ erp_item: "P-4-CREAM", v_volume: 4, u_volume: "Litre", v_colour: "colour-cream" },
		{ erp_item: "", v_volume: 10 },
		{ erp_item: "P-10-GREY", v_volume: 10, v_colour: "" },
		null,
	];
	assert.deepEqual(api.itemPayload(rows, PAINT), [
		{ erp_item: "P-4-CREAM", values: { volume: { value: 4, uom: "Litre" }, colour: "colour-cream" } },
		// no unit typed: the first unit of the attribute; no colour: left for the server to ask for
		{ erp_item: "P-10-GREY", values: { volume: { value: 10, uom: "Litre" } } },
	]);
	const flags = [{ attribute: "lined", attribute_name: "Lined", data_type: "Boolean", in_table: true }];
	assert.deepEqual(api.itemPayload([{ erp_item: "A" }, { erp_item: "B", v_lined: 1 }], flags), [
		{ erp_item: "A", values: { lined: 0 } },
		{ erp_item: "B", values: { lined: 1 } },
	]);
});

test("lines that were not saved stay, with the reason shown and nothing run as markup", () => {
	const rows = [{ erp_item: "A" }, { erp_item: "" }, { erp_item: "B" }, { erp_item: "C" }];
	const results = [{ row: 1, ok: true }, { row: 2, ok: false, label: "B", message: "<b>Colour</b> is missing" }, { row: 3, ok: true }];
	assert.deepEqual(api.failedSource(rows, results), [{ erp_item: "B" }]);
	const html = api.resultHtml({ created: 2, failed: 1, skipped: 0, rows: results }, "items");
	assert.match(html, /2 items added\./);
	assert.match(html, /1 was not added; the reason is below\./);
	assert.match(html, /<strong>B:<\/strong> &lt;b&gt;Colour&lt;\/b&gt; is missing/);
	assert.match(api.resultHtml({ created: 1, skipped: 3, failed: 0, rows: [] }, "listings"), /1 listing added\. 3 were already there\./);
	assert.match(
		api.resultHtml({ created: 2, skipped: 1, failed: 2, rows: [] }, "items"),
		/2 items added\. 1 was already there\. 2 were not added; the reasons are below\./
	);
	assert.match(api.introHtml({ dimensions: PAINT }), /enter its Volume, Colour\. Batch Date cannot be entered here/);
});

function itemsForm(overrides) {
	const buttons = [];
	return Object.assign(
		{
			doc: { name: "paint_model" },
			doctype: "PIM Product Model",
			buttons,
			reloads: 0,
			is_new: () => false,
			is_dirty: () => false,
			add_custom_button(label, handler, group) {
				buttons.push({ label, handler, group });
			},
			reload_doc() {
				this.reloads += 1;
			},
		},
		overrides || {}
	);
}

function itemsServices(options) {
	const state = { calls: [], dialogs: [], alerts: [], messages: [] };
	const services = {
		state,
		canCreate: (doctype) => (options.creatable || []).includes(doctype),
		call(request) {
			state.calls.push(request);
			const answer = options.answers[request.method];
			request.callback({ message: typeof answer === "function" ? answer(request.args) : answer });
		},
		dialog(definition) {
			const dialog = {
				definition,
				shown: false,
				hidden: false,
				html: "",
				show() { this.shown = true; },
				hide() { this.hidden = true; },
				fields_dict: {
					items: { grid: { refreshed: 0, refresh() { this.refreshed += 1; } } },
					result: { $wrapper: { html(value) { dialog.html = value; } } },
				},
			};
			state.dialogs.push(dialog);
			return dialog;
		},
		alert: (text) => state.alerts.push(text),
		message: (text) => state.messages.push(text),
	};
	return services;
}

test("the Items menu shows what the person may add", () => {
	const editor = itemsForm();
	api.mountItems(editor, itemsServices({ creatable: ["PIM SKU", "PIM Listing"], answers: {} }));
	assert.deepEqual(editor.buttons.map((b) => [b.group, b.label]), [["Items", "Add several items"], ["Items", "Add listings for all offers"]]);
	const reviewer = itemsForm();
	api.mountItems(reviewer, itemsServices({ creatable: [], answers: {} }));
	assert.deepEqual(reviewer.buttons, []);
	const unsaved = itemsForm({ is_new: () => true });
	api.mountItems(unsaved, itemsServices({ creatable: ["PIM SKU"], answers: {} }));
	assert.deepEqual(unsaved.buttons, []);
});

test("creating items sends the table once, closes on success and reloads the product", () => {
	const frm = itemsForm();
	const services = itemsServices({
		creatable: ["PIM SKU"],
		answers: {
			[api.tableMethod]: { dimensions: PAINT, can_create_offers: true },
			[api.itemsMethod]: (args) => ({ created: args.rows.length, failed: 0, skipped: 0, rows: [] }),
		},
	});
	api.openItems(frm, services);
	const dialog = services.state.dialogs[0];
	assert.equal(dialog.shown, true);
	assert.equal(dialog.definition.title, "Add several items");
	assert.deepEqual(dialog.definition.fields.map((f) => f.fieldname), ["intro", "items", "offer_label", "result"]);
	dialog.definition.primary_action({ items: [{ erp_item: "P-4-CREAM", v_volume: 4, v_colour: "colour-cream" }], offer_label: "1 bucket" });
	const sent = services.state.calls[1];
	assert.equal(sent.method, "cetech_pim.services.bulk_items.create_items");
	assert.deepEqual(sent.args, {
		product_model: "paint_model",
		rows: [{ erp_item: "P-4-CREAM", values: { volume: { value: 4, uom: "Litre" }, colour: "colour-cream" } }],
		offer_label: "1 bucket",
	});
	assert.equal(dialog.hidden, true);
	assert.deepEqual(services.state.alerts, ["1 item added"]);
	assert.equal(frm.reloads, 1);
});

test("with a line refused the table stays open on that line, and nothing is sent for an empty table", () => {
	const frm = itemsForm();
	const services = itemsServices({
		creatable: ["PIM SKU"],
		answers: {
			[api.tableMethod]: { dimensions: PAINT, can_create_offers: false },
			[api.itemsMethod]: { created: 1, failed: 1, skipped: 0, rows: [{ row: 1, ok: true }, { row: 2, ok: false, label: "P-X", message: "ERPNext Item P-X does not exist." }] },
		},
	});
	api.openItems(frm, services);
	const dialog = services.state.dialogs[0];
	assert.equal(dialog.definition.fields[2].hidden, 1);
	dialog.definition.primary_action({ items: [] });
	assert.equal(services.state.calls.length, 1);
	assert.deepEqual(services.state.messages, ["Add at least one line with an ERPNext Item."]);
	dialog.definition.primary_action({ items: [{ erp_item: "P-4-CREAM", v_volume: 4 }, { erp_item: "P-X", v_volume: 4 }] });
	assert.equal(dialog.hidden, false);
	assert.deepEqual(dialog.definition.fields[1].get_data(), [{ erp_item: "P-X", v_volume: 4 }]);
	assert.equal(dialog.fields_dict.items.grid.refreshed, 1);
	assert.match(dialog.html, /P-X:<\/strong> ERPNext Item P-X does not exist\./);
	assert.equal(frm.reloads, 1);
	// Unsaved changes on the product come first.
	const dirty = itemsForm({ is_dirty: () => true });
	const quiet = itemsServices({ creatable: ["PIM SKU"], answers: {} });
	api.openItems(dirty, quiet);
	assert.equal(quiet.state.calls.length, 0);
	assert.deepEqual(quiet.state.messages, ["Save the product first, then add its items."]);
});

test("listings for all offers asks for the surfaces and reports what was added", () => {
	const frm = itemsForm();
	const services = itemsServices({
		creatable: ["PIM Listing"],
		answers: { [api.listingsMethod]: { created: 2, skipped: 1, failed: 0, rows: [] } },
	});
	api.openListings(frm, services);
	const dialog = services.state.dialogs[0];
	assert.deepEqual(dialog.definition.fields.map((f) => f.fieldname), ["intro", "sales_surfaces", "locale"]);
	assert.equal(dialog.definition.fields[1].fieldtype, "MultiSelectList");
	// Nothing chosen: the person is told, and nothing is sent.
	dialog.definition.primary_action({ sales_surfaces: [] });
	assert.equal(services.state.calls.length, 0);
	assert.deepEqual(services.state.messages, ["Choose at least one sales surface."]);
	dialog.definition.primary_action({ sales_surfaces: ["web_store", "shop_counter"] });
	assert.deepEqual(services.state.calls[0].args, {
		product_model: "paint_model",
		sales_surfaces: ["web_store", "shop_counter"],
		locale: "",
	});
	assert.deepEqual(services.state.alerts, ["2 listings added, 1 was already there"]);
	assert.equal(dialog.hidden, true);
	assert.equal(frm.reloads, 1);
});

test("a picture is sent as it is, not shrunk by the uploader", () => {
	let sent = null;
	class Uploader {
		constructor(options) {
			this.options = options;
			// Frappe marks each picture over 200 KB when it is chosen.
			this.uploader = { files: [{ name: "a.jpg", optimize: true }, { name: "b.jpg", optimize: true }] };
		}
		upload_files() {
			sent = this.uploader.files.map((file) => file.optimize);
			return "sending";
		}
	}
	const made = api.desk({ frappe: { ui: { FileUploader: Uploader } } }).upload({ doctype: "X" });
	assert.ok(made instanceof Uploader);
	assert.equal(made.options.doctype, "X");
	assert.equal(made.upload_files(), "sending");
	assert.deepEqual(sent, [false, false]);
});

test("the picture window does not offer to shrink the picture", async () => {
	const frm = form({ name: "drill" });
	const desk = services();
	api.mount(frm, desk);
	await tick();
	frm.buttons.find((button) => button.label === "Add more pictures").handler();
	assert.equal(desk.log.uploads[0].allow_toggle_optimize, false);
});
