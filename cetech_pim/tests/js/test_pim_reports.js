const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..", "..");
const reports = require("../../public/js/pim_reports.js");
const pages = require("../../public/js/pim_pages.js").pages;

function column(fieldname) {
	return { fieldname };
}

const standard = (value) => "standard:" + value;

test("a name opens its record, and nothing in it is read as markup", () => {
	const options = { links: { product_name: (row) => ["PIM Product Model", row.name] } };
	const row = { name: "PIM-PM-1", product_name: "<b>Pump</b>" };
	const html = reports.format(options, row.product_name, [], column("product_name"), row, standard);
	assert.match(html, /href="\/desk\/pim-product-model\/PIM-PM-1"/);
	assert.match(html, /&lt;b&gt;Pump&lt;\/b&gt;/);
	assert.equal(reports.format(options, "x", [], column("other"), row, standard), "standard:x");
});

test("a tick is Yes or No, and a record type is a staff word", () => {
	const options = { yes_no: ["ok"], words: { kind: reports.kindWord } };
	assert.equal(reports.format(options, 1, [], column("ok"), {}, standard), "Yes");
	assert.equal(reports.format(options, 0, [], column("ok"), {}, standard), "No");
	assert.equal(reports.format(options, "PIM Listing", [], column("kind"), {}, standard), "Listing");
});

function filter(fieldname, value) {
	const wrapper = { hidden: false, toggleClass: (name, on) => (wrapper.hidden = on) };
	return { df: { fieldname }, $wrapper: wrapper, get_value: () => value };
}

test("rare filters wait behind More filters, but one in use is always in sight", () => {
	const button = filter("button").$wrapper;
	const report = {
		filters: [filter("family", ""), filter("stage", ""), filter("language", "fr")],
		pim_more_button: button,
	};
	const options = { more: ["stage", "language"] };
	reports.showFilters(report, options);
	assert.deepEqual(report.filters.map((f) => f.$wrapper.hidden), [false, true, false]);
	assert.equal(button.hidden, false);
	report.pim_all_filters = true;
	reports.showFilters(report, options);
	assert.deepEqual(report.filters.map((f) => f.$wrapper.hidden), [false, false, false]);
	assert.equal(button.hidden, true);
});

test("every PIM page that is described exists, and every list is described", () => {
	const types = {};
	for (const part of ["pim", "itemproduct_pricing"]) {
		for (const folder of fs.readdirSync(path.join(root, part, "doctype"))) {
			const file = path.join(root, part, "doctype", folder, folder + ".json");
			if (!fs.existsSync(file)) continue;
			const meta = JSON.parse(fs.readFileSync(file, "utf8"));
			if (meta.doctype === "DocType" && !meta.istable) types[meta.name] = meta;
		}
	}
	const reportTitles = [];
	for (const part of ["pim", "itemproduct_pricing"]) {
		for (const name of fs.readdirSync(path.join(root, part, "report"))) {
			const file = path.join(root, part, "report", name, name + ".json");
			if (fs.existsSync(file)) reportTitles.push(JSON.parse(fs.readFileSync(file, "utf8")).name);
		}
	}
	assert.ok(reportTitles.includes("Prices Below Floor"));
	// A page says whose it is, by the roles that open it, for whoever is turned away.
	for (const folder of fs.readdirSync(path.join(root, "pim", "page"))) {
		const file = path.join(root, "pim", "page", folder, folder + ".json");
		if (!fs.existsSync(file)) continue;
		const page = JSON.parse(fs.readFileSync(file, "utf8"));
		types[page.name] = page;
		const roles = page.roles.map((row) => row.role).filter((role) => role !== "System Manager");
		for (const role of roles) assert.ok(pages[page.name].who.includes(role), page.name + ": " + role);
	}
	for (const [name, words] of Object.entries(pages)) {
		assert.ok(types[name] || reportTitles.includes(name), name);
		for (const field of words.keep || []) {
			assert.ok(types[name].fields.some((row) => row.fieldname === field), name + "." + field);
		}
	}
	// The example records are made and removed by a script; no person opens their list.
	const missing = Object.keys(types).filter((name) => !pages[name] && name !== "PIM Example Record");
	assert.deepEqual(missing, []);
	for (const name of reportTitles) assert.ok(pages[name] && pages[name].about, name);
});
