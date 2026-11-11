// Step 7, second part: the Manager's home counts what waits for approval, and the ordinary
// three-person path still goes through with the rule on. Uses the paint, whose approval was
// out of date, and the three pilot logins exactly as they are (one role each).
const w = require("../lib");
const VIS = ".page-container:not([style*='display: none'])";
const MODEL = "azar_azartex_vinyl_matt";

async function act(page, action) {
	await w.go(page, `/desk/pim-product-model/${MODEL}`);
	const ok = await w.clickWorkflow(page, action);
	const msgs = await w.messages(page);
	const st = await w.formState(page);
	w.note(page.role, `paint: "${action}" -> ${ok ? st.state : "NOT AVAILABLE"} ${msgs.length ? JSON.stringify(msgs) : ""}`);
	return ok;
}

async function panel(page) {
	await w.go(page, `/desk/pim-product-model/${MODEL}`);
	await page.waitForTimeout(1200);
	return page.evaluate(() => {
		const box = document.querySelector(".page-container:not([style*='display: none']) .pim-working-guidance");
		const first = box ? box.querySelector("p, li") : null;
		return { state: cur_frm.doc.editorial_state, submitted_by: cur_frm.doc.submitted_by || null, says: ((first || box || {}).innerText || "").replace(/\s+/g, " ").trim().slice(0, 260) };
	});
}

async function cards(page) {
	await w.go(page, "/desk/product-information-management");
	await page.waitForTimeout(1800);
	return page.evaluate(() => [...document.querySelectorAll(".number-widget-box, .widget.number-widget-box")].map((c) => c.innerText.trim().replace(/\s+/g, " ")));
}

(async () => {
	let s = await w.open("manager");
	w.note("manager", "home cards before: " + JSON.stringify(await cards(s.page)));
	await act(s.page, "Reopen");
	await s.browser.close();

	s = await w.open("editor");
	await act(s.page, "Submit for Review");
	w.note("editor", "after submitting: " + JSON.stringify(await panel(s.page)));
	await s.browser.close();

	s = await w.open("reviewer");
	w.note("reviewer", "someone else's submission: " + JSON.stringify(await panel(s.page)));
	await act(s.page, "Mark Reviewed");
	await s.browser.close();

	s = await w.open("manager");
	const page = s.page;
	w.note("manager", "home cards with the paint reviewed: " + JSON.stringify(await cards(page)));
	await w.shot(page, "manager_home_waiting_for_approval");
	const card = page.locator(".number-widget-box", { hasText: "Products Waiting for Approval" }).first();
	if (await card.isVisible().catch(() => false)) {
		await card.click();
		await w.settle(page, 1800);
		const rows = await page.evaluate(() => [...document.querySelectorAll(".page-container:not([style*='display: none']) .list-row-container .list-row")].map((row) => row.innerText.replace(/\s+/g, " ").trim().slice(0, 110)));
		w.note("manager", `clicking the card opens ${decodeURIComponent(page.url().replace(w.BASE, ""))} with rows: ${JSON.stringify(rows)}`);
		await w.shot(page, "waiting_for_approval_list");
	} else {
		w.note("manager", "STUCK the Products Waiting for Approval card is not on the home page");
	}
	w.note("manager", "someone else's submission: " + JSON.stringify(await panel(page)));
	await act(page, "Approve");
	w.note("manager", "home cards after approving: " + JSON.stringify(await cards(page)));
	await s.browser.close();

	// the Reviewer's home shows the same cards (read-only counts)
	s = await w.open("reviewer");
	w.note("reviewer", "home cards: " + JSON.stringify(await cards(s.page)));
	await s.browser.close();
	w.finish();
})().catch((e) => {
	console.error(e);
	w.finish();
	process.exit(1);
});
