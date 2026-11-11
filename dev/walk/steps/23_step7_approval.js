// Step 7 screen check: whoever sends a record for review cannot also review or approve it,
// the Manager's home counts what waits for approval, "Reopen" is no longer worded as the next
// step, and a listing whose product needs approval again has no prepare button.
//
// The three pilot logins hold one role each, so the rule cannot bite for them. For this check
// only, on the laptop site only, the Manager login is also given the Editor role before the
// script runs and loses it again afterwards (see dev/walk/README.md).
const w = require("../lib");
const VIS = ".page-container:not([style*='display: none'])";
const MODEL = "total_tidli20668";
const LISTING = "PIM-LIST-00001";

async function panel(page) {
	return page.evaluate(() => {
		const box = document.querySelector(".page-container:not([style*='display: none']) .pim-working-guidance");
		const first = box ? box.querySelector("p, li") : null;
		return {
			state: cur_frm.doc.editorial_state,
			approval_current: cur_frm.doc.approval_current,
			submitted_by: cur_frm.doc.submitted_by || null,
			says: ((first || box || {}).innerText || "").replace(/\s+/g, " ").trim().slice(0, 330),
		};
	});
}

async function actionsMenu(page) {
	const group = page.locator(`${VIS} .actions-btn-group`).first();
	if (!(await group.isVisible().catch(() => false))) return [];
	await group.locator("> button").first().click();
	await page.waitForTimeout(500);
	const listed = await page.evaluate(() => [...document.querySelectorAll('[role="menuitem"]')].filter((e) => e.offsetParent).map((e) => e.innerText.trim()));
	await page.keyboard.press("Escape");
	await page.waitForTimeout(300);
	return listed;
}

async function act(page, route, action) {
	await w.go(page, route);
	const ok = await w.clickWorkflow(page, action);
	const msgs = await w.messages(page);
	const st = await w.formState(page);
	w.note(page.role, `${route.split("/").pop()}: "${action}" -> ${ok ? st.state : "NOT AVAILABLE"} ${msgs.length ? JSON.stringify(msgs) : ""}`);
	return ok;
}

async function cards(page) {
	await w.go(page, "/desk/product-information-management");
	await page.waitForTimeout(1500);
	return page.evaluate(() => [...document.querySelectorAll(".number-widget-box, .widget.number-widget-box")].map((c) => c.innerText.trim().replace(/\s+/g, " ")));
}

async function prepareButton(page) {
	await w.go(page, `/desk/pim-listing/${LISTING}`);
	await page.waitForTimeout(1200);
	return page.evaluate(() => ({
		product_approval_current: cur_frm.doc.product_approval_current,
		approval_current: cur_frm.doc.approval_current,
		button: [...document.querySelectorAll(".page-container:not([style*='display: none']) .page-actions button, .page-container:not([style*='display: none']) .form-inner-toolbar button")].filter((b) => b.offsetParent && /Local preparation/.test(b.innerText)).length > 0,
	}));
}

async function setRule(page, on) {
	await w.go(page, "/desk/pim-settings");
	await page.waitForTimeout(900);
	await w.setField(page, "different_person_approval", on);
	const r = await w.save(page);
	await w.messages(page);
	w.note(page.role, `PIM Settings: "Submitter Cannot Review or Approve" set to ${on ? "on" : "off"} ${JSON.stringify(r.msgs)}; stored=${await page.evaluate(() => cur_frm.doc.different_person_approval)}`);
}

(async () => {
	// ================= Manager (for this check also an Editor)
	let s = await w.open("manager");
	let page = s.page;
	w.note("manager", "home cards at the start: " + JSON.stringify(await cards(page)));

	// finding 15: the drill's product approval is out of date, so its listing offers no prepare button
	w.note("manager", "drill listing while the product approval is out of date: " + JSON.stringify(await prepareButton(page)));
	await w.shot(page, "listing_no_prepare_button_while_product_stale");

	// finding 13: an approved record no longer reads "Next step: Reopen"
	await w.go(page, `/desk/pim-product-model/${MODEL}`);
	await page.waitForTimeout(1200);
	w.note("manager", "approved product panel: " + JSON.stringify(await panel(page)) + " | Actions menu: " + JSON.stringify(await actionsMenu(page)));
	await w.shot(page, "approved_product_reopen_wording");

	// the Manager reopens and, wearing the Editor hat, sends it for review
	await act(page, `/desk/pim-product-model/${MODEL}`, "Reopen");
	await act(page, `/desk/pim-product-model/${MODEL}`, "Submit for Review");
	await w.go(page, `/desk/pim-product-model/${MODEL}`);
	await page.waitForTimeout(1000);
	w.note("manager", "after submitting it themselves: " + JSON.stringify(await panel(page)));
	await s.browser.close();

	// ================= Reviewer: someone else, so the review goes through
	s = await w.open("reviewer");
	await act(s.page, `/desk/pim-product-model/${MODEL}`, "Mark Reviewed");
	await s.browser.close();

	// ================= Manager again: it waits for approval, but not theirs
	s = await w.open("manager");
	page = s.page;
	w.note("manager", "home cards with one product reviewed: " + JSON.stringify(await cards(page)));
	await w.shot(page, "manager_home_waiting_for_approval");
	const card = page.locator(".number-widget-box", { hasText: "Products Waiting for Approval" }).first();
	if (await card.isVisible().catch(() => false)) {
		await card.click();
		await w.settle(page, 1500);
		const rows = await page.evaluate(() => [...document.querySelectorAll(".page-container:not([style*='display: none']) .list-row-container .list-row")].map((row) => row.innerText.replace(/\s+/g, " ").trim().slice(0, 110)));
		w.note("manager", `clicking the card opens ${page.url().replace(w.BASE, "")} with rows: ${JSON.stringify(rows)}`);
		await w.shot(page, "waiting_for_approval_list");
	} else {
		w.note("manager", "STUCK the Products Waiting for Approval card is not on the home page");
	}
	await w.go(page, `/desk/pim-product-model/${MODEL}`);
	await page.waitForTimeout(1200);
	w.note("manager", "reviewed product, own submission: " + JSON.stringify(await panel(page)) + " | Actions menu: " + JSON.stringify(await actionsMenu(page)));
	await w.shot(page, "own_submission_no_approve_button");
	const forced = await page.evaluate(async (name) => {
		try {
			const doc = await frappe.db.get_doc("PIM Product Model", name);
			await frappe.xcall("frappe.model.workflow.apply_workflow", { doc: doc, action: "Approve" });
			return "APPROVED";
		} catch (e) {
			return "refused";
		}
	}, MODEL);
	const msgs = await w.messages(page);
	w.note("manager", `Approve sent around the menu: ${forced} ${JSON.stringify(msgs)}; state is ${await page.evaluate(async (name) => (await frappe.db.get_value("PIM Product Model", name, "editorial_state")).message.editorial_state, MODEL)}`);

	// the switch: with the rule off the same person may approve; then it goes back on
	await setRule(page, 0);
	await w.shot(page, "pim_settings_rule_switch");
	await w.go(page, `/desk/pim-product-model/${MODEL}`);
	await page.waitForTimeout(1000);
	w.note("manager", "same product with the rule off: " + JSON.stringify(await panel(page)) + " | Actions menu: " + JSON.stringify(await actionsMenu(page)));
	await act(page, `/desk/pim-product-model/${MODEL}`, "Approve");
	await setRule(page, 1);
	w.note("manager", "home cards at the end: " + JSON.stringify(await cards(page)));
	w.note("manager", "drill listing now that the product is approved again: " + JSON.stringify(await prepareButton(page)));
	await w.shot(page, "listing_prepare_button_back");
	await s.browser.close();

	// ================= Editor and Reviewer: what they see of the switch
	for (const role of ["editor", "reviewer"]) {
		s = await w.open(role);
		await w.go(s.page, "/desk/pim-settings");
		await s.page.waitForTimeout(900);
		const st = await w.formState(s.page);
		w.note(role, `PIM Settings: form=${st.form} canWrite=${st.canWrite} buttons=${JSON.stringify(st.primary)}`);
		await s.browser.close();
	}
	w.finish();
})().catch((e) => {
	console.error(e);
	w.finish();
	process.exit(1);
});
