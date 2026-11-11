// Step 4 recheck after two fixes: the listing list shows the variant, and the SKU form's hint is drawn.
const w = require("../lib");

async function skuHint(page, sku) {
	await w.go(page, `/desk/pim-sku/${sku}`);
	await page.waitForTimeout(1500);
	return page.evaluate(() => {
		const control = document.querySelector(".page-container:not([style*='display: none']) .frappe-control[data-fieldname='variant_values']");
		const shown = control ? [...control.querySelectorAll(".help-box, .control-description, .grid-description, p")].filter((e) => e.offsetParent).map((e) => e.innerText.trim()).filter(Boolean) : [];
		return { shown: shown, labelReadOnly: cur_frm.fields_dict.variant_label.df.read_only, label: cur_frm.doc.variant_label };
	});
}

(async () => {
	const { browser, page } = await w.open("editor");
	await w.go(page, "/desk/pim-listing");
	await page.waitForTimeout(1200);
	const rows = await page.evaluate(() => [...document.querySelectorAll(".page-container:not([style*='display: none']) .list-row-container .list-row")].map((row) => row.innerText.replace(/\s+/g, " ").trim().slice(0, 150)));
	w.note("editor", "listing list rows: " + JSON.stringify(rows));
	await w.shot(page, "listing_list_with_variant_column");

	w.note("editor", "paint SKU form: " + JSON.stringify(await skuHint(page, "PIM-SKU-00003")));
	await w.shot(page, "sku_form_hint_for_paint");
	w.note("editor", "drill SKU form (family without variant dimensions): " + JSON.stringify(await skuHint(page, "PIM-SKU-00001")));
	await w.shot(page, "sku_form_hint_no_dimensions");
	await browser.close();
	w.finish();
})().catch((e) => {
	console.error(e);
	w.finish();
	process.exit(1);
});
