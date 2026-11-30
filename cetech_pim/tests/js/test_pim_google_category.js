const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const registered = [];
global.frappe = {
	session: { user: "editor@example.com" },
	user_roles: ["PIM Editor"],
	ui: {
		form: {
			on(doctype, events) {
				registered.push({ doctype: doctype, events: events });
			},
		},
	},
	call() {
		throw new Error("unexpected desk call");
	},
};
global.__ = function (text) {
	return text;
};

const api = require("../../public/js/pim_google_category.js");
const root = path.join(__dirname, "..", "..");

function services(user, calls, messages) {
	return {
		user: () => user,
		call: (options) => {
			calls.push(options);
		},
		msgprint: (options) => messages.push(options),
		confirm: (message, yes) => {
			messages.push({ confirm: message });
			yes();
		},
		alert: (message) => messages.push({ alert: message }),
	};
}

function form(doc, extra) {
	const buttons = [];
	return Object.assign(
		{
			doc: doc,
			buttons: buttons,
			reloaded: 0,
			is_new: () => false,
			is_dirty: () => false,
			add_custom_button(label, handler, group) {
				buttons.push({ label: label, handler: handler, group: group });
			},
			reload_doc() {
				this.reloaded += 1;
			},
		},
		extra || {}
	);
}

const editor = { name: "editor@example.com", roles: ["PIM Editor"] };
const reviewer = { name: "reviewer@example.com", roles: ["PIM Reviewer"] };
const proposed = { name: "PIM-PM-00001", google_category: "1167", google_category_state: "Proposed" };

test("the form steps are bound once, to the product form and to the category form", () => {
	assert.deepEqual(
		registered.map((row) => row.doctype),
		["PIM Product Model", "PIM Category"]
	);
	for (const row of registered) {
		assert.equal(typeof row.events.refresh, "function");
		// Choosing another Google category shows its French path at once.
		assert.equal(typeof row.events.google_category, "function");
	}
	// Loaded a second time (the list, then the form), it does not bind a second step.
	delete require.cache[require.resolve("../../public/js/pim_google_category.js")];
	require("../../public/js/pim_google_category.js");
	assert.equal(registered.length, 2);
});

// W31: once chosen, the French path is in the line under the box, above the box's own words.
function pathForm(doctype, doc) {
	const set = [];
	return {
		doctype: doctype,
		doc: doc,
		set: set,
		set_df_property(fieldname, property, value) {
			set.push({ fieldname, property, value });
		},
	};
}

function pathServices(paths, asked) {
	return {
		baseDescription: (doctype, fieldname) => doctype + " line for " + fieldname + ".",
		frenchPath: (category, done) => {
			asked.push(category);
			done(paths[category] || "");
		},
	};
}

test("a chosen Google category shows its path in French under the box, on a product and on a category", () => {
	const paths = { 499676: "Entreprise et industrie > Équipement de protection" };
	for (const doctype of ["PIM Product Model", "PIM Category"]) {
		const asked = [];
		const frm = pathForm(doctype, { google_category: "499676" });
		assert.equal(api.showFrenchPath(frm, pathServices(paths, asked)), true);
		assert.deepEqual(asked, ["499676"]);
		assert.deepEqual(frm.set, [
			{
				fieldname: "google_category",
				property: "description",
				value:
					"In French: Entreprise et industrie &gt; Équipement de protection<br>" +
					doctype +
					" line for google_category.",
			},
		]);
	}
	assert.equal(api.frenchPathLine("Maison"), "In French: Maison");
});

test("an empty box, or a category with no French path, keeps only the box's own line", () => {
	const empty = pathForm("PIM Product Model", { google_category: "" });
	const asked = [];
	assert.equal(api.showFrenchPath(empty, pathServices({}, asked)), false);
	assert.deepEqual(asked, []);
	assert.deepEqual(empty.set, [
		{ fieldname: "google_category", property: "description", value: "PIM Product Model line for google_category." },
	]);
	const noFrench = pathForm("PIM Category", { google_category: "1167" });
	api.showFrenchPath(noFrench, pathServices({}, []));
	assert.equal(noFrench.set[0].value, "PIM Category line for google_category.");
});

test("a path that arrives after the box was changed again is not shown", () => {
	const frm = pathForm("PIM Product Model", { google_category: "1167" });
	let answer = null;
	api.showFrenchPath(frm, {
		baseDescription: () => "Line.",
		frenchPath: (category, done) => {
			answer = done;
		},
	});
	frm.doc.google_category = "632";
	answer("Outils");
	assert.deepEqual(frm.set, []);
});

test("Confirm Google category is offered for a proposal, to an Editor or a Manager only", () => {
	assert.equal(api.confirmWanted(proposed, editor, false), true);
	assert.equal(api.confirmWanted(proposed, { name: "m@example.com", roles: ["PIM Manager"] }, false), true);
	assert.equal(api.confirmWanted(proposed, reviewer, false), false);
	assert.equal(api.confirmWanted(proposed, { name: "v@example.com", roles: ["PIM Viewer"] }, false), false);
	assert.equal(api.confirmWanted(proposed, { name: "Administrator", roles: [] }, false), true);
	assert.equal(api.confirmWanted(Object.assign({}, proposed, { google_category_state: "Confirmed" }), editor, false), false);
	assert.equal(api.confirmWanted({ name: "PIM-PM-00002" }, editor, false), false);
	assert.equal(api.confirmWanted(proposed, editor, true), false);
});

test("the button asks the server, and says it is confirmed only after the answer", () => {
	const calls = [];
	const messages = [];
	const frm = form(Object.assign({}, proposed));
	assert.equal(api.mountForm(frm, services(editor, calls, messages)), true);
	assert.deepEqual(
		frm.buttons.map((button) => button.label),
		["Confirm Google category"]
	);
	frm.buttons[0].handler();
	assert.equal(calls.length, 1);
	assert.equal(calls[0].method, "cetech_pim.services.google_categories.confirm_google_category");
	assert.equal(calls[0].type, "POST");
	assert.deepEqual(calls[0].args, { product: "PIM-PM-00001" });
	assert.equal(messages.length, 0);
	calls[0].callback({});
	assert.equal(messages.length, 0);
	assert.equal(frm.reloaded, 0);
	calls[0].callback({ message: { changed: true } });
	assert.deepEqual(messages, [{ alert: "Google category confirmed." }]);
	assert.equal(frm.reloaded, 1);
});

test("an unsaved product is saved first", () => {
	const calls = [];
	const messages = [];
	const frm = form(Object.assign({}, proposed), { is_dirty: () => true });
	api.confirmOne(frm, services(editor, calls, messages));
	assert.equal(calls.length, 0);
	assert.match(messages[0].message, /Save the product first/);
});

test("a Reviewer is offered nothing on the form or in the list", () => {
	const frm = form(Object.assign({}, proposed));
	assert.equal(api.mountForm(frm, services(reviewer, [], [])), false);
	assert.equal(frm.buttons.length, 0);
	const added = [];
	const listview = {
		page: {
			add_actions_menu_item: (label) => added.push(label),
			add_menu_item: (label) => added.push(label),
		},
	};
	assert.equal(api.mountList(listview, services(reviewer, [], [])), false);
	assert.deepEqual(added, []);
});

test("the list offers both steps to an Editor and sends the ticked products", () => {
	const calls = [];
	const messages = [];
	const actions = {};
	let refreshed = 0;
	let cleared = 0;
	const listview = {
		page: {
			add_actions_menu_item: (label, handler) => {
				actions[label] = handler;
			},
			add_menu_item: (label, handler) => {
				actions[label] = handler;
			},
		},
		get_checked_items: () => [{ name: "PIM-PM-00001" }, { name: "PIM-PM-00002" }],
		clear_checked_items: () => {
			cleared += 1;
		},
		refresh: () => {
			refreshed += 1;
		},
	};
	assert.equal(api.mountList(listview, services(editor, calls, messages)), true);
	assert.deepEqual(Object.keys(actions).sort(), [
		"Confirm Google categories",
		"Propose Google categories from the category map",
	]);
	actions["Confirm Google categories"]();
	assert.equal(calls[0].method, "cetech_pim.services.google_categories.confirm_google_categories");
	assert.deepEqual(calls[0].args, { products: ["PIM-PM-00001", "PIM-PM-00002"] });
	calls[0].callback({
		message: {
			counts: { confirmed: 1, already_confirmed: 0, left_out: 1 },
			rows: [
				{ product: "PIM-PM-00001", ok: true },
				{ product: "PIM-PM-00002", title: "Drill", ok: false, message: "Reopen this record to Enrichment before changing reviewed information." },
			],
		},
	});
	assert.match(messages[0].message, /1 Google category was confirmed\. 1 product was left out:/);
	assert.match(messages[0].message, /<li>Drill: Reopen this record/);
	assert.equal(cleared, 1);
	assert.equal(refreshed, 1);

	actions["Propose Google categories from the category map"]();
	assert.match(messages[1].confirm, /Nothing that a person confirmed is changed/);
	assert.equal(calls[1].method, "cetech_pim.services.google_categories.propose_from_category_map");
	calls[1].callback({ message: { proposed: 12, without: 1 } });
	assert.match(messages[2].message, /12 products were given a Google category from the category map, as a proposal\./);
	assert.match(messages[2].message, /1 product still has no Google category\./);
	assert.equal(refreshed, 2);
});

test("nothing ticked, or too many, is said before anything is sent", () => {
	const calls = [];
	const messages = [];
	api.confirmTicked({ get_checked_items: () => [] }, services(editor, calls, messages));
	assert.match(messages[0].message, /Tick the products/);
	const many = [];
	for (let index = 0; index < 101; index += 1) many.push({ name: "PIM-PM-" + index });
	api.confirmTicked({ get_checked_items: () => many }, services(editor, calls, messages));
	assert.match(messages[1].message, /Confirm at most 100 products in one step\. 101 are ticked\./);
	assert.equal(calls.length, 0);
});

test("the sentences agree with their numbers", () => {
	assert.deepEqual(api.confirmSummary({ confirmed: 2, already_confirmed: 1, left_out: 0 }), [
		"2 Google categories were confirmed.",
		"1 product's Google category was already confirmed.",
	]);
	assert.deepEqual(api.confirmSummary({}), ["Nothing was confirmed."]);
	assert.deepEqual(api.proposeSummary({ proposed: 1, without: 0 }), [
		"1 product was given a Google category from the category map, as a proposal.",
		"A person still confirms each proposal on the product, or with Actions > Confirm Google categories in this list.",
	]);
	const none = api.proposeSummary({ proposed: 0, without: 3 });
	assert.match(none[0], /^No product was given a Google category/);
	assert.equal(none[1], "3 products still have no Google category.");
});

test("the product form and list load the script", () => {
	const hooks = fs.readFileSync(path.join(root, "hooks.py"), "utf8");
	// Each list names the PIM's own script first and the Google category script after it (other scripts may follow).
	assert.match(hooks, /"PIM Product Model": \[\s*"public\/js\/pim_product_quality\.js",\s*"public\/js\/pim_google_category\.js"/);
	assert.match(hooks, /"PIM Product Model": \[\s*"public\/js\/pim_product_import\.js",\s*"public\/js\/pim_google_category\.js"/);
	const list = fs.readFileSync(path.join(root, "pim", "doctype", "pim_product_model", "pim_product_model_list.js"), "utf8");
	assert.match(list, /window\.pimGoogleCategory\.mountList\(listview\)/);
	// The category form loads it too, for the French path under the category map's box.
	assert.match(hooks, /"PIM Category": "public\/js\/pim_google_category\.js"/);
});

test("the line under the product's Google Category says who confirms a proposal (W26)", () => {
	const meta = JSON.parse(
		fs.readFileSync(path.join(root, "pim", "doctype", "pim_product_model", "pim_product_model.json"), "utf8")
	);
	const field = meta.fields.find((row) => row.fieldname === "google_category");
	assert.match(field.description, /is checked by a PIM Editor or Manager, who confirms it with the button Confirm Google category\./);
	const category = JSON.parse(
		fs.readFileSync(path.join(root, "pim", "doctype", "pim_category", "pim_category.json"), "utf8")
	);
	const map = category.fields.find((row) => row.fieldname === "google_category");
	assert.match(map.description, /a PIM Editor or Manager confirms it on the product\./);
	assert.doesNotMatch(map.description + field.description, /a person confirms/);
});
