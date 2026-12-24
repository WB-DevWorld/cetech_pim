// 0.18.1, from team 1's pilot: a value line shows its value while it is typed, items saved
// without an offer are said to have none, and every item can be given an offer in one step.

const test = require("node:test");
const assert = require("node:assert/strict");

global.frappe = { ui: { form: { on() {} } } };
global.__ = function (text) {
	return text;
};

const valueRow = require("../../public/js/pim_value_row.js");
const product = require("../../pim/doctype/pim_product_model/pim_product_model.js");

test("a measurement reads as the number and its unit, without trailing zeros", () => {
	assert.equal(
		valueRow.shownValue({ attribute_data_type: "Measurement", measurement_value: 20.0, measurement_uom: "Volt" }),
		"20 Volt"
	);
	assert.equal(
		valueRow.shownValue(
			{ attribute_data_type: "Measurement", measurement_value: "66.000000", measurement_uom: "Newton Meter" },
			{ unit: "Nm" }
		),
		"66 Nm"
	);
	assert.equal(valueRow.shownValue({ attribute_data_type: "Measurement", measurement_value: 0.5 }), "0.5");
	assert.equal(valueRow.shownValue({ attribute_data_type: "Measurement" }), "");
});

test("each kind of value reads as the PIM writes it", () => {
	assert.equal(valueRow.shownValue({ attribute_data_type: "Text", value_text: "Bronze" }), "Bronze");
	assert.equal(valueRow.shownValue({ attribute_data_type: "Boolean", value_boolean: 1 }), "Yes");
	assert.equal(valueRow.shownValue({ attribute_data_type: "Boolean", value_boolean: 0 }), "No");
	assert.equal(valueRow.shownValue({ attribute_data_type: "Integer", value_integer: 4 }), "4");
	assert.equal(valueRow.shownValue({ attribute_data_type: "Decimal", value_decimal: 2.50 }), "2.5");
	assert.equal(
		valueRow.shownValue({ attribute_data_type: "Select", value_option: "colour-cream" }, { option: "Cream" }),
		"Cream"
	);
	assert.equal(valueRow.shownValue({ attribute_data_type: "Select", value_option: "colour-cream" }), "colour-cream");
	assert.equal(valueRow.shownValue({ attribute_data_type: "URL", value_url: "https://x.test" }), "https://x.test");
	assert.equal(valueRow.shownValue({}), "");
});

test("the Value column is filled on the screen when a value is typed", async () => {
	const row = { attribute_data_type: "Measurement", measurement_value: 20, measurement_uom: "Volt", display_value: "" };
	const set = [];
	const fake = {
		get_doc: () => row,
		db: { get_value: () => Promise.resolve({ message: { symbol: "V" } }) },
		model: { set_value: (cdt, cdn, field, value) => set.push([field, value]) },
	};
	valueRow.refreshRow(fake, "PIM Product Attribute Value", "row1");
	await new Promise((resolve) => setTimeout(resolve, 0));
	assert.deepEqual(set, [["display_value", "20 V"]]);
	// A lookup the person may not make leaves the unit's name.
	const refused = Object.assign({}, fake, { db: { get_value: () => Promise.reject(new Error("no")) } });
	set.length = 0;
	valueRow.refreshRow(refused, "PIM Product Attribute Value", "row1");
	await new Promise((resolve) => setTimeout(resolve, 0));
	assert.deepEqual(set, [["display_value", "20 Volt"]]);
	assert.ok(valueRow.valueFields.includes("measurement_uom"));
});

test("items saved without an offer are said to have none, with numbers that agree", () => {
	assert.equal(
		product.withoutOfferText(4, 4),
		"4 items added. They have no offer yet, so they cannot be listed. Give them one with Items > Add an offer to each item."
	);
	assert.equal(
		product.withoutOfferText(1, 1),
		"1 item added. It has no offer yet, so it cannot be listed. Give it one with Items > Add an offer to each item."
	);
	assert.equal(
		product.withoutOfferText(3, 1),
		"3 items added. 1 of them has no offer yet, so it cannot be listed. Give it one with Items > Add an offer to each item."
	);
});

function form() {
	const buttons = [];
	return {
		doc: { name: "PIM-PM-00003" },
		buttons,
		is_new: () => false,
		is_dirty: () => false,
		add_custom_button(label, handler, group) {
			buttons.push({ label, handler, group });
		},
		reload_doc() {},
	};
}

function services(creatable) {
	const log = { calls: [], alerts: [], indicators: [], messages: [], dialogs: [] };
	return {
		log,
		canCreate: (doctype) => creatable.includes(doctype),
		call: (options) => log.calls.push(options),
		alert: (text, indicator) => {
			log.alerts.push(text);
			log.indicators.push(indicator || "green");
		},
		message: (text) => log.messages.push(text),
		dialog(definition) {
			const dialog = { definition, fields_dict: {}, show() {}, hide() { dialog.hidden = true; } };
			log.dialogs.push(dialog);
			return dialog;
		},
	};
}

test("the Items menu offers to add an offer to each item, to whoever may add offers", () => {
	const frm = form();
	product.mountItems(frm, services(["PIM SKU", "PIM Sellable Offer", "PIM Listing"]));
	assert.deepEqual(
		frm.buttons.map((button) => button.label),
		["Add several items", "Add an offer to each item", "Add listings for all offers"]
	);
	const editorless = form();
	product.mountItems(editorless, services([]));
	assert.deepEqual(editorless.buttons, []);
});

test("the offers window asks for a name and sends it", () => {
	const frm = form();
	const desk = services(["PIM Sellable Offer"]);
	product.openOffers(frm, desk);
	const dialog = desk.log.dialogs[0];
	assert.equal(dialog.definition.title, "Add an offer to each item");
	dialog.definition.primary_action({ offer_label: "  " });
	assert.equal(desk.log.calls.length, 0);
	assert.equal(desk.log.messages.length, 1);
	dialog.definition.primary_action({ offer_label: "1 piece" });
	const call = desk.log.calls[0];
	assert.equal(call.method, product.offersMethod);
	assert.deepEqual(call.args, { product_model: "PIM-PM-00003", offer_label: "1 piece" });
	call.callback({ message: { created: 3, skipped: 1, failed: 0, rows: [] } });
	assert.equal(dialog.hidden, true);
	assert.deepEqual(desk.log.alerts, ["3 offers added, 1 item already had one"]);
	assert.deepEqual(desk.log.indicators, ["green"]);
});

test("when every item already has an offer, the answer is a plain notice, not a success", () => {
	const frm = form();
	let reloaded = 0;
	frm.reload_doc = () => (reloaded += 1);
	const desk = services(["PIM Sellable Offer"]);
	product.openOffers(frm, desk);
	const dialog = desk.log.dialogs[0];
	dialog.definition.primary_action({ offer_label: "1 piece" });
	desk.log.calls[0].callback({ message: { created: 0, skipped: 2, failed: 0, rows: [] } });
	assert.equal(dialog.hidden, true);
	assert.deepEqual(desk.log.alerts, ["No offer added: every item already has one for one unit."]);
	assert.deepEqual(desk.log.indicators, ["blue"]);
	assert.equal(reloaded, 0);
});

const guidance = require("../../public/js/pim_form_guidance.js");

function productForm(doc, flags = {}) {
	return {
		doc: Object.assign({ doctype: "PIM Product Model", name: "PIM-PM-00003", editorial_state: "Enrichment" }, doc),
		is_new: () => false,
		is_dirty: () => !!flags.dirty,
	};
}

test("the product's top panel says when it is not ready and where the list is", () => {
	const one = guidance.healthNote(
		productForm({ base_publication_readiness: "Not Ready", blocking_quality_issue_count: 1, open_quality_issue_count: 3 })
	);
	assert.match(one, /Not ready for review yet: 1 thing is still needed\./);
	assert.match(one, /under Catalogue Health, on the Checking tab/);
	assert.match(one, /2 warnings are listed under Catalogue Health/);
	const many = guidance.healthNote(
		productForm({ base_publication_readiness: "Not Ready", blocking_quality_issue_count: 4, open_quality_issue_count: 4 })
	);
	assert.match(many, /Not ready for review yet: 4 things are still needed\./);
	assert.doesNotMatch(many, /warnings? (is|are) listed/);
	const warningOnly = guidance.healthNote(
		productForm({ base_publication_readiness: "Ready", blocking_quality_issue_count: 0, open_quality_issue_count: 1 })
	);
	assert.match(warningOnly, /1 warning is listed under Catalogue Health, on the Checking tab\. It does not stop the product\./);
	assert.doesNotMatch(warningOnly, /Not ready/);
});

test("the panel says nothing of the kind for unsaved changes, an approved product or a listing", () => {
	const notReady = { base_publication_readiness: "Not Ready", blocking_quality_issue_count: 1, open_quality_issue_count: 1 };
	assert.equal(guidance.healthNote(productForm(notReady, { dirty: true })), "");
	assert.equal(guidance.healthNote(productForm(Object.assign({}, notReady, { editorial_state: "Approved" }))), "");
	assert.equal(guidance.healthNote(productForm(Object.assign({}, notReady, { doctype: "PIM Listing" }))), "");
});
