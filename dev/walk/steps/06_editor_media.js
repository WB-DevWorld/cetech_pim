const w = require("../lib");
const { createDoc } = require("../common");
const path = require("path");
const VIS = ".page-container:not([style*='display: none'])";

(async () => {
	const { browser, page } = await w.open("editor");

	// Attach the image to the product itself, then look for it from the media asset form.
	await w.go(page, "/desk/pim-product-model/total_tidli20668");
	await page.locator(`${VIS} .form-sidebar .add-attachment-btn`).first().click();
	await w.settle(page, 800);
	await page.locator(".modal.show input[type=file]").first().setInputFiles(path.join(__dirname, "..", "placeholder_product_image.png"));
	await w.settle(page, 800);
	await page.locator('.modal.show button:has-text("Upload")').last().click();
	await w.settle(page, 2500);
	await w.messages(page, false);
	await w.shot(page, "p9_after_upload_on_product");
	const files = await page.evaluate(async () => {
		const r = await frappe.call({ method: "frappe.desk.search.search_link", args: { doctype: "File", txt: "placeholder" } });
		return r.message;
	});
	w.note("editor", "Frappe File box now offers for 'placeholder': " + JSON.stringify(files));

	await w.go(page, "/desk/pim-media-asset/new");
	await w.setField(page, "asset_code", "total_tidli20668_main");
	await w.setField(page, "asset_name", "TOTAL TIDLI20668 main image (placeholder)");
	await w.setField(page, "asset_kind", "Image");
	const picked = await w.setField(page, "file", "placeholder");
	await w.shot(page, "p9_media_asset_file_picked");
	const r = await w.save(page);
	await w.messages(page);
	await w.shot(page, "p9_media_asset_saved");
	w.note("editor", "media asset save: picked=" + picked + " " + JSON.stringify(r.st) + " " + JSON.stringify(await page.evaluate(() => ({ file: cur_frm.doc.file, file_name: cur_frm.doc.file_name, is_private: cur_frm.doc.is_private, url: cur_frm.doc.file_url }))));

	await createDoc(page, "pim-product-media", { product_model: "TOTAL 66 Nm", media_asset: "TOTAL TIDLI20668", media_role: "Primary Image" }, {}, { shot: "p9_product_media" });

	// Where does the product stand now?
	await w.go(page, "/desk/pim-product-model/total_tidli20668");
	await w.shot(page, "p9_product_top_after_entry");
	const health = await page.evaluate(() => ({ score: cur_frm.doc.completeness_score, state: cur_frm.doc.completeness_state, readiness: cur_frm.doc.base_publication_readiness, open: cur_frm.doc.open_quality_issue_count, blocking: cur_frm.doc.blocking_quality_issue_count, findings: (document.querySelector(".page-container:not([style*='display: none']) [data-fieldname='open_quality_findings']") || {}).innerText }));
	w.note("editor", "product health: " + JSON.stringify(health));
	await page.locator(`${VIS} [data-fieldname='completeness_score']`).scrollIntoViewIfNeeded();
	await w.shot(page, "p9_product_health");
	await w.go(page, "/desk/pim-listing");
	await w.shot(page, "p9_listing_list");
	await browser.close();
	w.finish();
})().catch((e) => {
	console.error(e);
	w.finish();
	process.exit(1);
});
