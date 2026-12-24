// Documents and videos on a product in one step, pictures of another kind, and lines without
// an ERPNext Item in "Add several items".

const test = require("node:test");
const assert = require("node:assert/strict");

global.frappe = { ui: { form: { on() {} } } };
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
	const log = { uploads: [], calls: [], alerts: [], messages: [], confirms: [], sections: [], dialogs: [] };
	return {
		log,
		canCreate: (doctype) => (options.creatable || ["PIM Product Media", "PIM Media Asset"]).includes(doctype),
		upload: (uploadOptions) => log.uploads.push(uploadOptions),
		call: (callOptions) => log.calls.push(callOptions),
		alert: (message) => log.alerts.push(message),
		message: (message) => log.messages.push(message),
		confirm(message, yes) {
			log.confirms.push(message);
			if (options.confirm !== false) yes();
		},
		dialog(definition) {
			const dialog = {
				definition,
				show() {
					dialog.shown = true;
				},
				hide() {
					dialog.hidden = true;
				},
			};
			log.dialogs.push(dialog);
			return dialog;
		},
		section(frm, html, label) {
			const handlers = [];
			log.sections.push({ html, label, handlers });
			return {
				on(event, selector, handler) {
					handlers.push({ event, selector, handler });
				},
			};
		},
	};
}

const KINDS = [
	{ media_role: "datasheet", name: "Datasheet" },
	{ media_role: "manual", name: "Manual" },
];
const MANUAL = {
	product_media: "PIM-PMEDIA-00007",
	media_role: "manual",
	kind: "Manual",
	label: "drill <manual>.pdf",
	url: "/private/files/drill-manual.pdf",
};

// ---- Documents ------------------------------------------------------------------------

test("the page asks for the product's documents and offers Add a document to whoever may add one", () => {
	const frm = form({ name: "drill" });
	const desk = services();
	api.mountDocuments(frm, desk);
	assert.equal(desk.log.calls[0].method, "cetech_pim.services.media.product_documents");
	assert.deepEqual(desk.log.calls[0].args, { product_model: "drill" });
	desk.log.calls[0].callback({ message: { documents: [], kinds: KINDS, can_change: true } });
	assert.deepEqual(
		frm.buttons.map((b) => [b.label, b.group]),
		[
			["Add a document", "Documents and videos"],
			["Use a document already in the PIM", "Documents and videos"],
		]
	);
	// No document yet: no empty list on the page.
	assert.equal(desk.log.sections.length, 0);
});

test("private papers open as a list of this product, for whoever may read them", () => {
	const frm = form({ name: "drill" });
	const opened = [];
	const desk = Object.assign(services({ creatable: [] }), {
		canRead: (doctype) => doctype === "PIM Private Paper",
		openList: (...args) => opened.push(args),
	});
	api.mountDocuments(frm, desk);
	desk.log.calls[0].callback({ message: { documents: [], kinds: KINDS, can_change: false } });
	assert.deepEqual(frm.buttons.map((b) => [b.label, b.group]), [["Private papers", "Documents and videos"]]);
	frm.buttons[0].handler();
	assert.deepEqual(opened, [["PIM Private Paper", "drill"]]);
});

test("someone who may only read gets the list and neither the menu nor Remove", () => {
	const frm = form({ name: "drill" });
	const desk = services({ creatable: [] });
	api.mountDocuments(frm, desk);
	desk.log.calls[0].callback({ message: { documents: [MANUAL], kinds: KINDS, can_change: false } });
	assert.equal(frm.buttons.length, 0);
	const section = desk.log.sections[0];
	assert.equal(section.label, "Documents and videos");
	assert.match(section.html, /Manual: <a href="\/private\/files\/drill-manual\.pdf"/);
	// The file's name is shown as text, never run as markup.
	assert.match(section.html, /drill &lt;manual&gt;\.pdf/);
	assert.doesNotMatch(section.html, /pim-document-remove/);
	assert.equal(section.handlers.length, 0);
});

test("a new product, and a product opened meanwhile, get nothing", () => {
	const desk = services();
	api.mountDocuments(form({ name: "new-product-1" }, { isNew: true }), desk);
	assert.equal(desk.log.calls.length, 0);
	const frm = form({ name: "drill" });
	api.mountDocuments(frm, desk);
	frm.doc = { name: "saw" };
	desk.log.calls[0].callback({ message: { documents: [MANUAL], kinds: KINDS, can_change: true } });
	assert.equal(frm.buttons.length, 0);
	assert.equal(desk.log.sections.length, 0);
});

test("adding a document asks its kind, takes a PDF for this product, places it and reloads", () => {
	const frm = form({ name: "drill" });
	const desk = services();
	api.addDocument(frm, desk, KINDS);
	const dialog = desk.log.dialogs[0];
	assert.equal(dialog.shown, true);
	assert.equal(dialog.definition.title, "Add a document");
	// The first line is empty: no kind is taken without being chosen.
	assert.deepEqual(dialog.definition.fields[0].options, [
		{ label: "", value: "" },
		{ label: "Datasheet", value: "datasheet" },
		{ label: "Manual", value: "manual" },
	]);
	// Nothing is uploaded before the kind is chosen.
	dialog.definition.primary_action({});
	assert.equal(desk.log.uploads.length, 0);
	dialog.definition.primary_action({ media_role: "manual" });
	assert.equal(dialog.hidden, true);
	const upload = desk.log.uploads[0];
	assert.deepEqual(
		[upload.doctype, upload.docname, upload.allow_multiple, upload.restrictions.allowed_file_types],
		["PIM Product Model", "drill", false, [".pdf"]]
	);
	// An upload that gave no file places nothing.
	upload.on_success({});
	assert.equal(desk.log.calls.length, 0);
	upload.on_success({ name: "abc123" });
	const call = desk.log.calls[0];
	assert.equal(call.method, "cetech_pim.services.media.add_product_document");
	assert.deepEqual(call.args, { product_model: "drill", file: "abc123", media_role: "manual" });
	// No success is shown before the server has accepted it.
	assert.equal(desk.log.alerts.length, 0);
	call.callback({});
	assert.equal(desk.log.alerts.length, 0);
	call.callback({ message: { product_media: "PIM-PMEDIA-00008" } });
	assert.deepEqual(desk.log.alerts, ["Document added"]);
	assert.equal(frm.reloads, 1);
});

test("a document already in the PIM is picked, not uploaded, and placed on this product", () => {
	const frm = form({ name: "saw" });
	const desk = services();
	api.mountDocuments(frm, desk);
	desk.log.calls[0].callback({ message: { documents: [], kinds: KINDS, can_change: true } });
	frm.buttons[1].handler();
	const dialog = desk.log.dialogs[0];
	assert.equal(dialog.shown, true);
	assert.equal(dialog.definition.title, "Use a document already in the PIM");
	const [kind, picker] = dialog.definition.fields;
	assert.deepEqual(kind.options[0], { label: "", value: "" });
	// Only documents that are switched on are offered.
	assert.equal(picker.options, "PIM Media Asset");
	// The picker offers no "Create a new": a new document comes in through Add a document.
	assert.equal(picker.only_select, 1);
	assert.deepEqual(picker.get_query(), { filters: { asset_kind: "Document", enabled: 1 } });
	// Nothing is sent until both are chosen.
	dialog.definition.primary_action({ media_role: "manual" });
	dialog.definition.primary_action({ media_asset: "drill_manual" });
	assert.equal(desk.log.calls.length, 1);
	dialog.definition.primary_action({ media_role: "manual", media_asset: "drill_manual" });
	const call = desk.log.calls[1];
	assert.equal(call.method, "cetech_pim.services.media.use_product_document");
	assert.deepEqual(call.args, { product_model: "saw", media_asset: "drill_manual", media_role: "manual" });
	assert.equal(desk.log.uploads.length, 0);
	// A refusal leaves the dialog open, so the person can choose again.
	call.callback({});
	assert.notEqual(dialog.hidden, true);
	assert.equal(desk.log.alerts.length, 0);
	call.callback({ message: { product_media: "PIM-PMEDIA-00009" } });
	assert.equal(dialog.hidden, true);
	assert.deepEqual(desk.log.alerts, ["Document added"]);
	assert.equal(frm.reloads, 1);

	const dirty = services();
	api.useDocument(form({ name: "saw" }, { dirty: true }), dirty, KINDS);
	assert.equal(dirty.log.dialogs.length, 0);
	assert.deepEqual(dirty.log.messages, ["Save the product first, then add the document."]);
});

test("unsaved changes are saved first: no dialog and no upload", () => {
	const desk = services();
	api.addDocument(form({ name: "drill" }, { dirty: true }), desk, KINDS);
	assert.deepEqual(desk.log.messages, ["Save the product first, then add the document."]);
	assert.equal(desk.log.dialogs.length, 0);
});

test("Remove asks first, then takes the document off and reloads; saying no removes nothing", () => {
	const frm = form({ name: "drill" });
	const desk = services();
	api.mountDocuments(frm, desk);
	desk.log.calls[0].callback({ message: { documents: [MANUAL], kinds: KINDS, can_change: true } });
	const section = desk.log.sections[0];
	assert.match(section.html, /class="small text-muted pim-document-remove" data-placement="PIM-PMEDIA-00007"/);
	const click = section.handlers[0];
	assert.deepEqual([click.event, click.selector], ["click", ".pim-document-remove"]);
	let prevented = 0;
	click.handler({
		preventDefault: () => (prevented += 1),
		currentTarget: { getAttribute: () => "PIM-PMEDIA-00007" },
	});
	assert.equal(prevented, 1);
	assert.deepEqual(desk.log.confirms, ["Remove this document from this product? The file itself is kept."]);
	const call = desk.log.calls[1];
	assert.equal(call.method, "cetech_pim.services.media.remove_product_document");
	assert.deepEqual(call.args, { product_media: "PIM-PMEDIA-00007" });
	call.callback({ message: { product_media: "PIM-PMEDIA-00007" } });
	assert.deepEqual(desk.log.alerts, ["Document removed"]);
	assert.equal(frm.reloads, 1);

	const refusing = services({ confirm: false });
	api.removeDocument(form({ name: "drill" }), refusing, "PIM-PMEDIA-00007");
	assert.equal(refusing.log.calls.length, 0);
});

// ---- Videos ---------------------------------------------------------------------------

const VIDEO = {
	product_media: "PIM-PMEDIA-00011",
	media_role: "video",
	kind: "Video",
	label: "https://videos.example.com/watch?v=1&t=2",
	url: "https://videos.example.com/watch?v=1&t=2",
	is_video: true,
};

test("Add a video is offered where a video can be added, and asks for its web address", () => {
	const frm = form({ name: "drill" });
	const desk = services();
	api.mountDocuments(frm, desk);
	desk.log.calls[0].callback({
		message: { documents: [], kinds: KINDS, can_add_video: true, can_change: true },
	});
	assert.deepEqual(
		frm.buttons.map((b) => [b.label, b.group]),
		[
			["Add a document", "Documents and videos"],
			["Use a document already in the PIM", "Documents and videos"],
			["Add a video", "Documents and videos"],
		]
	);
	frm.buttons[2].handler();
	const dialog = desk.log.dialogs[0];
	assert.equal(dialog.shown, true);
	assert.equal(dialog.definition.title, "Add a video");
	assert.equal(dialog.definition.fields[0].fieldtype, "Data");
	assert.equal(dialog.definition.fields[0].label, "Web address of the video");
	// Nothing is sent without an address, and nothing is uploaded at all.
	dialog.definition.primary_action({});
	assert.equal(desk.log.calls.length, 1);
	dialog.definition.primary_action({ web_address: "https://videos.example.com/watch?v=1" });
	const call = desk.log.calls[1];
	assert.equal(call.method, "cetech_pim.services.media.add_product_video");
	assert.deepEqual(call.args, { product_model: "drill", web_address: "https://videos.example.com/watch?v=1" });
	assert.equal(desk.log.uploads.length, 0);
	// A refused address leaves the dialog open, so it can be corrected.
	call.callback({});
	assert.notEqual(dialog.hidden, true);
	assert.equal(desk.log.alerts.length, 0);
	call.callback({ message: { product_media: "PIM-PMEDIA-00011" } });
	assert.equal(dialog.hidden, true);
	assert.deepEqual(desk.log.alerts, ["Video added"]);
	assert.equal(frm.reloads, 1);

	const dirty = services();
	api.addVideo(form({ name: "drill" }, { dirty: true }), dirty);
	assert.equal(dirty.log.dialogs.length, 0);
	assert.deepEqual(dirty.log.messages, ["Save the product first, then add the video."]);
});

test("no Add a video where none can be added, or for someone who may only read", () => {
	const frm = form({ name: "drill" });
	const desk = services();
	api.mountDocuments(frm, desk);
	desk.log.calls[0].callback({
		message: { documents: [], kinds: KINDS, can_add_video: false, can_change: true },
	});
	assert.equal(frm.buttons.length, 2);

	const reader = form({ name: "drill" });
	const readOnly = services({ creatable: [] });
	api.mountDocuments(reader, readOnly);
	readOnly.log.calls[0].callback({
		message: { documents: [VIDEO], kinds: KINDS, can_add_video: true, can_change: false },
	});
	assert.equal(reader.buttons.length, 0);
	// The video is listed by its address, as a link, with the address shown as text.
	const html = readOnly.log.sections[0].html;
	assert.match(html, /Video: <a href="https:\/\/videos\.example\.com\/watch\?v=1&amp;t=2"/);
	assert.doesNotMatch(html, /pim-document-remove/);
});

test("removing a video asks in its own words and says Video removed", () => {
	const frm = form({ name: "drill" });
	const desk = services();
	api.mountDocuments(frm, desk);
	desk.log.calls[0].callback({
		message: { documents: [MANUAL, VIDEO], kinds: KINDS, can_add_video: true, can_change: true },
	});
	const section = desk.log.sections[0];
	assert.match(section.html, /data-placement="PIM-PMEDIA-00007" data-video="0"/);
	assert.match(section.html, /data-placement="PIM-PMEDIA-00011" data-video="1"/);
	section.handlers[0].handler({
		preventDefault() {},
		currentTarget: { getAttribute: (name) => (name === "data-video" ? "1" : "PIM-PMEDIA-00011") },
	});
	assert.deepEqual(desk.log.confirms, [
		"Remove this video from this product? The video itself stays where it is.",
	]);
	const call = desk.log.calls[1];
	assert.equal(call.method, "cetech_pim.services.media.remove_product_document");
	assert.deepEqual(call.args, { product_media: "PIM-PMEDIA-00011" });
	call.callback({ message: { product_media: "PIM-PMEDIA-00011", is_video: true } });
	assert.deepEqual(desk.log.alerts, ["Video removed"]);
	assert.equal(frm.reloads, 1);
});

// ---- Pictures of another kind ---------------------------------------------------------

const PICTURE_KINDS = [
	{ media_role: "packaging_image", name: "Packaging Image" },
	{ media_role: "dimension_diagram", name: "Dimension Diagram" },
];

test("pictures of another kind: the kind is asked first, then several files go on as that kind", () => {
	const frm = form({ name: "drill" });
	const desk = services();
	api.mountPictures(frm, desk);
	// A product without a picture still gets the entry.
	desk.log.calls[0].callback({ message: { pictures: [], kinds: PICTURE_KINDS, can_change: true } });
	assert.deepEqual(
		frm.buttons.map((b) => [b.label, b.group]),
		[["Add pictures of another kind", "Pictures"]]
	);
	assert.equal(desk.log.sections.length, 0);
	frm.buttons[0].handler();
	const dialog = desk.log.dialogs[0];
	assert.equal(dialog.definition.title, "Add pictures of another kind");
	assert.deepEqual(dialog.definition.fields[0].options, [
		{ label: "", value: "" },
		{ label: "Packaging Image", value: "packaging_image" },
		{ label: "Dimension Diagram", value: "dimension_diagram" },
	]);
	// Nothing is uploaded before the kind is chosen.
	dialog.definition.primary_action({});
	assert.equal(desk.log.uploads.length, 0);
	dialog.definition.primary_action({ media_role: "packaging_image" });
	assert.equal(dialog.hidden, true);
	const upload = desk.log.uploads[0];
	assert.deepEqual([upload.docname, upload.allow_multiple], ["drill", true]);
	upload.on_success({ name: "box-front" });
	upload.on_success({ name: "box-back" });
	const first = desk.log.calls[1];
	assert.equal(first.method, "cetech_pim.services.media.add_product_picture");
	assert.deepEqual(first.args, { product_model: "drill", file: "box-front", media_role: "packaging_image" });
	first.callback({ message: { product_media: "PIM-PMEDIA-00021" } });
	first.always();
	const second = desk.log.calls[2];
	assert.equal(second.args.file, "box-back");
	second.callback({ message: { product_media: "PIM-PMEDIA-00022" } });
	second.always();
	assert.deepEqual(desk.log.alerts, ["2 pictures added"]);
	assert.equal(frm.reloads, 1);
});

test("no entry for another kind where there is none, or for someone who may only read", () => {
	const frm = form({ name: "drill" });
	const desk = services();
	api.mountPictures(frm, desk);
	desk.log.calls[0].callback({ message: { pictures: [], kinds: [], can_change: true } });
	assert.equal(frm.buttons.length, 0);

	const reader = form({ name: "drill" });
	const readOnly = services({ creatable: [] });
	api.mountPictures(reader, readOnly);
	readOnly.log.calls[0].callback({ message: { pictures: [], kinds: PICTURE_KINDS, can_change: false } });
	assert.equal(reader.buttons.length, 0);

	const dirty = services();
	api.addPictureOfKind(form({ name: "drill" }, { dirty: true }), dirty, PICTURE_KINDS);
	assert.equal(dirty.log.dialogs.length, 0);
	assert.deepEqual(dirty.log.messages, ["Save the product first, then add the picture."]);
});

test("a picture of another kind says under it what it shows", () => {
	const html = api.picturesHtml(
		[
			{ product_media: "A", is_main: true, kind: "", label: "Drill", url: "/private/files/a.png" },
			{ product_media: "B", is_main: false, kind: "", label: "Drill side", url: "/private/files/b.png" },
			{
				product_media: "C",
				is_main: false,
				kind: "Packaging <Image>",
				label: "Drill box",
				url: "/private/files/c.png",
			},
		],
		false
	);
	assert.match(html, />Main picture</);
	assert.match(html, />Picture</);
	assert.match(html, />Packaging &lt;Image&gt;</);
});

// ---- Lines without an ERPNext Item ----------------------------------------------------

const DIMENSIONS = [
	{ attribute: "volume", attribute_name: "Volume", data_type: "Measurement", in_table: true, units: ["Litre"] },
	{ attribute: "colour", attribute_name: "Colour", data_type: "Select", in_table: true },
	{ attribute: "gloss", attribute_name: "Gloss", data_type: "Boolean", in_table: true },
	{ attribute: "made", attribute_name: "Made On", data_type: "Date", in_table: false },
];

test("the Item box is needed unless the PIM makes Items for this person", () => {
	assert.equal(api.itemColumns(DIMENSIONS)[0].reqd, 1);
	assert.equal(api.itemColumns(DIMENSIONS, false)[0].reqd, 1);
	assert.equal(api.itemColumns(DIMENSIONS, true)[0].reqd, 0);
});

test("a line without an Item counts only where the PIM makes Items, and only when something is filled", () => {
	const rows = [
		{ erp_item: "P-4-CREAM", v_volume: 4, v_colour: "cream" },
		{ v_volume: 10, v_colour: "grey" },
		{ v_gloss: 0, v_made: "2026-01-01" },
		{ v_gloss: 1 },
		{},
	];
	// As before: only the line that names its Item.
	assert.deepEqual(
		api.itemPayload(rows, DIMENSIONS).map((row) => row.erp_item),
		["P-4-CREAM"]
	);
	const sent = api.itemPayload(rows, DIMENSIONS, true);
	assert.equal(sent.length, 3);
	assert.deepEqual(sent[1], {
		erp_item: "",
		values: { volume: { value: 10, uom: "Litre" }, colour: "grey", gloss: 0 },
	});
	// A ticked box is something filled in; an unticked one, and a column the table cannot take, are not.
	assert.deepEqual(sent[2], { erp_item: "", values: { gloss: 1 } });
	assert.equal(api.isFilled(rows[2], DIMENSIONS, true), false);
});

test("a refused line without an Item stays in the table by its place among the lines sent", () => {
	const rows = [{ erp_item: "P-4-CREAM" }, {}, { v_colour: "grey" }, { v_colour: "cream" }];
	const results = [
		{ row: 1, ok: true },
		{ row: 2, ok: true },
		{ row: 3, ok: false, message: "Another item of this product already has Cream." },
	];
	assert.deepEqual(api.failedSource(rows, results, DIMENSIONS, true), [{ v_colour: "cream" }]);
});

test("a refused line without an Item is named by its place in the table as it now stands", () => {
	const outcome = {
		created: 2,
		failed: 2,
		rows: [
			{ row: 1, ok: true, label: "PIM-000016" },
			{ row: 2, ok: false, label: "P-4-GREY", message: "ERPNext Item P-4-GREY does not exist." },
			{ row: 3, ok: true, label: "PIM-000017" },
			{ row: 4, ok: false, label: "Line 4", message: "Another item of this product already has Cream." },
		],
	};
	// The two saved lines have left the table: the fourth line sent is now its second.
	const kept = [{ erp_item: "P-4-GREY" }, { v_colour: "cream" }];
	const shown = api.relabelled(outcome, kept);
	assert.deepEqual(
		shown.rows.map((row) => row.label),
		["PIM-000016", "P-4-GREY", "PIM-000017", "Line 2"]
	);
	assert.match(api.resultHtml(shown, "items"), /<strong>Line 2:<\/strong> Another item of this product already has Cream\./);
	// What the server sent is left as it was.
	assert.equal(outcome.rows[3].label, "Line 4");
});

test("the dialog says so in words, with the stock unit, only where it applies", () => {
	const plain = api.introHtml({ dimensions: DIMENSIONS });
	assert.doesNotMatch(plain, /the PIM makes the Item/);
	const making = api.introHtml({ dimensions: DIMENSIONS, may_make_items: true, new_item_stock_uom: "Nos" });
	assert.match(
		making,
		/Leave ERPNext Item empty on a line and the PIM makes the Item for it, with the stock unit Nos\./
	);
	const noUnit = api.introHtml({ dimensions: DIMENSIONS, may_make_items: true, new_item_stock_uom: "" });
	assert.match(noUnit, /the PIM makes the Item for it\./);
	// A product whose items differ by nothing has one item: nothing to tell lines apart by.
	assert.doesNotMatch(api.introHtml({ dimensions: [], may_make_items: true }), /the PIM makes the Item/);
});
