// Screen check of five rough spots smoothed after the pilot build (0.10):
// Store SKU on a listing, choices in order on a plan, "has no manufacturer model",
// units limited per measurement, and the notice for a mixed selection in a list.
// Works on the walk data of pilot.localhost (paint, screws, gas hose).
const w = require("../lib");
const VIS = ".page-container:not([style*='display: none'])";
const PAINT_PROFILE = "PIM-WOO-00002";
const PAINT_LISTINGS = ["PIM-LIST-00002", "PIM-LIST-00003", "PIM-LIST-00004", "PIM-LIST-00005"];
const HOSE = "lpg_gas_hose_8mm";

async function groupButton(page, group, label) {
	const btn = page.locator(`${VIS} .page-actions button:has-text("${group}"), ${VIS} .form-inner-toolbar button:has-text("${group}")`).first();
	if (!(await btn.isVisible().catch(() => false))) return false;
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

async function findings(page) {
	return page.evaluate(() => ((document.querySelector(".page-container:not([style*='display: none']) [data-fieldname='open_quality_findings']") || {}).innerText || "").replace(/\s+/g, " ").slice(0, 260));
}

(async () => {
	// ================= Manager: say which unit Volume is given in
	let s = await w.open("manager");
	let page = s.page;
	await w.go(page, "/desk/pim-attribute/volume");
	await page.waitForTimeout(900);
	const had = await page.evaluate(() => (cur_frm.doc.allowed_units || []).map((r) => r.uom));
	if (!had.includes("Litre")) {
		await page.evaluate(() => {
			cur_frm.add_child("allowed_units", { uom: "Litre" });
			cur_frm.refresh_field("allowed_units");
			cur_frm.dirty();
		});
		const r = await w.save(page);
		await w.messages(page);
		w.note("manager", "Volume: allowed units set to Litre " + JSON.stringify(r.msgs));
	}
	await page.locator(`${VIS} [data-fieldname='allowed_units']`).scrollIntoViewIfNeeded().catch(() => {});
	await w.shot(page, "attribute_allowed_units");

	// a mixed selection in the product list says why no action is offered
	await w.go(page, "/desk/pim-product-model");
	await page.waitForTimeout(1200);
	const states = await page.evaluate(() => [...document.querySelectorAll(".page-container:not([style*='display: none']) .list-row-container .list-row")].map((row) => row.innerText.replace(/\s+/g, " ").trim().slice(0, 70)));
	w.note("manager", "product list rows: " + JSON.stringify(states));
	const boxes = page.locator(`${VIS} .list-row-container .list-row-checkbox`);
	const count = await boxes.count();
	for (let i = 0; i < count; i++) await boxes.nth(i).check({ force: true }).catch(() => {});
	await page.waitForTimeout(900);
	const notice = await page.evaluate(() => {
		const text = document.body.innerText;
		const at = text.indexOf("The ticked rows are in different stages");
		return at === -1 ? null : text.slice(at, at + 160).replace(/\s+/g, " ");
	});
	w.note("manager", `ticked ${count} rows in different stages; notice on screen: ${JSON.stringify(notice)}`);
	await w.shot(page, "mixed_selection_notice");
	await s.browser.close();

	// ================= Editor
	s = await w.open("editor");
	page = s.page;
	// units: the Volume box on a paint item offers Litre only, and another unit is refused
	await w.go(page, "/desk/pim-sku/PIM-SKU-00010");
	await page.waitForTimeout(1200);
	const offered = await page.evaluate(async () => {
		// Asked the way a unit box asks: through Frappe's link search with the PIM's query.
		const ask = (attribute, n) => frappe.call({ method: "frappe.desk.search.search_link", args: { doctype: "UOM", txt: "", query: "cetech_pim.services.attributes.unit_query", filters: { attribute: attribute }, page_length: n } });
		const r = await ask("volume", 20);
		const all = await ask("length", 300);
		return { for_volume: (r.message || []).map((x) => x.value), for_a_measurement_without_a_list: (all.message || []).length };
	});
	w.note("editor", "unit box for Volume offers: " + JSON.stringify(offered));
	await page.locator(`${VIS} [data-fieldname='variant_values'] .grid-row`).first().locator(".btn-open-row").first().click().catch(() => {});
	await w.settle(page, 700);
	const unitInput = page.locator(".grid-row-open .form-in-grid .frappe-control[data-fieldname='measurement_uom'] input:visible").first();
	if (await unitInput.isVisible().catch(() => false)) {
		await unitInput.click();
		await unitInput.fill("");
		await page.waitForTimeout(1300);
		const shown = await page.evaluate(() => [...document.querySelectorAll(".grid-row-open .form-in-grid .frappe-control[data-fieldname='measurement_uom'] [role='option']")].filter((o) => o.offsetParent).map((o) => o.innerText.trim().replace(/\s+/g, " ")));
		w.note("editor", "what the unit box shows on screen: " + JSON.stringify(shown));
		await w.shot(page, "unit_box_offers_only_litre");
	} else w.note("editor", "the row editor's unit box was not visible; the offer was read from the server only");
	await page.keyboard.press("Escape");
	await page.keyboard.press("Escape");
	await page.evaluate(async () => {
		const row = (cur_frm.doc.variant_values || []).find((x) => x.attribute === "volume");
		await frappe.model.set_value(row.doctype, row.name, "measurement_uom", "Kg");
		cur_frm.dirty();
	});
	let r = await w.save(page);
	await w.shot(page, "wrong_unit_refused");
	await w.messages(page);
	w.note("editor", "Volume in Kg: " + JSON.stringify(r.msgs));
	await page.reload();
	await w.settle(page, 900);

	// has no manufacturer model
	await w.go(page, `/desk/pim-product-model/${HOSE}`);
	await page.waitForTimeout(1200);
	w.note("editor", "gas hose before: " + (await findings(page)));
	await w.setField(page, "no_manufacturer_model", 1);
	r = await w.save(page);
	await w.messages(page);
	await page.waitForTimeout(800);
	w.note("editor", "gas hose with Has No Manufacturer Model ticked: " + (await findings(page)) + " " + JSON.stringify(r.msgs));
	await page.locator(`${VIS} .frappe-control[data-fieldname='no_manufacturer_model']`).scrollIntoViewIfNeeded();
	await w.shot(page, "has_no_manufacturer_model");

	// Store SKU on a listing
	await w.go(page, "/desk/pim-listing/PIM-LIST-00008");
	await page.waitForTimeout(1000);
	w.note("editor", "screws box listing: " + JSON.stringify(await page.evaluate(() => ({ title: cur_frm.doc.listing_title, store_sku: cur_frm.doc.store_sku, shown: !!(document.querySelector(".page-container:not([style*='display: none']) .frappe-control[data-fieldname='store_sku']") || {}).offsetParent }))));
	await page.locator(`${VIS} .frappe-control[data-fieldname='store_sku']`).scrollIntoViewIfNeeded().catch(() => {});
	await w.shot(page, "listing_shows_store_sku");
	await w.go(page, "/desk/pim-listing?store_sku=CT-000007-PK200");
	await page.waitForTimeout(1200);
	const rows = await page.evaluate(() => [...document.querySelectorAll(".page-container:not([style*='display: none']) .list-row-container .list-row")].map((row) => row.innerText.replace(/\s+/g, " ").trim().slice(0, 90)));
	w.note("editor", "listing list filtered on Store SKU CT-000007-PK200: " + JSON.stringify(rows));
	await s.browser.close();

	// ================= Manager: the paint plan lists volumes by size
	s = await w.open("manager");
	page = s.page;
	for (const listing of PAINT_LISTINGS) {
		await w.go(page, `/desk/pim-listing/${listing}`);
		await page.waitForTimeout(700);
		const ok = await groupButton(page, "Local preparation", "Prepare");
		const msgs = await w.messages(page);
		if (!ok || msgs.length) w.note("manager", `${listing}: prepare pressed=${ok} ${JSON.stringify(msgs)}`);
	}
	await w.go(page, `/desk/pim-woocommerce-publication-profile/${PAINT_PROFILE}`);
	const pressed = await groupButton(page, "Publication", "Capture plan for review");
	await w.settle(page, 2500);
	const capture = await w.messages(page);
	const st = await w.formState(page);
	if (st.doctype === "PIM WooCommerce Plan Snapshot") {
		const plan = await page.evaluate(() => {
			const p = JSON.parse(cur_frm.doc.provider_plan);
			return {
				contracts: [p.inputs.publication_contract, p.adapter.adapter_contract],
				blockers: p.blocking_dependencies.map((b) => b.message),
				selectors: p.variable_parent.document.attributes.filter((a) => a.variation).map((a) => a.name + ": " + a.options.join(" | ")),
				preselected: p.variable_parent.document.default_attributes.map((a) => a.name + "=" + a.option),
			};
		});
		w.note("manager", "paint plan: " + JSON.stringify(plan));
		await w.shot(page, "paint_plan_choices_in_order");
	} else w.note("manager", `STUCK paint plan not captured (pressed=${pressed}) ${JSON.stringify(capture)}`);
	await s.browser.close();
	w.finish();
})().catch((e) => {
	console.error(e);
	w.finish();
	process.exit(1);
});
