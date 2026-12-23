const test = require("node:test");
const assert = require("node:assert");

const path = "../../pim/doctype/pim_ai_settings/pim_ai_settings.js";

function load(answers) {
	const seen = { calls: [], said: [], buttons: {}, html: "" };
	let events;
	global.__ = (text, values) => (values || []).reduce((said, value, at) => said.replace(`{${at}}`, value), text);
	global.frappe = {
		listview_settings: {},
		ui: { form: { on: (doctype, handlers) => (events = handlers) } },
		utils: { escape_html: (text) => String(text).replace(/</g, "&lt;") },
		msgprint: (said) => seen.said.push(said),
		call: (options) => {
			const method = options.method || options;
			seen.calls.push(method);
			return Promise.resolve({ message: answers[method] });
		},
	};
	delete require.cache[require.resolve(path)];
	require(path);
	const frm = {
		doc: {},
		dirty: false,
		is_dirty: () => frm.dirty,
		reload_doc: () => null,
		add_custom_button: (label, action) => (seen.buttons[label] = action),
		get_field: () => ({ $wrapper: { html: (html) => (seen.html = html) } }),
	};
	return { events, frm, seen };
}

const CHECK = "cetech_pim.services.ai.key_check.check";
const SPENDING = "cetech_pim.services.ai.settings.spending_by_use";
const settle = () => new Promise((done) => setTimeout(done));

test("the page shows what the month's money went on, as text", async () => {
	const { events, frm, seen } = load({ [SPENDING]: [{ use: "<b>Key check", runs: 2, cost: "0.0001" }] });
	events.refresh(frm);
	await settle();
	assert.match(seen.html, /&lt;b>Key check/);
	assert.match(seen.html, /0\.0001/);
});

test("Check the key asks the provider and says what came of it", async () => {
	const { events, frm, seen } = load({
		[SPENDING]: [],
		[CHECK]: { works: true, provider: "OpenAI", model: "gpt-6-luna", cost: "0.0000" },
	});
	events.refresh(frm);
	seen.buttons["Check the key"]();
	await settle();
	assert.equal(seen.said[0].title, "The key works");
	assert.match(seen.said[0].message, /OpenAI answered with the model gpt-6-luna/);
});

test("a key that does not work shows the reason, and unsaved settings are saved first", async () => {
	const { events, frm, seen } = load({ [SPENDING]: [], [CHECK]: { works: false, message: "No credit." } });
	events.refresh(frm);
	frm.dirty = true;
	seen.buttons["Check the key"]();
	assert.ok(!seen.calls.includes(CHECK));
	assert.match(seen.said[0], /Save the settings first/);
	frm.dirty = false;
	seen.buttons["Check the key"]();
	await settle();
	assert.equal(seen.said[1].message, "No credit.");
});
