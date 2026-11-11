// Screen checks for the three step 2 fixes, as the pilot logins.
const w = require("../lib");
const { createDoc } = require("../common");
const VIS = ".page-container:not([style*='display: none'])";

async function clickGroupButton(page, group, label) {
	const btn = page.locator(`${VIS} .page-actions button:has-text("${group}"), ${VIS} .form-inner-toolbar button:has-text("${group}")`).first();
	if (!(await btn.isVisible().catch(() => false))) return false;
	await btn.click();
	await page.waitForTimeout(600);
	const item = page.getByRole("menuitem", { name: label }).first();
	if (!(await item.isVisible().catch(() => false))) return false;
	await item.click();
	await w.settle(page, 2500);
	return true;
}

(async () => {
	// ---- 1. units in store text: capture product 9's plan again
	let s = await w.open("manager");
	await w.go(s.page, "/desk/pim-listing/PIM-LIST-00001");
	await clickGroupButton(s.page, "Local preparation", "Prepare");
	await w.messages(s.page);
	await w.go(s.page, "/desk/pim-woocommerce-publication-profile/PIM-WOO-00001");
	const ok = await clickGroupButton(s.page, "Publication", "Capture plan for review");
	await w.settle(s.page, 2500);
	await w.messages(s.page);
	const st = await w.formState(s.page);
	w.note("manager", `plan capture pressed=${ok}, now on ${st.doctype} ${st.name}`);
	if (st.doctype === "PIM WooCommerce Plan Snapshot") {
		const attrs = await s.page.evaluate(() => JSON.parse(cur_frm.doc.provider_plan).simple_product.document.attributes.map((a) => `${a.name}: ${a.options.join(", ")}`));
		w.note("manager", "store text for specifications in the new plan: " + JSON.stringify(attrs));
		// open the technical capture so the stored text is on screen
		await s.page.evaluate(() => {
			document.querySelectorAll(".page-container:not([style*='display: none']) details").forEach((d) => (d.open = true));
			const el = [...document.querySelectorAll(".page-container:not([style*='display: none']) pre, .page-container:not([style*='display: none']) code")].find((e) => /Newton Meter/.test(e.innerText));
			if (el) el.scrollIntoView({ block: "center" });
		});
		await s.page.waitForTimeout(600);
		await w.shot(s.page, "units_plan_after_fix");
	}

	// ---- 2. empty family
	await createDoc(s.page, "pim-product-family", { family_code: "gas_hose", family_name: "Gas Hose" }, {}, { shot: "empty_family" });
	await createDoc(s.page, "pim-category", { category_code: "gas_fittings", category_name: "Gas Fittings", parent_pim_category: "Hardware" });
	await s.browser.close();

	s = await w.open("editor");
	await createDoc(s.page, "pim-product-model", { product_model_code: "lpg_gas_hose_8mm", product_name: "8 mm LPG Gas Hose", product_family: "Gas Hose", lifecycle_status: "Active", primary_category: "Gas Fittings" });
	await w.go(s.page, "/desk/pim-product-model/lpg_gas_hose_8mm");
	const texts = await s.page.evaluate(() => ({
		spec: ((document.querySelector(".page-container:not([style*='display: none']) [data-fieldname='pim_specification_guidance']") || {}).innerText || "").replace(/\s+/g, " "),
		findings: ((document.querySelector(".page-container:not([style*='display: none']) [data-fieldname='open_quality_findings']") || {}).innerText || "").replace(/\s+/g, " "),
		readiness: cur_frm.doc.base_publication_readiness,
		open: cur_frm.doc.open_quality_issue_count,
		blocking: cur_frm.doc.blocking_quality_issue_count,
	}));
	w.note("editor", "product in an empty family: " + JSON.stringify(texts));
	await s.page.locator(`${VIS} [data-fieldname='open_quality_findings']`).scrollIntoViewIfNeeded();
	await w.shot(s.page, "empty_family_product_findings");
	await s.page.locator(`${VIS} [data-fieldname='pim_specification_guidance']`).scrollIntoViewIfNeeded();
	await w.shot(s.page, "empty_family_product_specification_panel");

	// ---- 3. product approval stale: the editor corrects customer text on an approved product
	await w.go(s.page, "/desk/pim-localized-content/total_tidli20668-en-GH");
	let cst = await w.formState(s.page);
	w.note("editor", "localized content of an approved product: canWrite=" + cst.canWrite);
	await w.setField(s.page, "meta_description", "TOTAL TIDLI20668 compact brushless cordless impact drill with 66 Nm maximum torque.");
	const r = await w.save(s.page);
	await w.messages(s.page);
	w.note("editor", "content saved: dirty=" + r.st.dirty);
	const flags = await s.page.evaluate(async () => ({
		product: (await frappe.db.get_value("PIM Product Model", "total_tidli20668", ["editorial_state", "approval_current"])).message,
		listing: (await frappe.db.get_value("PIM Listing", "PIM-LIST-00001", ["editorial_state", "approval_current", "product_approval_current"])).message,
	}));
	w.note("editor", "after the text change: " + JSON.stringify(flags));
	await w.go(s.page, "/desk/pim-listing");
	await w.shot(s.page, "stale_listing_list_editor");
	const indicators = await s.page.evaluate(() => [...document.querySelectorAll(".page-container:not([style*='display: none']) .list-row-container")].map((row) => (row.querySelector(".list-subject") || {}).innerText.trim().replace(/\s+/g, " ") + " -> " + ((row.querySelector(".indicator-pill") || {}).innerText || "").trim()));
	w.note("editor", "listing list indicators: " + JSON.stringify(indicators));
	await s.browser.close();

	s = await w.open("manager");
	await w.go(s.page, "/desk/pim-listing/PIM-LIST-00001");
	await s.page.waitForTimeout(1200);
	const guidance = await s.page.evaluate(() => ((document.querySelector(".page-container:not([style*='display: none']) [data-fieldname='pim_working_guidance']") || {}).innerText || "").replace(/\s+/g, " "));
	w.note("manager", "listing form guidance: " + guidance);
	const buttons = await s.page.evaluate(() => [...document.querySelectorAll(".page-container:not([style*='display: none']) .page-actions button")].filter((b) => b.offsetParent).map((b) => b.innerText.trim()).filter(Boolean));
	w.note("manager", "listing form buttons while the product is stale: " + JSON.stringify(buttons));
	await w.shot(s.page, "stale_listing_form_manager");
	await w.go(s.page, "/desk/product-information-management");
	await w.shot(s.page, "stale_workspace_manager");
	await s.browser.close();
	w.finish();
})().catch((e) => {
	console.error(e);
	w.finish();
	process.exit(1);
});
