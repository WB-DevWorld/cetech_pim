const w = require("../lib");
const VIS = ".page-container:not([style*='display: none'])";
async function bulk(page, action, tag) {
	await w.go(page, "/desk/pim-listing");
	await page.locator(`${VIS} .list-header-subject input[type=checkbox], ${VIS} .list-check-all`).first().click({ force: true });
	await page.waitForTimeout(1500);
	await w.settle(page, 800);
	await page.locator(`${VIS} .page-actions .actions-btn-group > button`).first().click();
	await page.waitForTimeout(800);
	const items = await page.evaluate(() => [...document.querySelectorAll('[role="menuitem"]')].filter((e) => e.offsetParent).map((e) => e.innerText.trim()));
	await w.shot(page, `${tag}_menu`);
	const item = page.getByRole("menuitem", { name: action, exact: true }).first();
	if (!(await item.isVisible().catch(() => false))) {
		w.note(page.role, `bulk "${action}" NOT offered; menu: ${JSON.stringify(items)}`);
		await page.keyboard.press("Escape");
		return false;
	}
	await item.click();
	await w.settle(page, 1500);
	// confirmation dialog, if any
	const yes = page.locator('.modal.show .btn-primary:visible, .modal.show button:has-text("Yes")').first();
	if (await yes.isVisible().catch(() => false)) {
		await w.shot(page, `${tag}_confirm`);
		await yes.click();
	}
	await page.waitForTimeout(6000);
	await w.settle(page, 2000);
	const msgs = await w.messages(page, false);
	await w.shot(page, `${tag}_after`);
	await w.messages(page);
	const states = await page.evaluate(async () => (await frappe.db.get_list("PIM Listing", { fields: ["name", "editorial_state", "approval_current"], limit: 50, order_by: "name asc" })).map((r) => r.name.slice(-2) + ":" + r.editorial_state + (r.approval_current ? "*" : "")));
	w.note(page.role, `bulk "${action}" pressed -> ${JSON.stringify(states)} ${JSON.stringify(msgs)}`);
	return true;
}
(async () => {
	let s = await w.open("manager");
	await bulk(s.page, "Reopen", "bulk_manager_reopen");
	await s.browser.close();
	s = await w.open("editor");
	await bulk(s.page, "Submit for Review", "bulk_editor_submit");
	await s.browser.close();
	s = await w.open("reviewer");
	await bulk(s.page, "Mark Reviewed", "bulk_reviewer_reviewed");
	await s.browser.close();
	s = await w.open("manager");
	await bulk(s.page, "Approve", "bulk_manager_approve");
	await s.browser.close();
	w.finish();
})().catch((e) => { console.error(e); w.finish(); process.exit(1); });
