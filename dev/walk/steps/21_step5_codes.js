// Step 5 screen check: every SKU has a permanent PIM code, and the store plan uses it.
// Works on the paint product entered in the step 1 walk. The Manager goes first, while the
// paint is still approved; the Editor then adds one more item, which makes the approval out of date.
const w = require("../lib");
const VIS = ".page-container:not([style*='display: none'])";
const MODEL = "azar_azartex_vinyl_matt";
const PROFILE = "PIM-WOO-00002";
const LISTINGS = ["PIM-LIST-00002", "PIM-LIST-00003", "PIM-LIST-00004", "PIM-LIST-00005"];
const FREE_ITEM = "AZAR-AZARTEX-20L-GREY";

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

async function codeField(page) {
	return page.evaluate(() => {
		const field = cur_frm.fields_dict.sku_code;
		const control = document.querySelector(".page-container:not([style*='display: none']) .frappe-control[data-fieldname='sku_code']");
		return {
			value: cur_frm.doc.sku_code || null,
			label: field.df.label,
			read_only: !!field.df.read_only,
			shown: !!(control && control.offsetParent),
			has_input: !!(control && control.querySelector("input:not([disabled])") && control.querySelector("input:not([disabled])").offsetParent),
			text: control ? control.innerText.replace(/\s+/g, " ").trim() : null,
			title: (document.querySelector(".page-container:not([style*='display: none']) .title-text") || {}).innerText,
		};
	});
}

async function listRows(page) {
	return page.evaluate(() => [...document.querySelectorAll(".page-container:not([style*='display: none']) .list-row-container .list-row")].map((row) => row.innerText.replace(/\s+/g, " ").trim().slice(0, 140)));
}

(async () => {
	// ================= Manager: the paint's snapshots are out of date; prepare again and read the plan
	let s = await w.open("manager");
	let page = s.page;
	for (const listing of LISTINGS) {
		await w.go(page, `/desk/pim-listing/${listing}`);
		await page.waitForTimeout(800);
		const before = await page.evaluate(() => ((document.querySelector(".page-container:not([style*='display: none']) [data-fieldname='pim_listing_snapshot']") || document.querySelector(".page-container:not([style*='display: none']) .form-dashboard") || {}).innerText || "").replace(/\s+/g, " ").slice(0, 260));
		if (listing === LISTINGS[0]) await w.shot(page, "listing_before_prepare");
		const ok = await groupButton(page, "Local preparation", "Prepare");
		const msgs = await w.messages(page);
		w.note("manager", `${listing} before: "${before}" | prepare pressed=${ok} ${msgs.length ? JSON.stringify(msgs) : ""}`);
	}
	await w.go(page, `/desk/pim-woocommerce-publication-profile/${PROFILE}`);
	const pressed = await groupButton(page, "Publication", "Capture plan for review");
	await w.settle(page, 2500);
	const capture = await w.messages(page);
	let st = await w.formState(page);
	w.note("manager", `capture pressed=${pressed} -> ${st.doctype} ${st.name} ${capture.length ? JSON.stringify(capture) : ""}`);
	if (st.doctype === "PIM WooCommerce Plan Snapshot") {
		const plan = await page.evaluate(() => {
			const p = JSON.parse(cur_frm.doc.provider_plan);
			return {
				blockers: p.blocking_dependencies.map((b) => b.message),
				warnings: p.warnings,
				variations: p.variations.map((v) => v.document.attributes.map((a) => a.name + "=" + a.option).join(", ") + " [store SKU " + v.document.sku + "]"),
			};
		});
		w.note("manager", "plan: " + JSON.stringify(plan));
		await w.shot(page, "plan_review_top");
		await page.mouse.wheel(0, 700);
		await page.waitForTimeout(500);
		await w.shot(page, "plan_review_variations_show_ct_codes");
		const text = await page.evaluate(() => ((document.querySelector(".page-container:not([style*='display: none']) .form-layout") || {}).innerText || "").replace(/\s+/g, " "));
		const seen = (text.match(/CT-\d{6}/g) || []).filter((v, i, a) => a.indexOf(v) === i);
		w.note("manager", "codes a person can read on the plan review screen: " + JSON.stringify(seen) + " | old item codes on it: " + JSON.stringify((text.match(/AZAR-AZARTEX-[0-9A-Z-]+/g) || []).filter((v, i, a) => a.indexOf(v) === i)));
	}
	await w.go(page, "/desk/pim-sku/PIM-SKU-00002");
	await page.waitForTimeout(800);
	w.note("manager", "SKU form code field: " + JSON.stringify(await codeField(page)));
	await s.browser.close();

	// ================= Editor
	s = await w.open("editor");
	page = s.page;
	await w.go(page, "/desk/pim-sku");
	await page.waitForTimeout(1000);
	w.note("editor", "SKU list rows: " + JSON.stringify(await listRows(page)));
	await w.shot(page, "sku_list_shows_codes");

	await w.go(page, "/desk/pim-sku/PIM-SKU-00002");
	await page.waitForTimeout(1000);
	w.note("editor", "existing SKU form code field: " + JSON.stringify(await codeField(page)));
	await w.shot(page, "sku_form_shows_code");

	// a new item
	await w.go(page, "/desk/pim-sku/new");
	await page.waitForTimeout(800);
	w.note("editor", "new SKU form, before saving, code field: " + JSON.stringify(await codeField(page)));
	await w.setField(page, "product_model", MODEL, { search: "Azar" });
	await w.setField(page, "erp_item", FREE_ITEM, { search: "20L-GREY" });
	await page.evaluate(async () => {
		const volume = cur_frm.add_child("variant_values", { attribute: "volume" });
		const colour = cur_frm.add_child("variant_values", { attribute: "colour" });
		cur_frm.refresh_field("variant_values");
		await frappe.model.set_value(volume.doctype, volume.name, { measurement_value: 20, measurement_uom: "Litre" });
		await frappe.model.set_value(colour.doctype, colour.name, "value_option", "colour-grey");
		cur_frm.dirty();
	});
	await w.settle(page, 400);
	await w.shot(page, "new_sku_before_save");
	const saved = await w.save(page);
	await w.messages(page);
	st = await w.formState(page);
	const made = await codeField(page);
	w.note("editor", `new SKU saved as ${st.name}: ${JSON.stringify(made)} label="${await page.evaluate(() => cur_frm.doc.variant_label)}" msgs=${JSON.stringify(saved.msgs)}`);
	await w.shot(page, "new_sku_saved_with_code");
	const newSku = st.name;

	// the code cannot be changed, also not by going around the form
	const forced = await page.evaluate(async (name) => {
		try {
			const r = await frappe.xcall("frappe.client.set_value", { doctype: "PIM SKU", name: name, fieldname: "sku_code", value: "CT-999999" });
			return { answered: r.sku_code };
		} catch (e) {
			return { refused: String((e && e.message) || e).slice(0, 200) };
		}
	}, newSku);
	await w.messages(page);
	const after = await page.evaluate(async (name) => (await frappe.db.get_value("PIM SKU", name, "sku_code")).message.sku_code, newSku);
	w.note("editor", `tried to set the code to CT-999999 around the form: ${JSON.stringify(forced)}; stored code is ${after}`);

	// find an item by its code: the list, and a link box
	await w.go(page, `/desk/pim-sku?sku_code=${made.value}`);
	await page.waitForTimeout(1200);
	w.note("editor", `SKU list filtered on ${made.value}: ` + JSON.stringify(await listRows(page)));
	await w.shot(page, "sku_list_filtered_by_code");
	await w.go(page, "/desk/pim-sellable-offer/new");
	await page.waitForTimeout(800);
	const box = page.locator(`${VIS} .frappe-control[data-fieldname='sku'] input`).first();
	await box.click();
	await box.pressSequentially("CT-000003", { delay: 20 });
	await page.waitForTimeout(1300);
	const offered = await page.evaluate(() => [...document.querySelectorAll(".page-container:not([style*='display: none']) .frappe-control[data-fieldname='sku'] [role='option']")].filter((o) => o.offsetParent).map((o) => o.innerText.trim().replace(/\s+/g, " ")));
	w.note("editor", 'offer form, SKU box, typed "CT-000003": ' + JSON.stringify(offered));
	await w.shot(page, "offer_sku_box_finds_by_code");
	await page.keyboard.press("Escape");

	await w.go(page, `/desk/pim-product-model/${MODEL}`);
	await page.waitForTimeout(1000);
	w.note("editor", "paint product after the new item: " + JSON.stringify(await page.evaluate(() => ({ state: cur_frm.doc.editorial_state, approval_current: cur_frm.doc.approval_current, readiness: cur_frm.doc.base_publication_readiness }))));
	await s.browser.close();

	// ================= Reviewer
	s = await w.open("reviewer");
	page = s.page;
	await w.go(page, `/desk/pim-sku/${newSku}`);
	await page.waitForTimeout(1000);
	st = await w.formState(page);
	w.note("reviewer", `new SKU form: canWrite=${st.canWrite} buttons=${JSON.stringify(st.primary)} code field: ${JSON.stringify(await codeField(page))}`);
	await w.shot(page, "sku_form_as_reviewer");
	await w.go(page, "/desk/pim-sku");
	await page.waitForTimeout(1000);
	await w.shot(page, "sku_list_as_reviewer");
	await s.browser.close();
	w.finish();
})().catch((e) => {
	console.error(e);
	w.finish();
	process.exit(1);
});
