const w = require("../lib");

(async () => {
	const { browser, page } = await w.open("editor");
	await w.go(page, "/desk/pim-product-model/new");
	await w.setField(page, "product_model_code", "total_tidli20668");
	await w.setField(page, "product_name", "TOTAL 66 Nm Compact Brushless Cordless Impact Drill TIDLI20668");
	await w.setField(page, "product_family", "Power Drills");
	await w.setField(page, "brand", "TOTAL");
	await w.setField(page, "manufacturer_model", "TIDLI20668");
	await w.setField(page, "lifecycle_status", "Active");
	await w.setField(page, "primary_category", "Handheld Power Drills");
	await w.shot(page, "p9_product_before_first_save", { full: true });
	const rows0 = await page.evaluate(() => (cur_frm.doc.attribute_values || []).map((r) => ({ attribute: r.attribute, type: r.attribute_data_type })));
	w.note("editor", "attribute rows before first save: " + JSON.stringify(rows0));
	let r = await w.save(page);
	w.note("editor", "after first save: " + JSON.stringify(r.st));
	await w.shot(page, "p9_product_first_save", { full: true });
	await w.messages(page);
	const rows1 = await page.evaluate(() => (cur_frm.doc.attribute_values || []).map((r) => ({ attribute: r.attribute, type: r.attribute_data_type, display: r.display_value })));
	w.note("editor", "attribute rows after first save: " + JSON.stringify(rows1));
	const guidance = await page.evaluate(() => [...document.querySelectorAll(".page-container:not([style*='display: none']) [data-fieldname='pim_working_guidance'], .page-container:not([style*='display: none']) [data-fieldname='pim_specification_guidance'], .page-container:not([style*='display: none']) [data-fieldname='open_quality_findings']")].map((e) => e.innerText.trim().replace(/\s+/g, " ").slice(0, 900)));
	w.note("editor", "guidance panels: " + JSON.stringify(guidance));
	await browser.close();
	w.finish();
})().catch((e) => {
	console.error(e);
	w.finish();
	process.exit(1);
});
