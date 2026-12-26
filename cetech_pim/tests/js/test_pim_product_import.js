const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

global.__ = function (text) {
	return text;
};

const api = require("../../public/js/pim_product_import.js");

function html() {
	const node = {
		content: "",
		handlers: {},
		html(value) {
			node.content = value;
		},
		find(selector) {
			return {
				on(event, handler) {
					node.handlers[selector] = handler;
				},
			};
		},
	};
	return node;
}

const STATE = "cetech_pim.services.long_sheets.long_sheet_state";

function services(options = {}) {
	const log = { calls: [], dialogs: [], messages: [], downloads: [], files: [], waits: [], asked: [] };
	return {
		log,
		canCreate: (doctype) =>
			(options.creatable || ["PIM Product Model", "PIM SKU", "PIM Sellable Offer"]).includes(doctype),
		call(callOptions) {
			// Opening the import asks whether a long sheet was started earlier. Unless a test is
			// about that, the answer is no, and the question is kept out of the list of calls.
			if (callOptions.method === STATE && !callOptions.args.job && !options.longSheets) {
				log.asked.push(callOptions.args);
				callOptions.callback({ message: { state: "none" } });
				return;
			}
			log.calls.push(callOptions);
		},
		downloadFile: (filename, content) => log.files.push({ filename, content }),
		later: (work, wait) => log.waits.push({ work, wait }),
		unfocus: () => (log.unfocused = (log.unfocused || 0) + 1),
		message: (message) => log.messages.push(message),
		alert: (message) => (log.alerts = (log.alerts || []).concat([message])),
		confirm(message, yes) {
			log.confirms = (log.confirms || []).concat([message]);
			if (options.confirm !== false) yes();
		},
		download: (filename, text) => log.downloads.push({ filename, text }),
		dialog(dialogOptions) {
			const state = { family: "", sheet: "", change: 0 };
			const secondary = { hidden: true, label: "", action: null };
			const dialog = {
				options: dialogOptions,
				state,
				secondary,
				shown: false,
				fields_dict: { how: { $wrapper: html() }, report: { $wrapper: html() }, body: { $wrapper: html() } },
				get_value: (name) => (name === "product_family" ? state.family : state.sheet),
				get_values: () =>
					state.family ? { product_family: state.family, sheet: state.sheet, change: state.change } : null,
				set_secondary_action(action) {
					secondary.action = action;
				},
				set_secondary_action_label(label) {
					secondary.label = label;
				},
				get_secondary_btn: () => ({
					addClass() {
						secondary.hidden = true;
					},
					removeClass() {
						secondary.hidden = false;
					},
				}),
				show() {
					dialog.shown = true;
				},
			};
			log.dialogs.push(dialog);
			return dialog;
		},
	};
}

function listview() {
	const menu = [];
	let refreshes = 0;
	return {
		menu,
		get refreshes() {
			return refreshes;
		},
		page: {
			add_menu_item(label, handler) {
				menu.push({ label, handler });
			},
		},
		refresh() {
			refreshes += 1;
		},
	};
}

const CHECKED = {
	saved: false,
	problems: [],
	counts: { lines: 4, products: 2, products_in_order: 1, products_with_problems: 1, new_products: 1, items: 2, offers: 2 },
	products: [
		{ product_code: "matt_paint", product_name: "Matt <b>Paint</b>", ok: true, existing: false, message: "", lines: [{ line: 2, ok: true, item: "P-1", message: "" }, { line: 3, ok: true, item: "P-2", message: "This pack is already offered (PIM-000002)." }] },
		{ product_code: "gloss_paint", product_name: "Gloss Paint", ok: false, message: "Left out. Correct the lines marked below, then check the sheet again.", lines: [{ line: 4, ok: true, item: "P-3", message: "This line has no problem. It waits for the other lines of this product." }, { line: 5, ok: false, item: "P-4", message: "Colour: Purple is not one of the choices (Cream, Grey)." }] },
	],
};

const DOWNLOAD = "Download products as a sheet";

test("the import is offered to someone who may create products, items and offers; the download to everyone", () => {
	const list = listview();
	assert.equal(api.mount(list, services()), true);
	assert.deepEqual(list.menu.map((entry) => entry.label), ["Import products from a sheet", DOWNLOAD]);

	// Whoever sees the list may read products: a Reviewer downloads, and does not import.
	const reviewer = listview();
	assert.equal(api.mount(reviewer, services({ creatable: [] })), true);
	assert.deepEqual(reviewer.menu.map((entry) => entry.label), [DOWNLOAD]);
	const halfway = listview();
	api.mount(halfway, services({ creatable: ["PIM Product Model", "PIM SKU"] }));
	assert.deepEqual(halfway.menu.map((entry) => entry.label), [DOWNLOAD]);
	// A page without a menu gets nothing and is not an error.
	assert.equal(api.mount({}, services()), false);
});

test("the download asks for a family, saves its products as a sheet and says how many", () => {
	const desk = services();
	const list = listview();
	api.mount(list, desk);
	list.menu[1].handler();
	const dialog = desk.log.dialogs[0];
	assert.equal(dialog.shown, true);
	assert.equal(dialog.options.title, DOWNLOAD);
	assert.match(dialog.options.fields[0].description, /that are switched off are left out\./);
	// Nothing is asked of the server before a family is chosen.
	dialog.options.primary_action({});
	assert.equal(desk.log.calls.length, 0);
	dialog.options.primary_action({ product_family: "paint" });
	const call = desk.log.calls[0];
	assert.equal(call.method, "cetech_pim.services.product_export.export_sheet");
	assert.deepEqual(call.args, { product_family: "paint" });
	call.callback({
		message: {
			filename: "pim_products_paint_2026-11-20.xlsx",
			content: "UEsDBA==",
			counts: { products: 1, items: 2, offers: 1, lines: 2 },
			max_lines: 2000,
		},
	});
	// The server made the Excel file; the page only saves it.
	assert.deepEqual(desk.log.files, [{ filename: "pim_products_paint_2026-11-20.xlsx", content: "UEsDBA==" }]);
	assert.equal(desk.log.downloads.length, 0);
	assert.equal(dialog.fields_dict.report.$wrapper.content, "<p>1 product, 2 items, 2 lines downloaded.</p>");
});

test("an empty family downloads nothing, and a long sheet says how much an import takes", () => {
	const desk = services();
	const dialog = api.openExport(listview(), desk);
	dialog.options.primary_action({ product_family: "empty" });
	desk.log.calls[0].callback({
		message: { filename: "x.xlsx", counts: { products: 0, lines: 0 }, max_lines: 2000 },
	});
	assert.equal(desk.log.files.length, 0);
	assert.match(dialog.fields_dict.report.$wrapper.content, /This family has no products yet, so there is nothing to download\./);
	assert.equal(
		api.exportSummary({ counts: { products: 900, items: 2000, lines: 2400 }, max_lines: 2000 }),
		"900 products, 2000 items, 2400 lines downloaded. An import takes at most 2000 lines in one sheet. " +
			"To bring lines back in, copy them into smaller sheets, each with the headings."
	);
});

test("choosing a family shows how to fill the sheet and downloads it as an Excel file", () => {
	const desk = services();
	const dialog = api.open(listview(), desk);
	assert.equal(dialog.shown, true);
	dialog.state.family = "paint";
	dialog.options.fields[0].onchange();
	assert.equal(desk.log.calls[0].method, "cetech_pim.services.product_import.import_template");
	assert.deepEqual(desk.log.calls[0].args, { product_family: "paint" });
	desk.log.calls[0].callback({
		message: {
			product_family: "paint",
			headings: ["Product name", 'Size, in "mm"', "Colour"],
			example_rows: [["Example <product>", "1", "Cream"], ["", "", ""]],
			notes: ["One line is one way of selling one item."],
			left_out: ["Batch Date"],
		},
	});
	const how = dialog.fields_dict.how.$wrapper;
	assert.match(how.content, /Download the sheet for this family/);
	assert.match(how.content, /One line is one way of selling one item\./);
	assert.match(how.content, /enter on the product afterwards:<\/li>|afterwards: Batch Date/);
	assert.match(how.content, /A filled sheet looks like this/);
	assert.match(how.content, /<td>Example &lt;product&gt;<\/td>/);
	// Each button asks the server for the file and saves what comes back.
	how.handlers[".pim-import-download"]();
	how.handlers[".pim-import-example"]();
	const [empty, example] = desk.log.calls.slice(1);
	assert.equal(empty.method, "cetech_pim.services.product_import.template_file");
	assert.deepEqual(empty.args, { product_family: "paint", example: 0 });
	assert.deepEqual(example.args, { product_family: "paint", example: 1 });
	empty.callback({ message: { filename: "pim_products_paint.xlsx", content: "QQ==" } });
	example.callback({ message: { filename: "pim_products_paint_example.xlsx", content: "Qg==" } });
	assert.deepEqual(desk.log.files, [
		{ filename: "pim_products_paint.xlsx", content: "QQ==" },
		{ filename: "pim_products_paint_example.xlsx", content: "Qg==" },
	]);
	// A refusal saves nothing.
	how.handlers[".pim-import-download"]();
	desk.log.calls[3].callback({});
	assert.equal(desk.log.files.length, 2);
});

test("the made-up Item code is explained only where the example has one", () => {
	const withCode = api.exampleTableHtml({ headings: ["Product name", "ERPNext Item"], example_rows: [["Example", "ITEM-CODE-1"]] });
	assert.match(withCode, /ITEM-CODE-1 stands for a real Item code\./);
	// Where the PIM makes Items the example leaves the Item empty.
	const without = api.exampleTableHtml({ headings: ["Product name", "ERPNext Item"], example_rows: [["Example", ""]] });
	assert.match(without, /A filled sheet looks like this\.</);
	assert.doesNotMatch(without, /ITEM-CODE-1/);
});

const MANAGER = ["PIM Product Model", "PIM SKU", "PIM Sellable Offer", "PIM Product Family"];
const NOT_LOADED = {
	loaded: false,
	products: [],
	missing_items: [],
	items_filename: "pim_example_items.csv",
	items_csv: "item_code\r\nEXAMPLE-GLOVE-S\r\n",
};

test("a Manager also gets Example products; an Editor does not", () => {
	const manager = listview();
	api.mount(manager, services({ creatable: MANAGER }));
	assert.deepEqual(manager.menu.map((entry) => entry.label), ["Import products from a sheet", DOWNLOAD, "Example products"]);
	const editor = listview();
	api.mount(editor, services());
	assert.deepEqual(editor.menu.map((entry) => entry.label), ["Import products from a sheet", DOWNLOAD]);
});

test("while the example Items are missing, the dialog offers their file and no load", () => {
	const desk = services({ creatable: MANAGER });
	const dialog = api.openExamples(listview(), desk);
	assert.equal(desk.log.calls[0].method, "cetech_pim.services.examples.example_status");
	desk.log.calls[0].callback({ message: Object.assign({}, NOT_LOADED, { missing_items: ["EXAMPLE-GLOVE-S"] }) });
	const body = dialog.fields_dict.body.$wrapper;
	assert.match(body.content, /these example Items have to be in ERPNext:<\/p>|ERPNext: EXAMPLE-GLOVE-S/);
	assert.match(body.content, /The PIM does not create Items/);
	assert.doesNotMatch(body.content, /pim-examples-load/);
	body.handlers[".pim-examples-items"]();
	assert.deepEqual(desk.log.downloads, [{ filename: "pim_example_items.csv", text: NOT_LOADED.items_csv }]);
});

test("one click loads the examples, and removing asks first", () => {
	const desk = services({ creatable: MANAGER });
	const list = listview();
	const dialog = api.openExamples(list, desk);
	desk.log.calls[0].callback({ message: NOT_LOADED });
	const body = dialog.fields_dict.body.$wrapper;
	assert.match(body.content, /pim-examples-load/);

	body.handlers[".pim-examples-load"]();
	assert.equal(desk.log.calls[1].method, "cetech_pim.services.examples.load_examples");
	desk.log.calls[1].callback({ message: { loaded: true, products: ["example_work_gloves", "example_heavy_duty_gloves"] } });
	assert.deepEqual(desk.log.alerts, ["Example products loaded"]);
	assert.equal(list.refreshes, 1);
	assert.match(body.content, /The example products are loaded\./);
	assert.match(body.content, /<li>example_work_gloves<\/li>/);
	assert.match(body.content, /PIM-990001/);

	body.handlers[".pim-examples-remove"]();
	assert.match(desk.log.confirms[0], /Remove the example products/);
	assert.equal(desk.log.calls[2].method, "cetech_pim.services.examples.remove_examples");
	desk.log.calls[2].callback({ message: { removed: 21, status: NOT_LOADED } });
	assert.deepEqual(desk.log.alerts, ["Example products loaded", "Example products removed"]);
	assert.match(body.content, /pim-examples-load/);
	assert.equal(list.refreshes, 2);
});

test("saying no keeps the examples", () => {
	const desk = services({ creatable: MANAGER, confirm: false });
	const dialog = api.openExamples(listview(), desk);
	desk.log.calls[0].callback({ message: { loaded: true, products: ["example_work_gloves"] } });
	dialog.fields_dict.body.$wrapper.handlers[".pim-examples-remove"]();
	assert.equal(desk.log.calls.length, 1);
});

test("with the tick, the check and its import ask for changes and the report lists each one", () => {
	const desk = services();
	const list = listview();
	const dialog = api.open(list, desk);
	const tick = dialog.options.fields.find((field) => field.fieldname === "change");
	assert.equal(tick.fieldtype, "Check");
	assert.equal(tick.label, "Also change products that are already in the PIM");
	assert.match(tick.description, /An empty cell changes nothing\./);
	dialog.state.family = "paint";
	dialog.state.sheet = "/private/files/paint.xlsx";
	dialog.state.change = 1;
	dialog.options.primary_action();
	const check = desk.log.calls[0];
	assert.deepEqual(check.args, { product_family: "paint", file_url: "/private/files/paint.xlsx", change: 1 });
	check.callback({
		message: {
			saved: false,
			change: true,
			ok: true,
			problems: [],
			counts: { products: 2, products_in_order: 2, new_products: 0, changed_products: 1, items: 0, offers: 0 },
			products: [
				{
					product_name: "Matt Paint",
					ok: true,
					existing: true,
					message: "Already in the PIM. The import would change:",
					changes: [
						{ label: "Brand", before: "Azar", after: "Leyland <b>" },
						{ label: "Coats", before: "", after: "3" },
					],
					lines: [],
				},
				{
					product_name: "Silk Paint",
					ok: true,
					existing: true,
					message: "Already in the PIM. The sheet changes none of its details.",
					changes: [],
					lines: [],
				},
			],
		},
	});
	const report = dialog.fields_dict.report.$wrapper.content;
	assert.match(report, /Ready to import: 2 of 2 products \(0 new, 1 to change, 0 items, 0 offers\)\./);
	assert.match(report, /<li>Brand: Leyland &lt;b&gt; <span class='text-muted'>\(was Azar\)<\/span><\/li>/);
	assert.match(report, /<li>Coats: 3 <span class='text-muted'>\(was empty\)<\/span><\/li>/);
	assert.equal((report.match(/pim-import-changes/g) || []).length, 1);
	// The import is asked for with the tick the check had, whatever the box says by then.
	dialog.state.change = 0;
	dialog.secondary.action();
	const run = desk.log.calls[1];
	assert.equal(run.method, "cetech_pim.services.product_import.import_sheet");
	assert.deepEqual(run.args, { product_family: "paint", file_url: "/private/files/paint.xlsx", change: 1 });
	run.callback({
		message: {
			saved: true,
			change: true,
			ok: true,
			problems: [],
			counts: { products: 2, products_in_order: 2, new_products: 0, changed_products: 1, items: 0, offers: 0 },
			products: [],
		},
	});
	assert.match(dialog.fields_dict.report.$wrapper.content, /Saved: 2 of 2 products \(0 new, 1 changed, 0 items, 0 offers\)\./);
});

test("a product refused as a whole says why once, not once for each of its lines", () => {
	const refused = {
		saved: false,
		problems: [],
		counts: { products: 1, products_in_order: 0, products_with_problems: 1, new_products: 0, items: 0, offers: 0 },
		products: [
			{
				product_name: "Matt Paint",
				ok: false,
				message: "Reopen this record to Enrichment before changing reviewed information.",
				lines: [
					{ line: 2, ok: false, message: "" },
					{ line: 3, ok: false, message: "" },
				],
			},
		],
	};
	const html = api.reportHtml(refused);
	assert.match(html, /Left out/);
	assert.match(html, /Reopen this record to Enrichment/);
	assert.doesNotMatch(html, /Line 2/);
	assert.doesNotMatch(html, /not saved/);
	// Without a reason for the product, its lines are still named.
	refused.products[0].message = "";
	assert.match(api.reportHtml(refused), /Line 2: not saved/);
});

test("a long sheet checked with the tick is imported with it", () => {
	const desk = services({ longSheets: true });
	const dialog = api.open(listview(), desk);
	// On opening: the report of a long check made earlier, with the tick.
	desk.log.calls[0].callback({
		message: {
			job: "j9",
			state: "done",
			saved: false,
			change: true,
			product_family: "paint",
			file_url: "/private/files/long.xlsx",
			result: {
				saved: false,
				change: true,
				ok: true,
				problems: [],
				counts: { products: 1, products_in_order: 1, new_products: 0, changed_products: 1, items: 0, offers: 0 },
				products: [],
			},
		},
	});
	dialog.secondary.action();
	const run = desk.log.calls[1];
	assert.equal(run.method, "cetech_pim.services.product_import.import_sheet");
	assert.deepEqual(run.args, { product_family: "paint", file_url: "/private/files/long.xlsx", change: 1 });
});

test("a check needs the sheet, reports, and only then offers the import", () => {
	const desk = services();
	const list = listview();
	const dialog = api.open(list, desk);
	dialog.state.family = "paint";
	dialog.options.primary_action();
	assert.deepEqual(desk.log.messages, ["Upload the filled sheet first."]);
	assert.equal(desk.log.calls.length, 0);

	dialog.state.sheet = "/private/files/paint.csv";
	dialog.options.primary_action();
	const check = desk.log.calls[0];
	assert.equal(check.method, "cetech_pim.services.product_import.check_sheet");
	assert.deepEqual(check.args, { product_family: "paint", file_url: "/private/files/paint.csv" });
	assert.equal(dialog.secondary.hidden, true);
	check.callback({ message: CHECKED });

	const report = dialog.fields_dict.report.$wrapper.content;
	assert.match(report, /Ready to import: 1 of 2 products \(1 new, 2 items, 2 offers\)\./);
	assert.match(report, /1 product has a problem and would be left out\./);
	assert.match(report, /Nothing has been saved yet\./);
	assert.match(report, /Matt &lt;b&gt;Paint&lt;\/b&gt;/);
	assert.match(report, /Line 5 \(P-4\): Colour: Purple is not one of the choices/);
	assert.doesNotMatch(report, /Line 2 /);
	assert.equal(dialog.secondary.hidden, false);
	assert.equal(dialog.secondary.label, "Import 1 product");
	assert.equal(list.refreshes, 0);

	dialog.secondary.action();
	const run = desk.log.calls[1];
	assert.equal(run.method, "cetech_pim.services.product_import.import_sheet");
	run.callback({ message: Object.assign({}, CHECKED, { saved: true }) });
	assert.match(dialog.fields_dict.report.$wrapper.content, /Saved: 1 of 2 products/);
	assert.match(dialog.fields_dict.report.$wrapper.content, /1 product has a problem and was left out\. Nothing of it was saved\./);
	assert.equal(dialog.secondary.hidden, true);
	assert.equal(list.refreshes, 1);
});

// ---- the same product twice (D73)

const TWINS = [
	{ line: 2, product_name: "Claw-Hammer <16 oz>", looks_like: [{ product: "PIM-PM-00007", item: "", line: null, label: "Claw Hammer 16oz", why: "Same name", code: "PIM-000123", kind: "Hand tools" }] },
	{
		line: 9,
		product_name: "claw hammer, 16OZ",
		looks_like: [
			{ product: "PIM PM/8", item: "", line: null, label: "Claw Hammer $& 16oz", why: "Same brand and model number", code: "", kind: "" },
			{ product: "", item: "", line: 2, label: "Claw-Hammer <16 oz>", why: "Same name", code: "", kind: "" },
		],
	},
];

test("a check lists the new products that may be there already, and offers the import all the same", () => {
	const desk = services();
	const dialog = api.open(listview(), desk);
	dialog.state.family = "paint";
	dialog.state.sheet = "/private/files/paint.csv";
	dialog.options.primary_action();
	desk.log.calls[0].callback({ message: Object.assign({}, CHECKED, { twins: TWINS }) });
	const report = dialog.fields_dict.report.$wrapper.content;
	assert.match(report, /2 new products may be in the PIM already, or twice in this sheet\. Look at them before you import\./);
	// A product the PIM has opens beside the report, by its code and name, with why and its kind.
	assert.match(report, /<li>Line 2, Claw-Hammer &lt;16 oz&gt;: looks like <a href='\/desk\/pim-product-model\/PIM-PM-00007' target='_blank' rel='noopener' style='text-decoration:underline'>PIM-000123, Claw Hammer 16oz<\/a>, which the PIM has \(Same name, Hand tools\)<\/li>/);
	// Another line of the same sheet is named by its line. Names are only ever text.
	assert.match(report, /<li>Line 9, claw hammer, 16OZ: looks like <a href='\/desk\/pim-product-model\/PIM%20PM%2F8' [^>]*>Claw Hammer \$&amp; 16oz<\/a>, which the PIM has \(Same brand and model number\); line 2 of this sheet, Claw-Hammer &lt;16 oz&gt; \(Same name\)<\/li>/);
	assert.match(report, /write its name in the sheet exactly as it stands here and check again/);
	assert.match(report, /If it is a different product, import as it is\. Nothing is left out because of this list\./);
	// It comes under the count and above the products, and holds nothing up.
	assert.ok(report.indexOf("Ready to import") < report.indexOf("pim-import-twins"));
	assert.ok(report.indexOf("pim-import-twins") < report.indexOf("indicator-pill"));
	assert.equal(dialog.secondary.hidden, false);
	assert.equal(dialog.secondary.label, "Import 1 product");
});

test("one likely twin reads as one, and a check without any says nothing of them", () => {
	assert.match(api.twinsHtml(TWINS.slice(0, 1)), /^<div class='pim-import-twins'><p><b>1 new product may be in the PIM already, or twice in this sheet\. Look at it before you import\.<\/b>/);
	assert.equal(api.twinsHtml([]), "");
	assert.equal(api.twinsHtml(undefined), "");
	assert.doesNotMatch(api.reportHtml(Object.assign({}, CHECKED, { twins: [] })), /pim-import-twins/);
	// The report of an import, and one made before this version, have no list at all.
	assert.doesNotMatch(api.reportHtml(Object.assign({}, CHECKED, { saved: true })), /pim-import-twins/);
});

const LONG = { job: "j1", saved: false, product_family: "paint", file_url: "/private/files/long.xlsx", lines: 400, done: 0, total: 0 };

test("a long sheet is followed in the background until its report is there", () => {
	const desk = services();
	const list = listview();
	const dialog = api.open(list, desk);
	dialog.state.family = "paint";
	dialog.state.sheet = "/private/files/long.xlsx";
	dialog.options.primary_action();
	// The server answers with where the sheet stands, not with a report.
	desk.log.calls[0].callback({ message: Object.assign({ state: "waiting" }, LONG) });
	const report = dialog.fields_dict.report.$wrapper;
	assert.match(report.content, /This sheet has 400 lines, so the PIM works on it in the background\. It has not started yet\./);
	assert.match(report.content, /You can close this window\./);
	assert.equal(dialog.secondary.hidden, true);
	assert.equal(desk.log.waits.length, 1);
	assert.equal(desk.log.waits[0].wait, 2000);

	// While it is being worked on, a second check is not started.
	dialog.options.primary_action();
	assert.deepEqual(desk.log.messages, ["A long sheet of yours is still being worked on. Wait until it has finished."]);
	assert.equal(desk.log.calls.length, 1);

	desk.log.waits[0].work();
	const asked = desk.log.calls[1];
	assert.equal(asked.method, STATE);
	assert.deepEqual(asked.args, { job: "j1" });
	assert.match(api.progressHtml(Object.assign({}, LONG, { state: "running" })), /It is reading the sheet/);
	asked.callback({ message: Object.assign({}, LONG, { state: "running", done: 12, total: 85 }) });
	assert.match(report.content, /Checking in the background: 12 of 85 products done\./);
	assert.equal(desk.log.waits.length, 2);

	desk.log.waits[1].work();
	desk.log.calls[2].callback({ message: Object.assign({}, LONG, { state: "done", result: CHECKED }) });
	assert.match(report.content, /Ready to import: 1 of 2 products/);
	assert.equal(desk.log.waits.length, 2);
	assert.equal(dialog.secondary.label, "Import 1 product");
	assert.equal(dialog.secondary.hidden, false);

	// The import is of the sheet that was checked, and is followed the same way.
	dialog.state.sheet = "";
	dialog.secondary.action();
	const run = desk.log.calls[3];
	assert.equal(run.method, "cetech_pim.services.product_import.import_sheet");
	assert.deepEqual(run.args, { product_family: "paint", file_url: "/private/files/long.xlsx" });
	run.callback({ message: Object.assign({}, LONG, { job: "j2", saved: true, state: "running", done: 1, total: 1 }) });
	assert.match(report.content, /Importing in the background: 1 of 1 product done\./);
	desk.log.waits[2].work();
	desk.log.calls[4].callback({
		message: Object.assign({}, LONG, { job: "j2", saved: true, state: "done", result: Object.assign({}, CHECKED, { saved: true }) }),
	});
	assert.match(report.content, /Saved: 1 of 2 products/);
	assert.equal(list.refreshes, 1);
});

test("a long sheet that stopped says so, and a closed window stops asking", () => {
	const desk = services();
	const dialog = api.open(listview(), desk);
	dialog.state.family = "paint";
	dialog.state.sheet = "/private/files/long.xlsx";
	dialog.options.primary_action();
	desk.log.calls[0].callback({ message: Object.assign({ state: "running" }, LONG, { done: 3, total: 9 }) });
	desk.log.waits[0].work();
	desk.log.calls[1].callback({ message: Object.assign({}, LONG, { state: "failed", message: "The check stopped before the end. <Nothing> was saved." }) });
	const report = dialog.fields_dict.report.$wrapper;
	assert.match(report.content, /text-danger'>The check stopped before the end\. &lt;Nothing&gt; was saved\./);
	assert.equal(desk.log.waits.length, 1);
	// After that a new check can be started.
	dialog.options.primary_action();
	assert.equal(desk.log.calls.length, 3);

	desk.log.calls[2].callback({ message: Object.assign({ state: "running" }, LONG, { done: 1, total: 9 }) });
	dialog.display = false;
	desk.log.waits[1].work();
	assert.equal(desk.log.calls.length, 3);
});

test("opening the import shows a long sheet started earlier", () => {
	const desk = services({ longSheets: true });
	const dialog = api.open(listview(), desk);
	const first = desk.log.calls[0];
	assert.equal(first.method, STATE);
	assert.deepEqual(first.args, {});
	// Finished while the window was closed: its report, and the import of that same sheet.
	first.callback({ message: Object.assign({}, LONG, { state: "done", result: CHECKED }) });
	const report = dialog.fields_dict.report.$wrapper;
	assert.match(report.content, /This is the report of the long sheet you started earlier\./);
	assert.match(report.content, /Ready to import: 1 of 2 products/);
	// The family box is left, so that its list of choices does not cover the report.
	assert.equal(desk.log.unfocused, 1);
	dialog.secondary.action();
	assert.deepEqual(desk.log.calls[1].args, { product_family: "paint", file_url: "/private/files/long.xlsx" });

	// Still being worked on: it is followed.
	const other = services({ longSheets: true });
	const again = api.open(listview(), other);
	other.log.calls[0].callback({ message: Object.assign({}, LONG, { state: "running", done: 40, total: 85 }) });
	assert.match(again.fields_dict.report.$wrapper.content, /Checking in the background: 40 of 85 products done\./);
	assert.equal(other.log.waits.length, 1);

	// Nothing started earlier: nothing is shown.
	const none = services({ longSheets: true });
	const plain = api.open(listview(), none);
	none.log.calls[0].callback({ message: { state: "none" } });
	assert.equal(plain.fields_dict.report.$wrapper.content, "");
	assert.equal(none.log.waits.length, 0);
});

test("a long report lists only the products there is something to say about", () => {
	const quiet = (n) => ({ product_name: "Quiet " + n, ok: true, message: "", lines: [{ line: n, ok: true, message: "" }] });
	const products = [];
	for (let n = 1; n <= 30; n++) products.push(quiet(n));
	products.push({ product_name: "Wrong", ok: false, message: "Left out.", lines: [{ line: 40, ok: false, message: "Colour: Purple is not one of the choices." }] });
	products.push({ product_name: "Remarked", ok: true, message: "", lines: [{ line: 41, ok: true, message: "This pack is already offered (PIM-000002)." }] });
	const counts = { products: 32, products_in_order: 31, products_with_problems: 1, new_products: 31, items: 31, offers: 31 };
	const checked = api.reportHtml({ saved: false, counts, products });
	assert.match(checked, /30 products are ready without a remark and are not listed\./);
	assert.doesNotMatch(checked, /Quiet 1</);
	assert.match(checked, /Wrong/);
	assert.match(checked, /Remarked/);
	assert.match(api.reportHtml({ saved: true, counts, products }), /30 products were saved without a remark and are not listed\./);
	// A short report lists every product, as before.
	const short = api.reportHtml({ saved: false, counts, products: products.slice(0, 20) });
	assert.match(short, /Quiet 20/);
	assert.doesNotMatch(short, /not listed/);
	const single = [quiet(1)].concat(new Array(20).fill(products[30]));
	assert.match(api.reportHtml({ saved: false, counts, products: single }), /1 product is ready without a remark and is not listed\./);
	assert.match(api.reportHtml({ saved: true, counts, products: single }), /1 product was saved without a remark and is not listed\./);
});

test("numbers read with the right form of the word", () => {
	const one = { saved: false, counts: { products: 1, products_in_order: 1, new_products: 1, items: 1, offers: 1 } };
	assert.equal(
		api.summaryText(one),
		"Ready to import: 1 of 1 product (1 new, 1 item, 1 offer). Nothing has been saved yet."
	);
	const many = { saved: true, counts: { products: 5, products_in_order: 2, products_with_problems: 3, new_products: 2, items: 0, offers: 7 } };
	assert.equal(
		api.summaryText(many),
		"Saved: 2 of 5 products (2 new, 0 items, 7 offers). 3 products have problems and were left out. Nothing of them was saved."
	);
	assert.match(
		api.summaryText(Object.assign({}, many, { saved: false })),
		/3 products have problems and would be left out\. Nothing has been saved yet\./
	);
	assert.match(api.reportHtml({ saved: false, counts: {}, products: [{ product_code: "a", product_name: "A", ok: true, lines: [] }] }), />Ready</);
});

test("a sheet that cannot be started shows its problem and offers no import", () => {
	const desk = services();
	const dialog = api.open(listview(), desk);
	dialog.state.family = "paint";
	dialog.state.sheet = "/private/files/wrong.csv";
	dialog.options.primary_action();
	desk.log.calls[0].callback({
		message: { saved: false, problems: ["These headings are not in the sheet for Paint: Price."], products: [], counts: { lines: 0, products: 0 } },
	});
	assert.match(dialog.fields_dict.report.$wrapper.content, /text-danger'>These headings are not in the sheet/);
	assert.equal(dialog.secondary.hidden, true);
});

test("the product list loads the import script and mounts it", () => {
	const root = path.join(__dirname, "..", "..");
	const hooks = fs.readFileSync(path.join(root, "hooks.py"), "utf8");
	// The product list loads this script first; the Google category and write-up scripts come after it.
	assert.match(hooks, /"PIM Product Model": \[?\s*"public\/js\/pim_product_import\.js"/);
	assert.ok(fs.existsSync(path.join(root, "public", "js", "pim_product_import.js")));
	const list = fs.readFileSync(
		path.join(root, "pim", "doctype", "pim_product_model", "pim_product_model_list.js"),
		"utf8"
	);
	assert.match(list, /window\.pimProductImport\.mount\(listview\)/);
});
