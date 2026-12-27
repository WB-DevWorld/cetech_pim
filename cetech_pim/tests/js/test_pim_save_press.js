// A press on Save right after typing in a box. Frappe draws the inside of its page buttons anew at the
// first change of a form, which is when the box is left: between pressing the mouse on Save and letting
// go. A browser gives no click when the thing that was pressed is gone, so nothing inside the button may
// be what is pressed.

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");

const root = path.join(__dirname, "..", "..");
const read = (...parts) => fs.readFileSync(path.join(root, ...parts), "utf8");

test("what is pressed on Save is the button itself, on every page of the Desk", () => {
	const css = read("public", "css", "pim_every_page.css").replace(/\/\*[\s\S]*?\*\//g, "");
	assert.match(css, /\.page-actions :is\(\.primary-action, \.secondary-action\) > \* \{ pointer-events: none; \}/);
	assert.match(read("hooks.py"), /app_include_css = \[[^\]]*pim_every_page\.css/);
});
