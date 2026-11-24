// 0.18.2: after a step chosen from a PIM list's Actions menu, the rows are unticked and the list
// is loaded again, so the step just taken is not offered a second time (seen on
// pim.cetechbpa.com on 24 Nov 2026 as "Not a valid Workflow Action" in the Error Log).

const test = require("node:test");
const assert = require("node:assert/strict");

global.frappe = { ui: { form: { on() {} } } };
global.__ = function (text) {
	return text;
};

const guidance = require("../../public/js/pim_form_guidance.js");

function fakeList(doctype) {
	const log = [];
	return {
		doctype,
		log,
		clear_checked_items: () => log.push("unticked"),
		refresh: () => log.push("loaded again"),
	};
}

function fakeDesk(answer) {
	const sent = [];
	return {
		sent,
		xcall(method, args) {
			sent.push([method, args]);
			return answer === "refused" ? Promise.reject(new Error("refused")) : Promise.resolve("done");
		},
	};
}

async function settle() {
	await new Promise((resolve) => setTimeout(resolve, 0));
}

test("a step on a PIM list unticks the rows and loads the list again once it has ended", async () => {
	const desk = fakeDesk();
	const list = fakeList("PIM Listing");
	global.cur_list = list;
	guidance.reloadAfterSteps(desk);
	const answer = await desk.xcall(guidance.stepMethod, {
		docnames: '["PIM-LIST-00008"]',
		doctype: "PIM Listing",
		action: "Begin Enrichment",
	});
	await settle();
	assert.equal(answer, "done");
	assert.deepEqual(list.log, ["unticked", "loaded again"]);
	assert.equal(desk.sent.length, 1);
});

test("a refused step also loads the list again, and the refusal still reaches Frappe", async () => {
	const desk = fakeDesk("refused");
	const list = fakeList("PIM Product Model");
	global.cur_list = list;
	guidance.reloadAfterSteps(desk);
	await assert.rejects(
		desk.xcall(guidance.stepMethod, { doctype: "PIM Product Model", action: "Submit for Review" }),
		/refused/
	);
	await settle();
	assert.deepEqual(list.log, ["unticked", "loaded again"]);
});

test("other calls, other record types and another open list are left alone", async () => {
	const desk = fakeDesk();
	const list = fakeList("PIM Listing");
	global.cur_list = list;
	guidance.reloadAfterSteps(desk);
	await desk.xcall("frappe.client.get_list", { doctype: "PIM Listing" });
	await desk.xcall(guidance.stepMethod, { doctype: "Leave Application", action: "Approve" });
	global.cur_list = fakeList("PIM Product Model");
	await desk.xcall(guidance.stepMethod, { doctype: "PIM Listing", action: "Approve" });
	await settle();
	assert.deepEqual(list.log, []);
	assert.deepEqual(global.cur_list.log, []);
});

test("the watch is put on once, however many PIM lists are opened", async () => {
	const desk = fakeDesk();
	guidance.reloadAfterSteps(desk);
	const once = desk.xcall;
	guidance.reloadAfterSteps(desk);
	assert.equal(desk.xcall, once);
	const list = fakeList("PIM Listing");
	global.cur_list = list;
	await desk.xcall(guidance.stepMethod, { doctype: "PIM Listing", action: "Approve" });
	await settle();
	assert.deepEqual(list.log, ["unticked", "loaded again"]);
	guidance.reloadAfterSteps(null);
	guidance.reloadAfterSteps({});
});

test("opening a PIM list puts the watch on", () => {
	const desk = { ui: { form: { on() {} } }, xcall: () => Promise.resolve() };
	const before = global.frappe;
	global.frappe = desk;
	try {
		guidance.guardStepMenu({});
		assert.equal(desk.xcall._pimReloadsAfterSteps, true);
	} finally {
		global.frappe = before;
	}
});
