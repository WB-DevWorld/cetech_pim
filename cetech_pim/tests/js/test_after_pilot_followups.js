// What the two pilot teams stumbled on (23 to 25 Nov 2026): Request Changes carries its reason,
// and a product's page counts its listings that still wait.

const test = require("node:test");
const assert = require("node:assert/strict");

global.__ = (value) => value;
global.frappe = {
	ui: { form: { on() {} } },
	workflow: { get_document_state_roles() { return ["PIM Editor"]; } },
};
const api = require("../../public/js/pim_form_guidance.js");

function form(doc = {}) {
	const panels = {};
	const fields = { pim_working_guidance: { $wrapper: [] }, pim_specification_guidance: { $wrapper: [] } };
	return {
		doc: Object.assign(
			{ doctype: "PIM Product Model", name: "PIM-PM-00007", product_family: "screws", editorial_state: "Enrichment", attribute_values: [] },
			doc
		),
		panels,
		get_field(name) { return fields[name]; },
		set_df_property(name, property, value) { if (property === "options") panels[name] = value; },
		set_intro() {},
		is_new() { return false; },
		is_dirty() { return false; },
	};
}

function review(overrides = {}) {
	return Object.assign({ state: "Enrichment", actions: ["Submit for Review"], approval_current: null, lines: [] }, overrides);
}

function desk() {
	const log = { unfrozen: 0, prompts: [], calls: [] };
	return {
		log,
		unfreeze() { log.unfrozen += 1; },
		prompt(field, done, title, button) { log.prompts.push({ field, done, title, button }); },
		call(options) { log.calls.push(options); },
	};
}

// ---- Request Changes asks what has to change -----------------------------------------------

test("Request Changes releases the page, asks what has to change, and goes on only once the server has it", async () => {
	const frm = form({ editorial_state: "Ready for Review" });
	frm.selected_workflow_action = "Request Changes";
	const services = desk();
	let gone = false;
	const waiting = api.askChangeReason(frm, services).then(() => { gone = true; });
	// Frappe froze the page before asking the form; the question has to be answerable.
	assert.equal(services.log.unfrozen, 1);
	const asked = services.log.prompts[0];
	assert.equal(asked.title, "Request Changes");
	assert.equal(asked.button, "Send back");
	assert.deepEqual(
		[asked.field.fieldname, asked.field.fieldtype, asked.field.label, asked.field.reqd],
		["reason", "Small Text", "What has to change", 1]
	);
	assert.match(asked.field.description, /reads it at the top of the record/);
	// Nothing is sent, and the record does not move, before the question is answered.
	assert.equal(services.log.calls.length, 0);
	asked.done({ reason: "The length is 70 mm, not 50." });
	const call = services.log.calls[0];
	assert.equal(call.method, "cetech_pim.services.review.note_change_reason");
	assert.deepEqual(call.args, { doctype: "PIM Product Model", name: "PIM-PM-00007", reason: "The length is 70 mm, not 50." });
	await Promise.resolve();
	assert.equal(gone, false);
	// A refusal by the server leaves the record where it is.
	call.callback({});
	await Promise.resolve();
	assert.equal(gone, false);
	call.callback({ message: { kept: true } });
	await waiting;
	assert.equal(gone, true);
});

test("every other step goes on at once and asks nothing", async () => {
	for (const action of ["Mark Reviewed", "Approve", "Submit for Review", "Reopen", "Begin Enrichment", undefined]) {
		const frm = form();
		frm.selected_workflow_action = action;
		const services = desk();
		await api.askChangeReason(frm, services);
		assert.equal(services.log.prompts.length, 0, String(action));
		assert.equal(services.log.unfrozen, 0, String(action));
	}
});

test("the record says who sent it back, when, and what has to change, as text and never as markup", () => {
	const html = api.renderReview(
		review({ change_request: { by: "Juan <b>Reviewer</b>", on: "24-11-2026 15:27", reason: "The length is 70 mm.\n<script>x</script> And the picture is of another screw." } }),
		form()
	);
	assert.match(html, /Sent back for changes by Juan &lt;b&gt;Reviewer&lt;\/b&gt;, 24-11-2026 15:27\. What has to change:/);
	assert.match(html, /The length is 70 mm\.<br>&lt;script&gt;x&lt;\/script&gt; And the picture is of another screw\./);
	assert.doesNotMatch(html, /<script>/);
	// It stands with the next step, above the folded help.
	assert.ok(html.indexOf("Sent back for changes") < html.indexOf("Next step:") + 200);
});

test("sent back without a reason, the record still says by whom and what to do", () => {
	const html = api.changeRequestNote({ change_request: { by: "Juan Reviewer", on: "", reason: "" } });
	assert.match(html, /Sent back for changes by Juan Reviewer\. No reason was written\. Ask that person what has to change\./);
	assert.equal(api.changeRequestNote({ change_request: null }), "");
	assert.equal(api.changeRequestNote({}), "");
});

// ---- A product names its listings that wait ----------------------------------------------

test("a product counts its listings waiting for review and for approval, with numbers that agree", () => {
	const one = api.listingsNote({ listings_waiting: { review: 1, approval: 0 } });
	assert.match(one, /1 listing of this product is waiting for review\. A listing is reviewed and approved on its own, apart from its product\./);
	assert.match(one, /<a href="#" style="text-decoration:underline" data-pim-open-listings="Ready for Review">Open it<\/a>/);
	assert.doesNotMatch(one, /approval\./);

	const both = api.listingsNote({ listings_waiting: { review: 3, approval: 2 } });
	assert.match(both, /3 listings of this product are waiting for review\./);
	assert.match(both, /2 listings of this product are waiting for approval\./);
	assert.match(both, /data-pim-open-listings="Reviewed">Open them<\/a>/);

	// Nothing waiting, not counted, or a count that is not a number: no line.
	assert.equal(api.listingsNote({ listings_waiting: { review: 0, approval: 0 } }), "");
	assert.equal(api.listingsNote({ listings_waiting: null }), "");
	assert.equal(api.listingsNote({ listings_waiting: { review: "x" } }), "");
});

test("the count shows on the product at every stage, the approved one included", () => {
	const frm = form({ editorial_state: "Approved" });
	const html = api.renderReview(
		review({ state: "Approved", actions: ["Reopen"], approval_current: true, listings_waiting: { review: 1, approval: 0 } }),
		frm
	);
	assert.match(html, /This record is approved\. Nothing more is needed here\./);
	assert.match(html, /1 listing of this product is waiting for review\./);
});

test("Open them goes to this product's listings at that stage", () => {
	const routes = [];
	api.openListings(form(), "Ready for Review", { route: (options) => routes.push(options) });
	assert.deepEqual(routes, [{ product_model: "PIM-PM-00007", editorial_state: "Ready for Review", enabled: 1 }]);
	api.openListings(form(), "", { route: (options) => routes.push(options) });
	assert.equal(routes.length, 1);
	// Without a page to catch clicks on (as in these tests) binding does nothing and is no error.
	assert.equal(api.bindListingLinks(form()), false);
});

test("the click on Open them is caught on the form and sent to the listings", () => {
	const handlers = {};
	const wrapper = {};
	global.jQuery = function (target) {
		assert.equal(target, wrapper);
		return {
			off(name) { handlers.off = name; return this; },
			on(name, selector, handler) { handlers.on = [name, selector]; handlers.click = handler; return this; },
		};
	};
	try {
		const frm = form();
		frm.wrapper = wrapper;
		const routes = [];
		assert.equal(api.bindListingLinks(frm, { route: (options) => routes.push(options) }), true);
		assert.equal(handlers.off, "click.pimListings");
		assert.deepEqual(handlers.on, ["click.pimListings", "a[data-pim-open-listings]"]);
		let prevented = 0;
		handlers.click.call({ getAttribute: () => "Reviewed" }, { preventDefault: () => (prevented += 1) });
		assert.equal(prevented, 1);
		assert.deepEqual(routes, [{ product_model: "PIM-PM-00007", editorial_state: "Reviewed", enabled: 1 }]);
	} finally {
		delete global.jQuery;
	}
});

// ---- Sealed copies for several listings in one step --------------------------------------

const prepareApi = require("../../public/js/pim_listing_prepare.js");

function listing(checked) {
	const menu = [];
	let cleared = 0;
	let refreshed = 0;
	return {
		menu,
		get cleared() { return cleared; },
		get refreshed() { return refreshed; },
		page: { add_actions_menu_item(label, handler, standard) { menu.push({ label, handler, standard }); } },
		get_checked_items() { return checked; },
		clear_checked_items() { cleared += 1; },
		refresh() { refreshed += 1; },
	};
}

function prepareDesk(user) {
	const log = { calls: [], messages: [] };
	return {
		log,
		user: () => user || { name: "jeremy@example.com", roles: ["PIM Manager"] },
		call: (options) => log.calls.push(options),
		msgprint: (options) => log.messages.push(options),
	};
}

test("the Listing list offers the step to a Manager only, and the hooks load its script", () => {
	const fs = require("node:fs");
	const path = require("node:path");
	const hooks = fs.readFileSync(path.join(__dirname, "..", "..", "hooks.py"), "utf8");
	assert.match(hooks, /"PIM Listing": "public\/js\/pim_listing_prepare\.js"/);
	const listScript = fs.readFileSync(path.join(__dirname, "..", "..", "pim", "doctype", "pim_listing", "pim_listing_list.js"), "utf8");
	assert.match(listScript, /pimListingPrepare\.mount\(listview\)/);

	const manager = listing([]);
	assert.equal(prepareApi.mount(manager, prepareDesk()), true);
	assert.deepEqual(manager.menu.map((entry) => [entry.label, entry.standard]), [["Prepare catalogue snapshots", false]]);
	for (const roles of [["PIM Editor"], ["PIM Reviewer"], []]) {
		const other = listing([]);
		assert.equal(prepareApi.mount(other, prepareDesk({ name: "amanda@example.com", roles })), false);
		assert.equal(other.menu.length, 0);
	}
	// A page without an Actions menu gets nothing and is not an error.
	assert.equal(prepareApi.mount({}, prepareDesk()), false);
});

test("the ticked listings are sent once, and the answer says what was prepared and what was left out", () => {
	const view = listing([{ name: "PIM-LIST-00011" }, { name: "PIM-LIST-00012" }, { name: "PIM-LIST-00013" }]);
	const desk = prepareDesk();
	prepareApi.mount(view, desk);
	view.menu[0].handler();
	// A second press while the first is on its way sends nothing more.
	view.menu[0].handler();
	assert.equal(desk.log.calls.length, 1);
	const call = desk.log.calls[0];
	assert.equal(call.method, "cetech_pim.publication.snapshots.prepare_listing_snapshots");
	assert.equal(call.type, "POST");
	assert.deepEqual(call.args, { listings: ["PIM-LIST-00011", "PIM-LIST-00012", "PIM-LIST-00013"] });
	// Nothing is said before the server has answered.
	assert.equal(desk.log.messages.length, 0);
	call.callback({});
	assert.equal(desk.log.messages.length, 0);
	view.menu[0].handler();
	desk.log.calls[1].callback({
		message: {
			counts: { listings: 3, prepared: 1, already_prepared: 1, left_out: 1 },
			rows: [
				{ listing: "PIM-LIST-00011", title: "Rotary hammer 22 Nm", ok: true, reused: false },
				{ listing: "PIM-LIST-00012", title: "Rotary hammer 26 Nm", ok: true, reused: true },
				{ listing: "PIM-LIST-00013", title: "Rotary hammer <b>32 Nm</b>", ok: false, message: "Listing approval is missing or stale." },
			],
		},
	});
	const shown = desk.log.messages[0];
	assert.equal(shown.title, "Prepare catalogue snapshots");
	assert.match(shown.message, /1 catalogue snapshot was prepared\. 1 listing already had its catalogue snapshot, which is still current\. 1 listing was left out:/);
	assert.match(shown.message, /<li>Rotary hammer &lt;b&gt;32 Nm&lt;\/b&gt;: Listing approval is missing or stale\.<\/li>/);
	assert.doesNotMatch(shown.message, /22 Nm/);
	assert.equal(view.cleared, 1);
	assert.equal(view.refreshed, 1);
});

test("the sentences agree with their numbers, and nothing ticked or too many ticked is said plainly", () => {
	assert.deepEqual(prepareApi.summaryLines({ prepared: 3, already_prepared: 2, left_out: 2 }), [
		"3 catalogue snapshots were prepared.",
		"2 listings already had their catalogue snapshot, which is still current.",
		"2 listings were left out:",
	]);
	assert.deepEqual(prepareApi.summaryLines({ prepared: 0, already_prepared: 0, left_out: 0 }), ["Nothing was prepared."]);

	const none = prepareDesk();
	prepareApi.prepare(listing([]), none);
	assert.equal(none.log.calls.length, 0);
	assert.deepEqual(none.log.messages, [{ message: "First tick the approved listings you want to prepare." }]);

	const many = prepareDesk();
	const rows = Array.from({ length: 101 }, (unused, index) => ({ name: "PIM-LIST-" + index }));
	prepareApi.prepare(listing(rows), many);
	assert.equal(many.log.calls.length, 0);
	assert.deepEqual(many.log.messages, [{ message: "Prepare at most 100 listings in one step. 101 are ticked." }]);

	// After an error the step can be pressed again.
	const view = listing([{ name: "PIM-LIST-00011" }]);
	const desk = prepareDesk();
	prepareApi.prepare(view, desk);
	desk.log.calls[0].error();
	prepareApi.prepare(view, desk);
	assert.equal(desk.log.calls.length, 2);
});
