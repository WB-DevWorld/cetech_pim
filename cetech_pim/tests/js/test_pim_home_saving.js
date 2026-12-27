// Nothing typed is left behind (D81 point 19): the words of a shop wait when the line is down, whoever leaves is
// asked first, and an answer that comes late does not pull the page back. The two files that do it are
// run here as pim_home.js includes them, with a server that can be down.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const folder = path.join(__dirname, "..", "..", "pim", "page", "pim_home");
const source = ["pim_home_saving_acts.js", "pim_home_words_acts.js"].map((name) => fs.readFileSync(path.join(folder, name), "utf8")).join("\n");

const SHOP = { locale: "en-GH", place: "", shop: "matlao" };
const REFUSED = { exc_type: "ValidationError" };

function words(boxes, more) {
	return Object.assign({ boxes: Object.assign({ title: "Lantern", short_description: "" }, boxes), label: "Matlao shop, English" }, SHOP, more || {});
}

// A page with one product open at the words of one shop. `server(method, args)` answers each call.
function page(server) {
	const sent = [];
	const told = [];
	const asked = [];
	const shown = [];
	const listeners = {};
	const at = {
		LOCAL: "local.",
		t: (text, parts) => (parts || []).reduce((out, part, index) => out.replace("{" + index + "}", part), text),
		esc: (text) => text,
		el: { querySelector: () => null, querySelectorAll: () => [], contains: () => false },
		scope: { document: {}, addEventListener: (name, work) => (listeners[name] = work) },
		acts: {},
		forms: {},
		busy: () => {},
		said: () => {},
		redraw: () => {},
		drawWhenFree: () => {},
		pathOn: () => false,
		pathSame: (one, other) => one.join() === other.join(),
		pathAddress: () => asked.push("address"),
		go: () => asked.push("address"),
		show: (route) => shown.push(route.join("/")),
		refused: (error) => Boolean(error && error.exc_type),
		localValues: (one) => Object.assign({}, one.boxes),
		takeBoxes: () => ({ sending: {}, seen: {}, waiting: {}, waiting_seen: {}, count: 0 }),
		frappe: {
			show_alert: (one) => told.push(one.message),
			get_route: () => at.route,
			ui: {
				Dialog: function (options) {
					asked.push(options);
					this.show = () => {};
					this.hide = () => {};
				},
			},
		},
		call: (method, args) => {
			sent.push({ method, args, changes: args.changes && JSON.parse(args.changes), seen: args.seen && JSON.parse(args.seen) });
			return Promise.resolve().then(() => server(method, args));
		},
		view: { name: "product", id: "p1", product: {}, waiting: {}, seen: {}, clashes: [], words_waiting: [], local: words(), local_saving: null, saving: null },
	};
	at.view.local.had = Object.assign({}, at.view.local.boxes);
	const made = new Function("at", "with (at) {" + source + "\nreturn { saveLocal, sendLocal, allSaved, unsaved, leavesUnsaved, stepLocal }; }")(at);
	return Object.assign(made, { at, sent, told, asked, shown, listeners });
}

const settled = () => new Promise((done) => setTimeout(done, 5));

function answers(method, args) {
	return words(JSON.parse(args.changes || "{}"));
}

test("what was typed while the line was down waits, and goes once with what the box held at first", async () => {
	let down = true;
	const one = page((method, args) => {
		if (down) throw {};
		return answers(method, args);
	});
	one.saveLocal("title", "Lantern A");
	await settled();
	one.saveLocal("title", "Lantern B");
	await settled();
	assert.equal(one.unsaved(one.at.view), true);
	await assert.rejects(one.allSaved());
	down = false;
	one.sent.length = 0;
	one.listeners.online();
	await settled();
	assert.deepEqual(one.sent.map((row) => [row.changes, row.seen]), [[{ title: "Lantern B" }, { title: "Lantern" }]]);
	assert.equal(one.unsaved(one.at.view), false);
	await one.allSaved();
	assert.equal(one.sent.length, 1);
});

test("a box typed again while it is being saved is measured against the person's own save", async () => {
	const one = page(answers);
	one.saveLocal("title", "Lantern A");
	one.saveLocal("title", "Lantern B");
	await settled();
	assert.deepEqual(one.sent.map((row) => row.seen.title), ["Lantern", "Lantern A"]);
	assert.equal(one.at.view.local.had.title, "Lantern B");
});

test("words the server refuses are given up, and the others go on", async () => {
	const one = page((method, args) => {
		if (/Too long/.test(args.changes)) throw REFUSED;
		return answers(method, args);
	});
	one.saveLocal("title", "Too long");
	one.saveLocal("short_description", "Light for six hours.");
	await settled();
	assert.equal(one.sent.length, 2);
	assert.equal(one.unsaved(one.at.view), false);
	await one.allSaved();
});

test("whoever leaves with something unsaved is asked, and the page asked for opens only then", async () => {
	const one = page(() => {
		throw {};
	});
	one.at.route = ["pim-home"];
	assert.equal(one.leavesUnsaved(["pim-home"]), false);
	one.saveLocal("title", "Lantern A");
	assert.equal(one.leavesUnsaved(["pim-home"]), true);
	await settled();
	assert.deepEqual(one.shown, []);
	const ask = one.asked[0];
	assert.equal(ask.title, "Not saved yet");
	assert.equal(ask.primary_action_label, "Stay and try again");
	ask.secondary_action();
	assert.deepEqual(one.shown, ["pim-home"]);
	assert.equal(one.unsaved(one.at.view), false);
});

test("what is only on its way is waited for, without a question", async () => {
	const one = page(answers);
	one.at.route = ["pim-home"];
	one.saveLocal("title", "Lantern A");
	assert.equal(one.leavesUnsaved(["pim-home"]), true);
	await settled();
	assert.deepEqual(one.shown, ["pim-home"]);
	assert.deepEqual(one.asked, []);
});

test("an answer that comes after the person chose another market leaves the page alone and names its market", async () => {
	let answer;
	const one = page(() => new Promise((done) => (answer = done)));
	const waits = one.stepLocal("suggest", {}, null, "The AI is writing");
	await settled();
	const french = words({}, { locale: "fr", label: "Matlao shop, French" });
	one.at.view.local = french;
	answer(words({}, { suggest_state: "writing" }));
	assert.equal(await waits, null);
	assert.equal(one.at.view.local, french);
	assert.deepEqual(one.told, ["Matlao shop, English: The AI is writing"]);
});

test("while the mouse is down on a button nothing the server answers is drawn, and it is drawn right after the press", () => {
	const pageScript = require("./support/pim_home_page.js");
	const did = [];
	const later = [];
	const pressed = pageScript.pressWaits((work) => later.push(work));
	pressed.then(() => did.push("not pressed"));
	assert.deepEqual(did, ["not pressed"]);
	pressed.down();
	pressed.then(() => did.push("first"));
	pressed.then(() => did.push("second"));
	pressed.up();
	// The press itself comes before what waited for it.
	assert.deepEqual(did, ["not pressed"]);
	did.push("the press");
	later.forEach((work) => work());
	assert.deepEqual(did, ["not pressed", "the press", "first", "second"]);
	pressed.then(() => did.push("again at once"));
	assert.equal(did.at(-1), "again at once");
	// Letting go of a press that began elsewhere is nothing.
	pressed.up();
	assert.equal(later.length, 1);
});

test("a login that lost its role is told so once, and what was typed stays", () => {
	const said = [];
	const frappe = {
		msg_dialog: { custom_onhide: () => assert.fail("Frappe's own message leaves the page") },
		hide_msgprint: () => said.push("closed"),
		msgprint: (words) => said.push(words.title),
	};
	const refused = { _error_message: "User ... does not have doctype access" };
	const { turnedAway } = require("./support/pim_home_page.js");
	assert.equal(turnedAway(refused, frappe), refused);
	assert.deepEqual(said, ["closed", "Your login may not do this any more"]);
	assert.equal(frappe.msg_dialog.custom_onhide, null);
	// Our own refusals come with their own words: nothing is put in their place.
	said.length = 0;
	turnedAway({ _server_messages: "[]" }, frappe);
	turnedAway(undefined, frappe);
	assert.deepEqual(said, []);
});
