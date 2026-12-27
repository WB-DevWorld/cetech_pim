const test = require("node:test");
const assert = require("node:assert");
const fs = require("node:fs");
const path = require("node:path");

const FILE = require.resolve("../../public/js/pim_on_demand.js");

// A desk whose frappe.require loads what `arrives` does, as Frappe does also when a file is missing.
function desk(arrives) {
	const asked = [];
	const alerts = [];
	global.__ = (text) => text;
	global.frappe = {
		require: (files) => {
			asked.push(files);
			if (arrives) arrives();
			return Promise.resolve();
		},
		show_alert: (alert) => alerts.push(alert.message),
	};
	delete global.pimGoogleChooser;
	delete require.cache[FILE];
	require(FILE);
	return { asked, alerts };
}

test.afterEach(() => ["__", "frappe", "pimGoogleChooser"].forEach((name) => delete global[name]));

test("the first press loads the window for Google categories and opens it with what was asked", async () => {
	const opened = [];
	const real = { open: (options) => (opened.push(options), Promise.resolve({ category: "Hammers" })) };
	const { asked, alerts } = desk(() => (global.pimGoogleChooser = real));
	assert.deepEqual(asked, []);
	const choice = await global.pimGoogleChooser.open({ product: "PIM-PM-00001" });
	assert.deepEqual(choice, { category: "Hammers" });
	assert.deepEqual(opened, [{ product: "PIM-PM-00001" }]);
	assert.equal(asked.length, 1);
	// From then on the real window answers by itself.
	await global.pimGoogleChooser.open({});
	assert.equal(asked.length, 1);
	assert.deepEqual(alerts, []);
});

test("a file that does not arrive says so, chooses nothing, and the next press asks again", async () => {
	const { asked, alerts } = desk(null);
	assert.equal(await global.pimGoogleChooser.open({}), null);
	assert.deepEqual(alerts, ["The window did not open. Check the connection and press again."]);
	await global.pimGoogleChooser.open({});
	assert.equal(asked.length, 2);
});

test("the files it names are there, and no page of the Desk loads them by itself", () => {
	const app = path.join(__dirname, "../..");
	const hooks = fs.readFileSync(path.join(app, "hooks.py"), "utf8");
	desk(null);
	require(FILE).CHOOSER.forEach((file) => {
		assert.ok(fs.existsSync(path.join(app, "public", file.replace("/assets/cetech_pim/", ""))), file);
		assert.ok(!hooks.includes(file), file);
	});
	assert.ok(hooks.includes("/assets/cetech_pim/js/pim_on_demand.js"));
});
