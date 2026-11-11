// Step 4 screen check: variant values on each SKU, listing names, and the paint's store plan.
// Works on the paint product entered in the step 1 walk.
const w = require("../lib");
const VIS = ".page-container:not([style*='display: none'])";
const MODEL = "azar_azartex_vinyl_matt";
const PROFILE = "PIM-WOO-00002";
const LISTINGS = ["PIM-LIST-00002", "PIM-LIST-00003", "PIM-LIST-00004", "PIM-LIST-00005"];
const OPEN = ".grid-row-open .form-in-grid";

async function panels(page) {
	return page.evaluate(() => ({
		readiness: cur_frm.doc.base_publication_readiness,
		state: cur_frm.doc.editorial_state,
		approval_current: cur_frm.doc.approval_current,
		spec: ((document.querySelector(".page-container:not([style*='display: none']) [data-fieldname='pim_specification_guidance']") || {}).innerText || "").replace(/\s+/g, " "),
		findings: ((document.querySelector(".page-container:not([style*='display: none']) [data-fieldname='open_quality_findings']") || {}).innerText || "").replace(/\s+/g, " "),
	}));
}

// Type into a link box inside the open row editor and pick the option that contains `want`.
async function pickInRow(page, fieldname, type, want) {
	const input = page.locator(`${OPEN} .frappe-control[data-fieldname='${fieldname}'] input:visible`).first();
	await input.click();
	await input.fill("");
	await input.pressSequentially(type, { delay: 20 });
	await page.waitForTimeout(1300);
	const offered = await page.evaluate((sel) => [...document.querySelectorAll(`${sel} [role='option']`)].filter((o) => o.offsetParent).map((o) => o.innerText.trim().replace(/\s+/g, " ")), `${OPEN} .frappe-control[data-fieldname='${fieldname}']`);
	const option = page.locator(`${OPEN} .frappe-control[data-fieldname='${fieldname}'] [role='option']:visible`, { hasText: want }).first();
	if (!(await option.isVisible().catch(() => false))) {
		w.note(page.role, `STUCK row box ${fieldname}: "${want}" not offered. Offered: ${JSON.stringify(offered)}`);
		return offered;
	}
	await option.click();
	await w.settle(page, 700);
	return offered;
}

async function addRowByHand(page) {
	await page.locator(`${VIS} [data-fieldname='variant_values'] .grid-add-row`).click();
	await w.settle(page, 500);
	await page.locator(`${VIS} [data-fieldname='variant_values'] .grid-row`).last().locator(".btn-open-row").first().click();
	await w.settle(page, 700);
}

async function closeRow(page) {
	await page.keyboard.press("Escape");
	await page.waitForTimeout(400);
}

// The other items: the same rows, through the form's own row API, then the form's Save.
async function setVariants(page, sku, litres, colourOption) {
	await w.go(page, `/desk/pim-sku/${sku}`);
	await page.evaluate(async ([value, option]) => {
		cur_frm.clear_table("variant_values");
		const volume = cur_frm.add_child("variant_values", { attribute: "volume" });
		const colour = cur_frm.add_child("variant_values", { attribute: "colour" });
		cur_frm.refresh_field("variant_values");
		await frappe.model.set_value(volume.doctype, volume.name, { measurement_value: value, measurement_uom: "Litre" });
		await frappe.model.set_value(colour.doctype, colour.name, "value_option", option);
		cur_frm.dirty();
	}, [litres, colourOption]);
	await w.settle(page, 400);
	const result = await w.save(page);
	const label = await page.evaluate(() => cur_frm.doc.variant_label);
	return { msgs: result.msgs, label };
}

async function act(page, route, action) {
	await w.go(page, route);
	const ok = await w.clickWorkflow(page, action);
	const msgs = await w.messages(page);
	const st = await w.formState(page);
	w.note(page.role, `${route.split("/").pop()}: "${action}" -> ${ok ? st.state : "NOT AVAILABLE"} ${msgs.length ? JSON.stringify(msgs) : ""}`);
	return ok;
}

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

(async () => {
	// ================= Editor
	let s = await w.open("editor");
	let page = s.page;
	await w.go(page, `/desk/pim-product-model/${MODEL}`);
	await page.waitForTimeout(1200);
	w.note("editor", "paint product before: " + JSON.stringify(await panels(page)));
	await page.locator(`${VIS} [data-fieldname='open_quality_findings']`).scrollIntoViewIfNeeded();
	await w.shot(page, "product_asks_for_values_on_each_sku");

	// one item entirely by hand
	await w.go(page, "/desk/pim-sku/PIM-SKU-00002");
	await page.waitForTimeout(1200);
	const hint = await page.evaluate(() => ((document.querySelector(".page-container:not([style*='display: none']) [data-fieldname='variant_values'] .help-box, .page-container:not([style*='display: none']) [data-fieldname='variant_values'] .grid-description") || {}).innerText || cur_frm.fields_dict.variant_values.df.description || "").replace(/\s+/g, " "));
	w.note("editor", "SKU form says: " + hint + " | label read-only: " + (await page.evaluate(() => cur_frm.fields_dict.variant_label.df.read_only)));
	await w.shot(page, "sku_form_variant_table_empty");
	await addRowByHand(page);
	const offeredDims = await pickInRow(page, "attribute", "o", "Volume");
	w.note("editor", "variant row offers these dimensions for 'o': " + JSON.stringify(offeredDims));
	const shown = await page.evaluate(() => [...document.querySelectorAll(".grid-row-open .form-in-grid .frappe-control")].filter((c) => c.offsetParent).map((c) => c.getAttribute("data-fieldname")));
	w.note("editor", "row editor fields after picking Volume: " + JSON.stringify(shown));
	const number = page.locator(`${OPEN} .frappe-control[data-fieldname='measurement_value'] input:visible`).first();
	await number.fill("4");
	await number.evaluate((el) => { el.dispatchEvent(new Event("change", { bubbles: true })); el.blur(); });
	await pickInRow(page, "measurement_uom", "Litre", "Litre");
	await w.shot(page, "sku_variant_row_volume");
	await closeRow(page);
	await addRowByHand(page);
	await pickInRow(page, "attribute", "Colour", "Colour");
	const offeredColours = await pickInRow(page, "value_option", "", "Cream");
	w.note("editor", "colour box offers: " + JSON.stringify(offeredColours));
	await w.shot(page, "sku_variant_row_colour");
	await closeRow(page);
	let r = await w.save(page);
	await w.messages(page);
	w.note("editor", `PIM-SKU-00002 saved by hand: label="${await page.evaluate(() => cur_frm.doc.variant_label)}" rows=${JSON.stringify(await page.evaluate(() => cur_frm.doc.variant_values.map((x) => [x.attribute, x.display_value])))} msgs=${JSON.stringify(r.msgs)}`);
	await w.shot(page, "sku_saved_label_written");

	for (const [sku, litres, option] of [["PIM-SKU-00003", 4, "colour-grey"], ["PIM-SKU-00004", 10, "colour-cream"], ["PIM-SKU-00005", 10, "colour-grey"], ["PIM-SKU-00008", 4, "colour-magnolia"], ["PIM-SKU-00009", 10, "colour-magnolia"]]) {
		const out = await setVariants(page, sku, litres, option);
		await w.messages(page);
		w.note("editor", `${sku}: label="${out.label}" ${out.msgs.length ? JSON.stringify(out.msgs) : ""}`);
	}
	// the item that carried a repeated label in the first walk: the same values are now refused
	const dup = await setVariants(page, "PIM-SKU-00006", 4, "colour-cream");
	await w.shot(page, "sku_repeated_combination_refused");
	await w.messages(page);
	w.note("editor", "PIM-SKU-00006 with 4 l / Cream again: " + JSON.stringify(dup.msgs));
	await page.reload();
	await w.settle(page, 800);
	const fixed = await setVariants(page, "PIM-SKU-00006", 20, "colour-cream");
	await w.messages(page);
	w.note("editor", `PIM-SKU-00006 corrected: label="${fixed.label}" ${JSON.stringify(fixed.msgs)}`);

	await w.go(page, "/desk/pim-sku");
	await w.shot(page, "sku_list_labels");
	await w.go(page, "/desk/pim-listing");
	await page.waitForTimeout(800);
	await w.shot(page, "listing_list_named");
	const titles = await page.evaluate(async () => (await frappe.db.get_list("PIM Listing", { fields: ["name", "listing_title"], order_by: "name asc", limit: 20 })).map((x) => x.listing_title));
	w.note("editor", "listing titles: " + JSON.stringify(titles));
	await w.go(page, `/desk/pim-product-model/${MODEL}`);
	await page.waitForTimeout(1200);
	w.note("editor", "paint product after the items have values: " + JSON.stringify(await panels(page)));
	await s.browser.close();

	// ================= re-approve the product (its items changed)
	s = await w.open("manager");
	await act(s.page, `/desk/pim-product-model/${MODEL}`, "Reopen");
	await s.browser.close();

	s = await w.open("editor");
	page = s.page;
	await w.go(page, `/desk/pim-product-model/${MODEL}`);
	// the two values typed on the product in the first walk no longer belong there
	const removed = await page.evaluate(() => {
		const before = (cur_frm.doc.attribute_values || []).map((row) => row.attribute);
		cur_frm.doc.attribute_values = (cur_frm.doc.attribute_values || []).filter((row) => !["volume", "colour"].includes(row.attribute));
		cur_frm.refresh_field("attribute_values");
		cur_frm.dirty();
		return before;
	});
	r = await w.save(page);
	await w.messages(page);
	w.note("editor", `product-level rows were ${JSON.stringify(removed)}; removed volume and colour; save msgs=${JSON.stringify(r.msgs)}; now ${JSON.stringify(await panels(page))}`);
	await page.locator(`${VIS} [data-fieldname='attribute_values']`).scrollIntoViewIfNeeded();
	await w.shot(page, "product_specs_without_variant_values");
	await act(page, `/desk/pim-product-model/${MODEL}`, "Submit for Review");
	await s.browser.close();

	s = await w.open("reviewer");
	await act(s.page, `/desk/pim-product-model/${MODEL}`, "Mark Reviewed");
	await w.go(s.page, "/desk/pim-listing");
	await s.page.waitForTimeout(800);
	await w.shot(s.page, "listing_list_as_reviewer");
	await s.browser.close();

	// ================= Manager: approve, prepare, plan
	s = await w.open("manager");
	page = s.page;
	await act(page, `/desk/pim-product-model/${MODEL}`, "Approve");
	for (const listing of LISTINGS) {
		await w.go(page, `/desk/pim-listing/${listing}`);
		await page.waitForTimeout(800);
		const st = await page.evaluate(() => ({ title: cur_frm.doc.listing_title, state: cur_frm.doc.editorial_state, own: cur_frm.doc.approval_current, product: cur_frm.doc.product_approval_current }));
		const ok = await groupButton(page, "Local preparation", "Prepare");
		const msgs = await w.messages(page);
		w.note("manager", `${listing} ${JSON.stringify(st)} prepare pressed=${ok} ${msgs.length ? JSON.stringify(msgs) : ""}`);
	}
	await w.go(page, `/desk/pim-listing/${LISTINGS[0]}`);
	await w.shot(page, "listing_form_titled");
	await w.go(page, `/desk/pim-woocommerce-publication-profile/${PROFILE}`);
	const pressed = await groupButton(page, "Publication", "Capture plan for review");
	await w.settle(page, 2500);
	const capture = await w.messages(page);
	const st = await w.formState(page);
	w.note("manager", `capture pressed=${pressed} -> ${st.doctype} ${st.name} ${capture.length ? JSON.stringify(capture) : ""}`);
	if (st.doctype === "PIM WooCommerce Plan Snapshot") {
		const plan = await page.evaluate(() => {
			const p = JSON.parse(cur_frm.doc.provider_plan);
			return {
				adapter: p.adapter.adapter_contract,
				publication: p.inputs.publication_contract,
				blockers: p.blocking_dependencies.map((b) => b.message),
				warnings: p.warnings,
				selectors: p.variable_parent.document.attributes.filter((a) => a.variation).map((a) => a.name + ": " + a.options.join(" | ")),
				specifications: p.variable_parent.document.attributes.filter((a) => !a.variation).map((a) => a.name + ": " + a.options.join(" | ")),
				preselected: p.variable_parent.document.default_attributes.map((a) => a.name + "=" + a.option),
				variations: p.variations.map((v) => v.document.attributes.map((a) => a.name + "=" + a.option).join(", ") + " [" + v.document.sku + "]"),
			};
		});
		w.note("manager", "plan: " + JSON.stringify(plan));
		const text = await page.evaluate(() => ((document.querySelector(".page-container:not([style*='display: none']) .form-layout") || {}).innerText || "").replace(/\s+/g, " ").slice(0, 1400));
		w.note("manager", "plan review screen: " + text);
		await w.shot(page, "plan_review_top");
		await page.mouse.wheel(0, 700);
		await page.waitForTimeout(500);
		await w.shot(page, "plan_review_variations");
	}
	await s.browser.close();
	w.finish();
})().catch((e) => {
	console.error(e);
	w.finish();
	process.exit(1);
});
