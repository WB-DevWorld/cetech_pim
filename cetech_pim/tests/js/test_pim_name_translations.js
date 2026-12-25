const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const registered = [];
global.frappe = {
	ui: {
		form: {
			on(doctype, events) {
				registered.push({ doctype: doctype, events: events });
			},
		},
	},
};
global.__ = function (text) {
	return text;
};

const api = require("../../public/js/pim_name_translations.js");
const root = path.join(__dirname, "..", "..");

function form(doctype, name, isNew) {
	const buttons = [];
	return {
		doctype: doctype,
		doc: { name: name },
		buttons: buttons,
		is_new: () => !!isNew,
		add_custom_button(label, handler) {
			buttons.push({ label: label, handler: handler });
		},
	};
}

function services(canRead, routes) {
	return {
		canRead: () => canRead,
		setRoute: function () {
			routes.push(Array.prototype.slice.call(arguments));
		},
		routeOptions: (options) => routes.push({ options: options }),
	};
}

test("the step is bound once to each record that can be named, and to the name's own form", () => {
	assert.deepEqual(
		registered.map((row) => row.doctype),
		["PIM Attribute", "PIM Attribute Group", "PIM Attribute Option", "UOM", "PIM Sellable Offer", "PIM Name Translation"]
	);
	const own = registered[5].events;
	assert.equal(typeof own.refresh, "function");
	assert.equal(typeof own.record_type, "function");
	delete require.cache[require.resolve("../../public/js/pim_name_translations.js")];
	require("../../public/js/pim_name_translations.js");
	assert.equal(registered.length, 6);
});

// W29: Name Of shows the staff guide's words; what is stored stays the record type.
function nameForm(recordType) {
	const set = [];
	return {
		doctype: "PIM Name Translation",
		doc: { record_type: recordType },
		set: set,
		set_df_property(fieldname, property, value) {
			set.push({ fieldname, property, value });
		},
	};
}

const base = { baseDescription: () => "As a customer should read it on the store." };

test("Name Of offers specification, group, choice, unit and offer, and stores the record type", () => {
	assert.deepEqual(api.kindOptions(), [
		{ value: "PIM Attribute", label: "Specification" },
		{ value: "PIM Attribute Group", label: "Group of specifications" },
		{ value: "PIM Attribute Option", label: "Choice" },
		{ value: "UOM", label: "Unit" },
		{ value: "PIM Sellable Offer", label: "Offer" },
	]);
	const frm = nameForm("PIM Attribute");
	assert.equal(api.dressForm(frm, base), true);
	assert.deepEqual(frm.set[0], { fieldname: "record_type", property: "options", value: api.kindOptions() });
	// No record type name is shown: only the stored values carry them.
	assert.doesNotMatch(frm.set[0].value.map((option) => option.label).join(" "), /PIM |UOM/);
	assert.equal(api.kindWord("UOM"), "Unit");
	assert.equal(api.kindWord("PIM Sellable Offer"), "Offer");
	assert.equal(api.listSettings.formatters.record_type("PIM Attribute Option"), "Choice");
});

test("for an offer the form says before saving that its approved listings need approval again (W28)", () => {
	const offer = nameForm("PIM Sellable Offer");
	api.dressForm(offer, base);
	assert.deepEqual(offer.set[1], {
		fieldname: "translated_name",
		property: "description",
		value:
			"As a customer should read it on the store. This offer's approved listings in this language show this name: they need review and approval again after you save.",
	});
	const unit = nameForm("UOM");
	api.dressForm(unit, base);
	assert.equal(unit.set[1].value, "As a customer should read it on the store.");
});

test("the list's Name Of filter uses the same words and keeps the chosen value", () => {
	let refreshed = 0;
	const field = { df: { options: "\nPIM Attribute\nPIM Attribute Group\nPIM Attribute Option\nUOM\nPIM Sellable Offer" }, set_options(value) {
		refreshed += 1;
		assert.equal(value, undefined);
	} };
	assert.equal(api.dressFilter({ page: { fields_dict: { record_type: field } } }), true);
	assert.equal(refreshed, 1);
	assert.deepEqual(field.df.options[0], { value: "", label: "" });
	assert.deepEqual(field.df.options.slice(1), api.kindOptions());
	assert.equal(api.dressFilter({ page: { fields_dict: {} } }), false);
	assert.equal(api.listSettings.onload, api.dressList);
	assert.equal(api.listSettings.refresh, api.dressList);
});

test("the name's own form, its list and the five named forms load the script", () => {
	const hooks = fs.readFileSync(path.join(root, "hooks.py"), "utf8");
	const doctypeJs = hooks.split("doctype_list_js")[0];
	const listJs = hooks.split("doctype_list_js")[1];
	assert.match(doctypeJs, /"PIM Name Translation": "public\/js\/pim_name_translations\.js"/);
	assert.match(
		listJs,
		/"PIM Name Translation": \["public\/js\/pim_list_words\.js", "public\/js\/pim_name_translations\.js"\]/
	);
	const meta = JSON.parse(
		fs.readFileSync(path.join(root, "pim", "doctype", "pim_name_translation", "pim_name_translation.json"), "utf8")
	);
	const nameOf = meta.fields.find((row) => row.fieldname === "record_type");
	assert.equal(nameOf.description, "What is named: a specification, a group of specifications, a choice, a unit or an offer.");
});

test("a saved record offers its names in other languages and opens them", () => {
	const routes = [];
	const frm = form("PIM Attribute", "voltage");
	assert.equal(api.mount(frm, services(true, routes)), true);
	assert.deepEqual(
		frm.buttons.map((button) => button.label),
		["Names in other languages"]
	);
	frm.buttons[0].handler();
	assert.deepEqual(routes, [
		{ options: { record_type: "PIM Attribute", record_name: "voltage" } },
		["List", "PIM Name Translation"],
	]);
});

test("nothing is offered on a new record, to a login that may not read the names, or on another record", () => {
	assert.equal(api.mount(form("UOM", "Volt", true), services(true, [])), false);
	assert.equal(api.mount(form("PIM Sellable Offer", "PIM-OFFER-00001"), services(false, [])), false);
	assert.equal(api.mount(form("PIM Product Model", "PIM-PM-00001"), services(true, [])), false);
});

test("the five forms load the script", () => {
	const hooks = fs.readFileSync(path.join(root, "hooks.py"), "utf8");
	for (const doctype of ["PIM Attribute", "PIM Attribute Group", "PIM Attribute Option", "PIM Sellable Offer", "UOM"]) {
		assert.match(hooks, new RegExp('"' + doctype + '": \\[?"public/js/pim_name_translations\\.js"'));
	}
});

test("after a save that put approved listings out of date, the form says which, once (W28)", () => {
	const intros = [];
	const frm = nameForm("PIM Sellable Offer");
	frm.set_intro = (...given) => intros.push(given);
	frm.doc.__onload = { listings_out_of_date: "The approved listing Gloves - 1 pair uses the offer's name in this language, so it was approved, then changed." };
	api.dressForm(frm, base);
	assert.deepEqual(intros, [[frm.doc.__onload.listings_out_of_date, "orange"]]);
	// The record loaded afresh carries no such sentence: the line goes.
	frm.doc.__onload = {};
	api.dressForm(frm, base);
	assert.deepEqual(intros[1], []);
	// Nothing was shown, so nothing is taken away (another line at the top stays).
	api.dressForm(frm, base);
	assert.equal(intros.length, 2);
});
