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
	set_route() {
		throw new Error("unexpected route");
	},
};
global.__ = function (text) {
	return text;
};

const api = require("../../public/js/pim_product_quality.js");

function form(doc) {
	const calls = [];
	return {
		doc: Object.assign({ name: "pilot-pump", __islocal: 0 }, doc || {}),
		is_new() {
			return false;
		},
		is_dirty() {
			return false;
		},
		set_value() {
			throw new Error("quality display must not set a value");
		},
		set_df_property(fieldname, property, value) {
			calls.push({ fieldname, property, value });
		},
		get_field() {
			return { $wrapper: { off() {}, on() {} } };
		},
		calls,
	};
}

test("renders severity, escaped message, and a correction control", () => {
	const html = api.renderFindings({
		findings: [
			{
				severity: "Error",
				message: 'Localized Title (en-GH) is missing. <script>alert("x")</script>',
				blocks_readiness: 1,
				destination: { kind: "new", doctype: "PIM Localized Content", label: "Add localized content" },
			},
		],
		truncated: true,
	});
	assert.match(html, /Error\./);
	assert.match(html, /Blocks base catalogue readiness/);
	assert.match(html, /Add localized content/);
	assert.match(html, /Additional open findings exist/);
	assert.doesNotMatch(html, /<script>/);
	assert.match(html, /&lt;script&gt;/);
	assert.match(html, /data-index="0"/);
});

test("a same-form correction is text, not a route", () => {
	const html = api.renderFindings({
		findings: [
			{
				severity: "Warning",
				message: "Manufacturer model is missing.",
				destination: { kind: "here", label: "Enter the manufacturer model on this product" },
			},
		],
	});
	assert.match(html, /Enter the manufacturer model on this product/);
	assert.doesNotMatch(html, /pim-quality-go/);
});

test("routes stay inside the allowed DocTypes and fields", () => {
	const routes = [];
	const options = [];
	const created = [];
	const services = {
		route() {
			routes.push(Array.from(arguments));
		},
		routeOptions(value) {
			options.push(value);
		},
		newDoc(doctype, defaults) {
			created.push({ doctype, defaults });
		},
	};
	assert.equal(
		api.openDestination(
			{
				kind: "new",
				doctype: "PIM Localized Content",
				defaults: { product_model: "pilot-pump", locale: "en-GH", message: "<script>" },
			},
			services,
			"pilot-pump"
		),
		true
	);
	assert.deepEqual(created[0], {
		doctype: "PIM Localized Content",
		defaults: { product_model: "pilot-pump", locale: "en-GH" },
	});
	assert.equal(routes.length, 0);

	assert.equal(
		api.openDestination(
			{ kind: "form", doctype: "PIM Publication Snapshot", name: "PIM-SNAP-00001" },
			services,
			"pilot-pump"
		),
		false
	);
	assert.equal(routes.length, 0);

	assert.equal(api.openReport(services, "pilot-pump"), true);
	assert.deepEqual(options[0], {
		entity_doctype: "PIM Product Model",
		entity_name: "pilot-pump",
		status: "Open",
	});
	assert.deepEqual(routes[0], ["query-report", "PIM Quality Issue Detail"]);
	assert.equal(api.openReport(services, "<script>"), false);
});

test("opening a saved product only reads findings", () => {
	const calls = [];
	const frm = form();
	const services = {
		call(options) {
			calls.push(options);
			options.callback({
				message: {
					findings: [
						{
							severity: "Error",
							message: "Localized Title (en-GH) is missing.",
							destination: { kind: "here", label: "Correct the copy for this product" },
						},
					],
				},
			});
		},
		route() {},
		routeOptions() {},
	};
	api.mount(frm, services);
	assert.equal(calls.length, 1);
	assert.equal(calls[0].method, api.method);
	assert.equal(calls[0].type, "GET");
	assert.deepEqual(calls[0].args, { product_model: "pilot-pump" });
	assert.equal(frm.calls.length, 1);
	assert.equal(frm.calls[0].fieldname, "open_quality_findings");
	assert.equal(frm.calls[0].property, "options");
	assert.match(frm.calls[0].value, /Localized Title/);
});

test("a new product does not request findings", () => {
	const frm = form({ name: "new-product" });
	frm.is_new = function () {
		return true;
	};
	const services = {
		call() {
			throw new Error("unsaved product must not read findings");
		},
	};
	api.mount(frm, services);
	assert.match(frm.calls[0].value, /Save this product before open quality findings can be shown/);
	assert.doesNotMatch(frm.calls[0].value, /No open quality findings/);
});

test("a failed findings response is not shown as an empty list", () => {
	const frm = form();
	const services = {
		call(options) {
			options.error();
		},
	};
	api.mount(frm, services);
	assert.match(frm.calls[0].value, /could not be loaded/);
	assert.doesNotMatch(frm.calls[0].value, /No open quality findings/);
});

test("the script is registered on the product form", () => {
	const hooks = fs.readFileSync(path.resolve(__dirname, "..", "..", "hooks.py"), "utf8");
	// The product form loads this script first; the Google category and write-up scripts come after it.
	assert.match(hooks, /"PIM Product Model": \[?\s*"public\/js\/pim_product_quality\.js"/);
	assert.equal(typeof registered["PIM Product Model"].refresh, "function");
});
