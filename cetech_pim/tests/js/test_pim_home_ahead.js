// The next thing to do stays named while it stands further down than the screen shows (D81 point
// 21), and the files of the page never carry two functions of one name.

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const page = require("./support/pim_home_page.js");

const SCREEN = { top: 48, bottom: 900 };
const at = (top, height) => ({ top: top, bottom: top + (height === undefined ? 48 : height) });

test("a button is in sight when most of it shows", () => {
	assert.equal(page.aheadWhere(at(500), SCREEN), "");
	assert.equal(page.aheadWhere(at(1303), SCREEN), "down");
	assert.equal(page.aheadWhere(at(-300), SCREEN), "up");
	// A strip of it at the edge is not seeing it.
	assert.equal(page.aheadWhere(at(873), SCREEN), "down");
	assert.equal(page.aheadWhere(at(860), SCREEN), "");
	assert.equal(page.aheadWhere(at(20), SCREEN), "up");
	// Nothing is made up for a button that is not on the page.
	assert.equal(page.aheadWhere(at(0, 0), SCREEN), "");
	assert.equal(page.aheadWhere(null, SCREEN), "");
});

test("the bar presses only what opens something, and leads to everything that saves or decides", () => {
	const opens = page.aheadHtml("Type what the pack says", "source-edit", "down");
	assert.match(opens, /data-ahead="press">Type what the pack says</);
	assert.match(page.aheadHtml("Next: Choose its category", "path-need", "down"), /data-ahead="press">Next: Choose its category</);
	// A button that says "Next: …" itself only opens: the bar never says "Next" twice.
	["path-need", "publish-open"].forEach((act) => {
		assert.match(page.aheadHtml("Next: Write the title", act, "down"), /data-ahead="press">Next: Write the title</);
	});
	["source-check", "details-done", "local-approve", "save-versions", "send", "approve", "use-category", "", undefined].forEach((act) => {
		const html = page.aheadHtml("I have checked this text", act, "down");
		assert.match(html, /data-ahead="show">Next, further down: I have checked this text</);
	});
	assert.match(page.aheadHtml("Send for review", "send", "up"), /data-ahead="show">Next, further up: Send for review</);
	assert.match(page.aheadHtml("<b>", "send", "down"), /&lt;b&gt;/);
});

// While a strip of the button shows beside the bar that names it, both stood there dark.
test("the button that the bar names is light until the bar is gone", () => {
	const acts = fs.readFileSync(path.join(page.files.folder, "pim_home_ahead_acts.js"), "utf8");
	const css = fs.readFileSync(path.join(page.files.folder, "pim_home.css"), "utf8");
	const light = css.match(/\.pim-btn\.primary\.pim-named-below \{([^}]*)\}/);
	assert.ok(light, "the light look has a rule");
	assert.doesNotMatch(light[1], /--btn-primary|--primary/);
	assert.ok(css.indexOf(light[0]) > css.indexOf(".pim-btn.primary {"), "and it stands after the dark one");
	assert.match(acts, /if \(where && !main\.classList\.contains\("pim-named-below"\)\)/);
	assert.match(acts, /classList\.remove\("pim-named-below"\)/);
});

// The files are put together into one script, so a second function of the same name silently takes the
// place of the first one: a window that asked "Not saved yet" opened with every product that way.
test("no two files of the page give a function the same name", () => {
	const seen = {};
	fs.readdirSync(page.files.folder)
		.filter((file) => /\.js$/.test(file))
		.forEach((file) => {
			(fs.readFileSync(path.join(page.files.folder, file), "utf8").match(/^function \w+/gm) || []).forEach((name) => {
				assert.equal(seen[name], undefined, `${name} is in ${seen[name]} and in ${file}`);
				seen[name] = file;
			});
		});
	assert.ok(Object.keys(seen).length > 200);
});
