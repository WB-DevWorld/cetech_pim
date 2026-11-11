const w = require("../lib");
const PRODUCTS = ["azar_azartex_vinyl_matt", "bronze_wood_screw_4x70"];
const LISTINGS = ["PIM-LIST-00002", "PIM-LIST-00003", "PIM-LIST-00004", "PIM-LIST-00005", "PIM-LIST-00006", "PIM-LIST-00007", "PIM-LIST-00008"];
const VIS = ".page-container:not([style*='display: none'])";

async function act(page, route, action) {
	await w.go(page, route);
	const ok = await w.clickWorkflow(page, action);
	const msgs = await w.messages(page);
	const st = await w.formState(page);
	if (!ok || msgs.length) w.note(page.role, `${route.split("/").pop()}: "${action}" -> ${ok ? st.state : "NOT AVAILABLE"} ${JSON.stringify(msgs)}`);
	return ok;
}

// Tick every row in the listing list and see what the list offers for all of them at once.
async function bulk(page, action, tag) {
	await w.go(page, "/desk/pim-listing");
	await page.locator(`${VIS} .list-header-subject input[type=checkbox], ${VIS} .list-check-all`).first().click({ force: true });
	await page.waitForTimeout(500);
	const btn = page.locator(`${VIS} .page-actions .actions-btn-group > button`).first();
	if (!(await btn.isVisible().catch(() => false))) {
		w.note(page.role, "listing list: no Actions button after ticking rows");
		await w.shot(page, `${tag}_bulk_no_actions`);
		return false;
	}
	await btn.click();
	await page.waitForTimeout(600);
	const items = await page.evaluate(() => [...document.querySelectorAll('[role="menuitem"], .dropdown-menu.show .dropdown-item')].filter((e) => e.offsetParent).map((e) => e.innerText.trim()));
	w.note(page.role, `listing list bulk menu offers: ${JSON.stringify(items)}`);
	await w.shot(page, `${tag}_bulk_menu`);
	let item = page.getByRole("menuitem", { name: action, exact: true }).first();
	if (!(await item.isVisible().catch(() => false))) {
		await page.keyboard.press("Escape");
		return false;
	}
	await item.click();
	await w.settle(page, 3500);
	const msgs = await w.messages(page, false);
	await w.shot(page, `${tag}_bulk_after_${action.replace(/\s+/g, "_").toLowerCase()}`);
	await w.messages(page);
	const states = await page.evaluate(async (names) => (await frappe.db.get_list("PIM Listing", { filters: { name: ["in", names] }, fields: ["name", "editorial_state"], limit: 50 })).map((r) => r.name.slice(-2) + ":" + r.editorial_state), LISTINGS);
	w.note(page.role, `after bulk "${action}": ${JSON.stringify(states)} ${JSON.stringify(msgs)}`);
	return true;
}

(async () => {
	let s = await w.open("editor");
	for (const p of PRODUCTS) {
		await act(s.page, `/desk/pim-product-model/${p}`, "Begin Enrichment");
		await act(s.page, `/desk/pim-product-model/${p}`, "Submit for Review");
	}
	const bulkOk = await bulk(s.page, "Begin Enrichment", "p1p6_editor");
	if (bulkOk) await bulk(s.page, "Submit for Review", "p1p6_editor");
	for (const l of LISTINGS) {
		const st = await s.page.evaluate(async (n) => (await frappe.db.get_value("PIM Listing", n, "editorial_state")).message.editorial_state, l);
		if (st === "Draft") await act(s.page, `/desk/pim-listing/${l}`, "Begin Enrichment");
		if (st === "Draft" || st === "Enrichment") await act(s.page, `/desk/pim-listing/${l}`, "Submit for Review");
	}
	await s.browser.close();

	s = await w.open("reviewer");
	await w.go(s.page, "/desk/product-information-management");
	await w.shot(s.page, "p1p6_reviewer_workspace");
	for (const p of PRODUCTS) await act(s.page, `/desk/pim-product-model/${p}`, "Mark Reviewed");
	const rb = await bulk(s.page, "Mark Reviewed", "p1p6_reviewer");
	if (!rb) for (const l of LISTINGS) await act(s.page, `/desk/pim-listing/${l}`, "Mark Reviewed");
	await s.browser.close();

	s = await w.open("manager");
	for (const p of PRODUCTS) await act(s.page, `/desk/pim-product-model/${p}`, "Approve");
	const mb = await bulk(s.page, "Approve", "p1p6_manager");
	if (!mb) for (const l of LISTINGS) await act(s.page, `/desk/pim-listing/${l}`, "Approve");
	await w.go(s.page, "/desk/pim-listing");
	await w.shot(s.page, "p1p6_manager_listing_list_approved");
	const final = await s.page.evaluate(async () => ({
		products: await frappe.db.get_list("PIM Product Model", { fields: ["name", "editorial_state", "approval_current"], limit: 20 }),
		listings: await frappe.db.get_list("PIM Listing", { fields: ["name", "editorial_state", "approval_current", "listing_readiness"], limit: 20, order_by: "name asc" }),
	}));
	w.note("manager", "final states: " + JSON.stringify(final));
	await s.browser.close();
	w.finish();
})().catch((e) => {
	console.error(e);
	w.finish();
	process.exit(1);
});
