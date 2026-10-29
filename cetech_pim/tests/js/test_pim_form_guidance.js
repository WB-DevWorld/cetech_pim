const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("fs");
const path = require("path");

const registered = {};
global.frappe = {
	ui: {
		form: {
			on(doctype, events) {
				registered[doctype] = events;
			},
		},
	},
	call() {
		throw new Error("unexpected call");
	},
};
global.__ = function (text) {
	return text;
};

const api = require("../../public/js/pim_form_guidance.js");
const root = path.join(__dirname, "..", "..");

function productForm() {
	const actions = [];
	return {
		doc: {
			product_family: "ux02a_r1_family",
			editorial_state: "Draft",
			attribute_values: [{ attribute: "ux02a_note", value_text: "kept" }],
		},
		actions,
		set_df_property() {},
		set_query(field, table, fn) {
			actions.push("query:" + field + ":" + table);
			if (typeof fn === "function") {
				fn(this.doc, "PIM Product Attribute Value", "row1");
			}
		},
		set_intro(html) {
			actions.push(html);
		},
		set_value() {
			throw new Error("guidance must not set a value");
		},
		save() {
			throw new Error("guidance must not save");
		},
		add_child() {
			throw new Error("guidance must not add a row");
		},
		is_new() {
			return false;
		},
	};
}

test("product guidance filters the picker and does not write the form", () => {
	const source = fs.readFileSync(path.join(root, "public", "js", "pim_form_guidance.js"), "utf8");
	assert.doesNotMatch(source, /set_value|frm\.save|add_child|grid\.remove|remove_all/);
	const frm = productForm();
	const methods = [];
	let specArgs;
	api.attachProduct(frm, {
		call(options) {
			methods.push(options.method);
			if (options.method.endsWith("read_specification_guidance")) {
				specArgs = options.args;
				options.callback({
					message: {
						missing: [
							{
								attribute: "voltage",
								attribute_name: '<img alt="x">',
								data_type: "Integer",
								enabled: 1,
							},
						],
						reason: "There is no safe empty placeholder.",
					},
				});
				return;
			}
			options.callback({ message: { lines: ["You can keep editing this working copy."] } });
		},
	});
	assert.deepEqual(methods, [
		"cetech_pim.services.form_guidance.read_specification_guidance",
		"cetech_pim.services.form_guidance.read_review_guidance",
	]);
	assert.ok(frm.actions.some((item) => item === "query:attribute:attribute_values"));
	assert.ok(frm.actions.some((item) => item === "query:value_option:attribute_values"));
	const intro = frm.actions.find((item) => String(item).includes("specification"));
	assert.match(intro, /does not remove specification rows/);
	assert.match(intro, /&lt;img alt=&quot;x&quot;&gt;/);
	assert.doesNotMatch(intro, /<img/);
	const sent = JSON.parse(specArgs.value_rows);
	assert.equal(sent[0].attribute, "ux02a_note");
	assert.equal(sent[0].value_text, "kept");
	assert.equal(Object.prototype.hasOwnProperty.call(sent[0], "value_integer"), false);
});

test("sent specification rows are the current values only", () => {
	const rows = api.valueRows({
		attribute_values: [{ attribute: "note", value_integer: 0, value_boolean: 0, ignored: "no" }],
	});
	assert.equal(rows[0].value_integer, 0);
	assert.equal(rows[0].value_boolean, 0);
	assert.equal(rows[0].ignored, undefined);
});

test("listing guidance asks for status without saving", () => {
	const frm = productForm();
	frm.doc = { name: "PIM-LIST-00001", editorial_state: "Approved" };
	const methods = [];
	api.attachListing(frm, {
		call(options) {
			methods.push(options.method);
			if (options.method.endsWith("read_review_guidance")) {
				options.callback({ message: { lines: ["Reopen sends this approved record back to Enrichment."] } });
				return;
			}
			options.callback({
				message: {
					lines: [
						"This listing's own approval is current.",
						"Combined preparation is not allowed.",
					],
				},
			});
		},
	});
	assert.deepEqual(methods, [
		"cetech_pim.services.form_guidance.read_review_guidance",
		"cetech_pim.services.form_guidance.read_listing_status",
	]);
	const intro = frm.actions.find((item) => String(item).includes("Combined preparation"));
	assert.match(intro, /Reopen/);
	assert.match(intro, /Combined preparation is not allowed/);
});

test("hooks keep the quality script and load guidance separately", () => {
	const hooks = fs.readFileSync(path.join(root, "hooks.py"), "utf8");
	assert.match(hooks, /"PIM Product Model": "public\/js\/pim_product_quality\.js"/);
	assert.match(hooks, /app_include_js = "\/assets\/cetech_pim\/js\/pim_form_guidance\.js"/);
});

test("list indicators do not use one green Ready or Approved claim", () => {
	const listing = fs.readFileSync(
		path.join(root, "pim", "doctype", "pim_listing", "pim_listing_list.js"),
		"utf8"
	);
	const product = fs.readFileSync(
		path.join(root, "pim", "doctype", "pim_product_model", "pim_product_model_list.js"),
		"utf8"
	);
	assert.match(listing, /Listing approved/);
	assert.doesNotMatch(listing, /__\("Approved"\)/);
	assert.doesNotMatch(listing, /__\("Ready"\)/);
	assert.match(product, /Base catalogue ready/);
	assert.doesNotMatch(product, /__\("Ready"\)/);
});
