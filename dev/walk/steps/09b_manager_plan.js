// Manager: local snapshot of an approved listing, then a WooCommerce plan for review.
const w = require("../lib");
const { createDoc } = require("../common");
const MODEL_SEARCH = process.env.WALK_MODEL_SEARCH || "TOTAL 66 Nm";
const LISTINGS = (process.env.WALK_LISTINGS || "PIM-LIST-00001").split(",");
const TOPOLOGY = process.env.WALK_TOPOLOGY || "Simple";
const TAG = process.env.WALK_TAG || "p9";
const VIS = ".page-container:not([style*='display: none'])";

async function clickGroupButton(page, group, label) {
	const btn = page.locator(`${VIS} .page-actions button:has-text("${group}"), ${VIS} .form-inner-toolbar button:has-text("${group}")`).first();
	if (!(await btn.isVisible().catch(() => false))) {
		w.note(page.role, `no "${group}" button on this form`);
		return false;
	}
	await btn.click();
	await page.waitForTimeout(600);
	const items = await page.evaluate(() => [...document.querySelectorAll('[role="menuitem"], .dropdown-menu.show .dropdown-item')].filter((e) => e.offsetParent).map((e) => e.innerText.trim()));
	w.note(page.role, `"${group}" menu offers: ${JSON.stringify(items)}`);
	await w.shot(page, `${TAG}_${group.replace(/\s+/g, "_").toLowerCase()}_menu`);
	let item = page.getByRole("menuitem", { name: label }).first();
	if (!(await item.isVisible().catch(() => false))) item = page.locator(`.dropdown-menu.show .dropdown-item:has-text("${label}")`).first();
	if (!(await item.isVisible().catch(() => false))) {
		await page.keyboard.press("Escape");
		return false;
	}
	await item.click();
	await w.settle(page, 2500);
	return true;
}

(async () => {
	const { browser, page } = await w.open("manager");
	for (const listing of LISTINGS.slice(process.env.WALK_PROFILE ? 1 : 0)) {
		await w.go(page, `/desk/pim-listing/${listing}`);
		await clickGroupButton(page, "Local preparation", "Prepare");
		await w.messages(page, false);
		await w.shot(page, `${TAG}_listing_after_prepare`);
		await w.messages(page);
		await w.go(page, "/desk/pim-publication-snapshot");
		await w.shot(page, `${TAG}_snapshot_list`);
	}

	let profile = process.env.WALK_PROFILE;
	if (profile) await w.go(page, `/desk/pim-woocommerce-publication-profile/${profile}`);
	else profile = await createDoc(
		page,
		"pim-woocommerce-publication-profile",
		{ external_instance: "CETECH web store", sales_surface: "CETECH web store", product_model: MODEL_SEARCH, locale: "en-GH", topology: TOPOLOGY },
		{ participating_listings: LISTINGS.map((l) => ({ listing: l })) },
		{ shot: `${TAG}_woo_profile` }
	);
	if (profile) {
		const st = await w.formState(page);
		w.note("manager", "profile form buttons: " + JSON.stringify(st.custom));
		const ok = await clickGroupButton(page, "Publication", "Capture plan for review");
		await w.settle(page, 2500);
		await w.messages(page, false);
		await w.shot(page, `${TAG}_after_capture_plan`);
		await w.messages(page);
		w.note("manager", `capture plan pressed=${ok} now at ${decodeURIComponent(page.url().replace(w.BASE, ""))}`);
		const st2 = await w.formState(page);
		if (st2.doctype === "PIM WooCommerce Plan Snapshot") {
			const plan = await page.evaluate(() => {
				const d = cur_frm.doc;
				const out = {};
				for (const k of Object.keys(d)) if (typeof d[k] !== "object" && String(d[k]).length < 4000 && !/^(owner|creation|modified|modified_by|docstatus|idx|doctype|name)$/.test(k)) out[k] = d[k];
				return out;
			});
			w.note("manager", "plan snapshot fields: " + JSON.stringify(plan).slice(0, 6000));
			const body = await page.evaluate(() => (document.querySelector(".page-container:not([style*='display: none']) .form-layout") || {}).innerText);
			w.note("manager", "plan screen text: " + (body || "").replace(/\s+/g, " ").slice(0, 3500));
			await w.shot(page, `${TAG}_plan_review_top`);
			await page.mouse.wheel(0, 900);
			await page.waitForTimeout(500);
			await w.shot(page, `${TAG}_plan_review_mid`);
			await page.mouse.wheel(0, 900);
			await page.waitForTimeout(500);
			await w.shot(page, `${TAG}_plan_review_low`);
		}
	}
	await browser.close();
	w.finish();
})().catch((e) => {
	console.error(e);
	w.finish();
	process.exit(1);
});
