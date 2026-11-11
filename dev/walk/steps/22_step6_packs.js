// Step 6 screen check: each offer has its own Store SKU, and one item sold as a piece,
// a half box and a box plans as three choices. Works on the bronze screws from the step 1 walk,
// whose plan could not be captured at all then (finding 18).
const w = require("../lib");
const { createDoc } = require("../common");
const VIS = ".page-container:not([style*='display: none'])";
const PROFILE = "PIM-WOO-00003";
const LISTINGS = ["PIM-LIST-00006", "PIM-LIST-00007", "PIM-LIST-00008"];
const BOX = "bronze_wood_screw_4x70_box";
const CARTON = "bronze_wood_screw_4x70_carton";

async function groupButton(page, group, label) {
	const btn = page.locator(`${VIS} .page-actions button:has-text("${group}"), ${VIS} .form-inner-toolbar button:has-text("${group}")`).first();
	if (!(await btn.isVisible().catch(() => false))) {
		w.note(page.role, `no "${group}" button on this form`);
		return false;
	}
	await btn.click();
	await page.waitForTimeout(600);
	const item = page.getByRole("menuitem", { name: label }).first();
	if (!(await item.isVisible().catch(() => false))) {
		await page.keyboard.press("Escape");
		return false;
	}
	await item.click();
	await w.settle(page, 2500);
	return true;
}

async function offerState(page) {
	return page.evaluate(() => {
		const shown = (fn) => {
			const c = document.querySelector(`.page-container:not([style*='display: none']) .frappe-control[data-fieldname='${fn}']`);
			return !!(c && c.offsetParent);
		};
		const editable = (fn) => {
			const c = document.querySelector(`.page-container:not([style*='display: none']) .frappe-control[data-fieldname='${fn}']`);
			return !!(c && c.querySelector("input:not([disabled]), select:not([disabled])") && c.querySelector("input:not([disabled]), select:not([disabled])").offsetParent);
		};
		return {
			label: cur_frm.doc.display_label,
			quantity: cur_frm.doc.quantity,
			pack_unit: cur_frm.doc.pack_unit || "",
			store_sku: cur_frm.doc.store_sku || null,
			fixed: cur_frm.doc.store_sku_locked,
			store_sku_shown: shown("store_sku"),
			store_sku_editable: editable("store_sku"),
			fixed_editable: editable("store_sku_locked"),
		};
	});
}

async function capture(page, tag) {
	await w.go(page, `/desk/pim-woocommerce-publication-profile/${PROFILE}`);
	const pressed = await groupButton(page, "Publication", "Capture plan for review");
	await w.settle(page, 2500);
	await w.shot(page, tag);
	const msgs = await w.messages(page);
	const st = await w.formState(page);
	w.note(page.role, `capture pressed=${pressed} -> ${st.doctype} ${st.name} ${msgs.length ? JSON.stringify(msgs) : ""}`);
	return st;
}

(async () => {
	// ================= Manager
	let s = await w.open("manager");
	let page = s.page;
	// the listings were prepared before offers carried a Store SKU, so they are out of date
	await capture(page, "capture_refused_says_which_listing");
	for (const listing of LISTINGS) {
		await w.go(page, `/desk/pim-listing/${listing}`);
		await page.waitForTimeout(800);
		const ok = await groupButton(page, "Local preparation", "Prepare");
		const msgs = await w.messages(page);
		w.note("manager", `${listing} "${await page.evaluate(() => cur_frm.doc.listing_title)}" prepare pressed=${ok} ${msgs.length ? JSON.stringify(msgs) : ""}`);
	}
	let st = await capture(page, "plan_review_top");
	if (st.doctype === "PIM WooCommerce Plan Snapshot") {
		const plan = await page.evaluate(() => {
			const p = JSON.parse(cur_frm.doc.provider_plan);
			return {
				blockers: p.blocking_dependencies.map((b) => b.message),
				warnings: p.warnings,
				selectors: p.variable_parent.document.attributes.filter((a) => a.variation).map((a) => a.name + ": " + a.options.join(" | ")),
				preselected: p.variable_parent.document.default_attributes.map((a) => a.name + "=" + a.option),
				variations: p.variations.map((v) => v.document.attributes.map((a) => a.name + "=" + a.option).join(", ") + " [store SKU " + v.document.sku + "]"),
			};
		});
		w.note("manager", "plan: " + JSON.stringify(plan));
		const text = await page.evaluate(() => ((document.querySelector(".page-container:not([style*='display: none']) .form-layout") || {}).innerText || "").replace(/\s+/g, " "));
		const from = text.indexOf("Variations");
		w.note("manager", "plan review screen, variations: " + text.slice(from, from + 330));
		await page.mouse.wheel(0, 500);
		await page.waitForTimeout(500);
		await w.shot(page, "plan_review_variations");
	}
	await s.browser.close();

	// ================= Editor
	s = await w.open("editor");
	page = s.page;
	await w.go(page, "/desk/pim-sellable-offer");
	await page.waitForTimeout(1000);
	const rows = await page.evaluate(() => [...document.querySelectorAll(".page-container:not([style*='display: none']) .list-row-container .list-row")].map((row) => row.innerText.replace(/\s+/g, " ").trim().slice(0, 150)));
	w.note("editor", "offer list rows: " + JSON.stringify(rows));
	await w.shot(page, "offer_list_shows_store_sku");

	// an approved pack: its Store SKU is fixed
	await w.go(page, `/desk/pim-sellable-offer/${BOX}`);
	await page.waitForTimeout(1000);
	w.note("editor", "box offer: " + JSON.stringify(await offerState(page)));
	await w.shot(page, "approved_offer_store_sku_fixed");
	await w.setField(page, "quantity", 250);
	let r = await w.save(page);
	await w.shot(page, "approved_offer_quantity_change_refused");
	await w.messages(page);
	w.note("editor", "box offer, quantity 200 -> 250: " + JSON.stringify(r.msgs));
	await page.reload();
	await w.settle(page, 900);
	await w.setField(page, "pack_unit", "Box");
	r = await w.save(page);
	await w.messages(page);
	w.note("editor", "box offer, pack unit empty -> Box: " + JSON.stringify(r.msgs));
	await page.reload();
	await w.settle(page, 900);
	await w.setField(page, "display_label", "Box (200 pieces)");
	w.note("editor", "box offer after the refusals: " + JSON.stringify(await offerState(page)));

	// a new pack of the same item: the carton
	const made = await createDoc(page, "pim-sellable-offer", { offer_code: CARTON, display_label: "Carton (1,000 pieces)", sku: "CT-000007", quantity: 1000, pack_unit: "Carton" });
	await w.messages(page);
	w.note("editor", `carton offer saved as ${made}: ${JSON.stringify(await offerState(page))}`);
	await w.shot(page, "new_carton_offer_store_sku");
	// not approved yet, so the Store SKU follows the pack
	await w.setField(page, "quantity", 2000);
	r = await w.save(page);
	await w.messages(page);
	w.note("editor", "carton, quantity 1000 -> 2000 before any approval: " + JSON.stringify(await offerState(page)) + " " + JSON.stringify(r.msgs));
	await w.setField(page, "quantity", 1000);
	r = await w.save(page);
	await w.messages(page);
	w.note("editor", "carton set back to 1000: " + JSON.stringify(await offerState(page)));
	// find an offer by its Store SKU in a link box
	await w.go(page, "/desk/pim-listing/new");
	await page.waitForTimeout(800);
	const box = page.locator(`${VIS} .frappe-control[data-fieldname='sellable_offer'] input`).first();
	await box.click();
	await box.pressSequentially("CT-000007-", { delay: 20 });
	await page.waitForTimeout(1300);
	const offered = await page.evaluate(() => [...document.querySelectorAll(".page-container:not([style*='display: none']) .frappe-control[data-fieldname='sellable_offer'] [role='option']")].filter((o) => o.offsetParent).map((o) => o.innerText.trim().replace(/\s+/g, " ")));
	w.note("editor", 'listing form, offer box, typed "CT-000007-": ' + JSON.stringify(offered));
	await w.shot(page, "listing_offer_box_finds_by_store_sku");
	await page.keyboard.press("Escape");
	await s.browser.close();

	// ================= Reviewer
	s = await w.open("reviewer");
	page = s.page;
	await w.go(page, `/desk/pim-sellable-offer/${BOX}`);
	await page.waitForTimeout(1000);
	st = await w.formState(page);
	w.note("reviewer", `box offer: canWrite=${st.canWrite} buttons=${JSON.stringify(st.primary)} ${JSON.stringify(await offerState(page))}`);
	await w.shot(page, "offer_as_reviewer");
	await s.browser.close();
	w.finish();
})().catch((e) => {
	console.error(e);
	w.finish();
	process.exit(1);
});
