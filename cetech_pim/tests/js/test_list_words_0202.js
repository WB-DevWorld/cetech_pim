// 0.20.2: lists in staff words (checker's W47 and W49, 4 Dec 2026).
// The empty runs list read "No PIM AI Run created"; the names list opened from a specification's
// button read "No PIM Name Translation found" and "Add PIM Name Translation", and its Record filter
// showed the specification's code.

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

global.frappe = { listview_settings: {}, ui: { form: { on() {} } } };
// Frappe's __ fills in {0}, {1}; the context argument does not change English.
global.__ = function (text, args) {
	return String(text).replace(/\{(\d+)\}/g, (all, index) => (args && args[index] !== undefined ? args[index] : all));
};

const words = require("../../public/js/pim_list_words.js");
const names = require("../../public/js/pim_name_translations.js");
const root = path.join(__dirname, "..", "..");

// As Frappe's empty_state writes it: the title is the whole text of one element.
function emptyState(title, description) {
	return (
		'<div class="flex flex-col"><div class="flex size-11"><svg></svg></div><div class="flex flex-col items-center gap-1">' +
		`<div class="text-base-medium text-ink-gray-8">${title}</div>` +
		`<div class="text-p-sm text-ink-gray-5 max-w-sm">${description}</div></div></div>`
	);
}

// The Add button as Frappe 16 dresses it: a full label and a short one for small screens.
function addButton(label) {
	const elements = [
		{ textContent: label, children: [] },
		{ textContent: "Add", children: [] },
	];
	const attrs = {};
	return {
		elements,
		attrs,
		find(selector) {
			assert.equal(selector, "*");
			return { each: (fn) => elements.forEach((element) => fn.call(element)) };
		},
		attr(name, value) {
			attrs[name] = value;
		},
	};
}

function listview(doctype, filtered) {
	const button = addButton(`Add ${doctype}`);
	let drawn = 0;
	return {
		doctype,
		page: { btn_primary: button },
		button,
		get_no_result_message() {
			drawn += 1;
			return filtered
				? emptyState(`No ${doctype} found`, "Clear the filters to see all records.")
				: emptyState(`No ${doctype} created`, "The line under the title.");
		},
		set_primary_action() {
			button.elements[0].textContent = `Add ${doctype}`;
		},
		drawn: () => drawn,
	};
}

test("the empty runs list says no write-up run yet, and keeps its line", () => {
	assert.equal(typeof frappe.listview_settings["PIM AI Run"].onload, "function");
	const list = listview("PIM AI Run", false);
	assert.equal(frappe.listview_settings["PIM AI Run"].onload(list), true);
	const html = list.get_no_result_message();
	assert.match(html, />No write-up run yet</);
	assert.doesNotMatch(html, /PIM AI Run/);
	assert.match(html, />The line under the title\.</);
	assert.match(listview("PIM AI Run", true).get_no_result_message(), /PIM AI Run found/);
	const filtered = listview("PIM AI Run", true);
	words.dress(filtered);
	assert.match(filtered.get_no_result_message(), />No write-up run found</);
});

test("the runs list's line names the instructions as the run page does, not a prompt", () => {
	const meta = JSON.parse(fs.readFileSync(path.join(root, "pim", "doctype", "pim_ai_run", "pim_ai_run.json"), "utf8"));
	assert.equal(
		meta.description,
		"Each run shows which instructions were used, the provider and model, who started it and when, the tokens and the cost, and what came of each product. The PIM writes it; nobody changes it."
	);
	assert.doesNotMatch(meta.description, /prompt/);
});

test("the names list: empty line and Add button in staff words, dressed once", () => {
	const list = listview("PIM Name Translation", true);
	names.listSettings.onload(list);
	assert.match(list.get_no_result_message(), />No name in another language yet</);
	assert.equal(list.button.elements[0].textContent, "Add a name in another language");
	assert.equal(list.button.elements[1].textContent, "Add");
	assert.equal(list.button.attrs["data-label"], "Add a name in another language");
	// A selection cleared: Frappe draws its button again, and the words follow.
	list.set_primary_action();
	assert.equal(list.button.elements[0].textContent, "Add a name in another language");
	// Every refresh dresses again; the methods are wrapped only once.
	const wrapped = list.get_no_result_message;
	names.listSettings.refresh(list);
	assert.equal(list.get_no_result_message, wrapped);
	assert.match(list.get_no_result_message(), />No name in another language yet</);
});

test("another list is left as Frappe has it", () => {
	// 0.20.4 dresses the product list too (test_list_titles_0204.js); the item list is not dressed.
	const list = listview("PIM SKU", false);
	assert.equal(words.dress(list), false);
	assert.match(list.get_no_result_message(), />No PIM SKU created</);
	assert.equal(words.retitle(42, "PIM AI Run"), 42);
});

test("the Record filter shows the record's name: it links to the record type chosen in Name Of", () => {
	const shown = [];
	const record = {
		df: { fieldname: "record_name", options: "record_type" },
		get_value: () => "check_material",
		set_formatted_input(value) {
			shown.push([this.df.get_options(), value]);
		},
	};
	const kind = { get_input_value: () => "PIM Attribute" };
	const list = { doctype: "PIM Name Translation", page: { fields_dict: { record_type: kind, record_name: record } } };
	assert.equal(names.dressRecordFilter(list), true);
	// Frappe looks the name up for the record type the box links to, and keeps the code as the value.
	assert.deepEqual(shown, [["PIM Attribute", "check_material"]]);
	const own = record.df.get_options;
	names.dressRecordFilter(list);
	assert.equal(record.df.get_options, own);
	// Nothing chosen in Name Of: the box links to nothing, as Frappe would have it.
	kind.get_input_value = () => "";
	assert.equal(record.df.get_options(), "");
	// An empty Record filter is not looked up.
	record.get_value = () => "";
	shown.length = 0;
	names.dressRecordFilter(list);
	assert.deepEqual(shown, []);
	assert.equal(names.dressRecordFilter({ page: { fields_dict: {} } }), false);
});

test("both lists load the words script, the names list before its own", () => {
	const hooks = fs.readFileSync(path.join(root, "hooks.py"), "utf8");
	const listJs = hooks.split("doctype_list_js")[1];
	assert.match(listJs, /"PIM AI Run": "public\/js\/pim_list_words\.js"/);
	assert.match(
		listJs,
		/"PIM Name Translation": \["public\/js\/pim_list_words\.js", "public\/js\/pim_name_translations\.js"\]/
	);
});
