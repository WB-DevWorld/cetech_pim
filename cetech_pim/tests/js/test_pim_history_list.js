const test = require("node:test");
const assert = require("node:assert/strict");

const messages = [];
global.frappe = {
	msgprint(message) {
		messages.push(message);
	},
	listview_settings: {},
};
global.__ = function (text) {
	return text;
};

const api = require("../../public/js/pim_history_list.js");

test("history lists clear Add and do not create a document", () => {
	assert.deepEqual(api.doctypes, ["PIM Publication Snapshot", "PIM Sync Log"]);
	for (const doctype of api.doctypes) {
		const cleared = [];
		const settings = frappe.listview_settings[doctype];
		const listview = {
			page: {
				clear_primary_action() {
					cleared.push(doctype);
				},
			},
		};
		settings.onload(listview);
		settings.refresh(listview);
		assert.equal(listview.can_create, false);
		const result = settings.primary_action();
		assert.equal(result.blocked, true);
		assert.equal(result.doctype, doctype);
		assert.equal(cleared.length, 2);
		assert.match(messages.join(" "), new RegExp(result.message.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")));
	}
	assert.match(messages.join("\n"), /Prepare a catalogue snapshot from the Listing/);
	assert.match(messages.join("\n"), /Sync log rows are written by local preparation/);
	assert.match(messages.join("\n"), /by the store app when a store confirms a change/);
});
