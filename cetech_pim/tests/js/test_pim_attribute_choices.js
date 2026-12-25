"use strict";

const test = require("node:test");
const assert = require("node:assert/strict");
const choices = require("../../public/js/pim_attribute_choices.js");
const rows = require("../../public/js/pim_value_row.js");

test("only a specification picked from a list shows choices, each with its own link", () => {
	assert.ok(choices.hasChoices({ data_type: "Select" }) && choices.hasChoices({ data_type: "Multi Select" }));
	assert.ok(!choices.hasChoices({ data_type: "Text" }));
	const esc = (text) => String(text).replace(/</g, "&lt;");
	const html = choices.choicesHtml([{ name: "a b", option_label: "<Red>", enabled: 1 }, { name: "c", option_label: "Blue", enabled: 0 }], esc, (text) => text);
	assert.match(html, /pim-attribute-option\/a%20b">&lt;Red></);
	assert.match(html, /Blue \(switched off\)/);
	assert.match(choices.choicesHtml([], esc, (text) => text), /No choice yet/);
});

test("choosing the attribute opens the line, so that the box for its value is seen", () => {
	const opened = [];
	const line = { wrapper: { hasClass: () => false }, toggle_view: (show) => opened.push(show) };
	const frm = { fields_dict: { attribute_values: { grid: { grid_rows_by_docname: { r1: line } } } } };
	rows.openLine(frm, { name: "r1", parentfield: "attribute_values", attribute: "pieces" });
	rows.openLine(frm, { name: "r1", parentfield: "attribute_values", attribute: "" });
	assert.deepEqual(opened, [true]);
});
