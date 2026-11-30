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

test("the step is bound once to each record that can be named", () => {
	assert.deepEqual(
		registered.map((row) => row.doctype),
		["PIM Attribute", "PIM Attribute Option", "UOM", "PIM Sellable Offer"]
	);
	delete require.cache[require.resolve("../../public/js/pim_name_translations.js")];
	require("../../public/js/pim_name_translations.js");
	assert.equal(registered.length, 4);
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

test("the four forms load the script", () => {
	const hooks = fs.readFileSync(path.join(root, "hooks.py"), "utf8");
	for (const doctype of ["PIM Attribute", "PIM Attribute Option", "PIM Sellable Offer", "UOM"]) {
		assert.match(hooks, new RegExp('"' + doctype + '": "public/js/pim_name_translations\\.js"'));
	}
});
