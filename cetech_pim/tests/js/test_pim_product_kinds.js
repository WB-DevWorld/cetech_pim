const test = require("node:test");
const assert = require("node:assert/strict");

const api = require("../../public/js/pim_product_kinds.js");

const KIND = {
	code: "paint",
	name: "Paint",
	added: false,
	can_be_used: false,
	note: "Solvent paint is flammable.",
	photos: ["the colour"],
	details: [
		{ label: "Base", help: "From the tin.", required: 1, variant_dimension: 0, adds: [] },
		{ label: "Colour", help: "", required: 1, variant_dimension: 1, adds: [] },
		{ label: "Finish", help: "", required: 0, variant_dimension: 0, adds: ["Matt"] },
	],
	left_out: [{ label: "<b>Coverage</b>", reason: "It is filled in another way here." }],
	missing_units: ["Centilitre"],
};

function services(can) {
	return { canCreate: () => can, calls: [] };
}

test("only who may create a family gets the button", () => {
	const added = [];
	const listview = { page: { add_inner_button: (label) => added.push(label) } };
	assert.equal(api.mount(listview, services(false)), false);
	assert.equal(api.mount(listview, services(true)), true);
	assert.deepEqual(added, ["Ready-made kinds"]);
});

test("the preview sorts details, escapes names and says what is left out", () => {
	const html = api.previewHtml(KIND);
	assert.ok(html.indexOf("Must be filled in") < html.indexOf("Versions can differ by"));
	assert.ok(html.indexOf("Versions can differ by") < html.indexOf("Good to have"));
	assert.match(html, /this adds: Matt\./);
	assert.match(html, /&lt;b&gt;Coverage/);
	assert.match(html, /Centilitre/);
	assert.match(html, /pim-kind-add/);
	assert.doesNotMatch(html, /pim-kind-used/);
});

test("a kind that is here already can be opened, not added", () => {
	const html = api.previewHtml({ ...KIND, added: true });
	assert.match(html, /pim-kind-open/);
	assert.doesNotMatch(html, /pim-kind-add/);
});

test("an empty search says what to try", () => {
	assert.match(api.listHtml([]), /Try one word/);
	assert.match(api.listHtml([{ code: "paint", name: "Paint", added: true }]), /Here already/);
});

test("a detail that is a text here is said to stay one", () => {
	const material = { label: "Material", help: "From the label.", required: 1, adds: [], stays_text: true };
	assert.match(api.previewHtml({ ...KIND, details: [material] }), /stays a text: staff type it/);
	assert.doesNotMatch(api.previewHtml(KIND), /stays a text/);
});
