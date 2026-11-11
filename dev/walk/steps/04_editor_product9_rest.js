const w = require("../lib");
const { createDoc } = require("../common");
const path = require("path");
const MODEL = "total_tidli20668";
const VIS = ".page-container:not([style*='display: none'])";

(async () => {
	const { browser, page } = await w.open("editor");

	// --- specifications on the product
	await w.go(page, `/desk/pim-product-model/${MODEL}`);
	await page.locator(`${VIS} [data-fieldname='attribute_values']`).scrollIntoViewIfNeeded();
	await w.shot(page, "p9_specs_empty");
	// add one row through the grid the way a person would, to see the row editor
	await page.locator(`${VIS} [data-fieldname='attribute_values'] .grid-add-row`).click();
	await w.settle(page, 500);
	await page.locator(`${VIS} [data-fieldname='attribute_values'] .grid-row`).last().locator(".btn-open-row").first().click().catch(() => {});
	await w.settle(page, 600);
	await w.shot(page, "p9_spec_row_editor_blank");
	const shown = () => page.evaluate(() => [...document.querySelectorAll(".grid-row-open .frappe-control")].filter((c) => c.offsetParent).map((c) => c.getAttribute("data-fieldname")));
	w.note("editor", "spec row editor, fields shown before choosing an attribute: " + JSON.stringify(await shown()));
	await page.evaluate(() => {
		const row = cur_frm.doc.attribute_values[cur_frm.doc.attribute_values.length - 1];
		return frappe.model.set_value(row.doctype, row.name, "attribute", "max_torque");
	});
	await w.settle(page, 800);
	w.note("editor", "spec row editor, fields shown for a Measurement attribute: " + JSON.stringify(await shown()));
	await page.evaluate(() => {
		const row = cur_frm.doc.attribute_values[cur_frm.doc.attribute_values.length - 1];
		return frappe.model.set_value(row.doctype, row.name, { measurement_value: 66, measurement_uom: "Newton Meter" });
	});
	await w.settle(page, 500);
	await w.shot(page, "p9_spec_row_editor_torque");
	const uomCount = await page.evaluate(async () => {
		const r = await frappe.call({ method: "frappe.desk.search.search_link", args: { doctype: "UOM", txt: "", page_length: 300 } });
		return (r.message || []).length;
	});
	w.note("editor", `unit box for a measurement offers ${uomCount} units (first page; no restriction by attribute)`);
	await page.keyboard.press("Escape");
	await page.evaluate(() => {
		const row = cur_frm.add_child("attribute_values", { attribute: "motor_type" });
		cur_frm.refresh_field("attribute_values");
		return frappe.model.set_value(row.doctype, row.name, "value_option", "motor_type-brushless");
	});
	await page.evaluate(() => {
		const row = cur_frm.add_child("attribute_values", { attribute: "power_source" });
		cur_frm.refresh_field("attribute_values");
		return frappe.model.set_value(row.doctype, row.name, "value_text", "Cordless (battery)");
	});
	await w.settle(page, 500);
	let r = await w.save(page);
	await w.messages(page);
	await page.locator(`${VIS} [data-fieldname='attribute_values']`).scrollIntoViewIfNeeded();
	await w.shot(page, "p9_specs_saved");
	w.note("editor", "specs saved rows: " + JSON.stringify(await page.evaluate(() => cur_frm.doc.attribute_values.map((x) => [x.attribute, x.display_value]))));

	// --- image: media asset, then placement
	await w.go(page, "/desk/pim-media-asset/new");
	await w.setField(page, "asset_code", "total_tidli20668_main");
	await w.setField(page, "asset_name", "TOTAL TIDLI20668 main image (placeholder)");
	await w.setField(page, "asset_kind", "Image");
	await w.shot(page, "p9_media_asset_new");
	const fileOffered = await w.setField(page, "file", "placeholder");
	w.note("editor", "media asset 'file' box offered a file before any upload: " + fileOffered);
	r = await w.save(page);
	await w.shot(page, "p9_media_asset_first_save");
	await w.messages(page);
	w.note("editor", "media asset after first save: " + JSON.stringify(r.st));
	if (!r.st.isNew) {
		await page.locator(`${VIS} .form-sidebar .add-attachment-btn`).first().click().catch((e) => w.note("editor", "no attachment button: " + e.message.slice(0, 80)));
		await w.settle(page, 800);
		await w.shot(page, "p9_upload_dialog");
		const input = page.locator(".modal.show input[type=file]").first();
		if (await input.count()) {
			await input.setInputFiles(path.join(__dirname, "..", "placeholder_product_image.png"));
			await w.settle(page, 800);
			await w.shot(page, "p9_upload_dialog_file_chosen");
			await page.locator(".modal.show .btn-primary:visible").first().click();
			await w.settle(page, 2500);
			await w.messages(page, false);
			await w.shot(page, "p9_after_upload");
		} else w.note("editor", "STUCK upload dialog has no file input");
		const files = await page.evaluate(async () => {
			const r = await frappe.call({ method: "frappe.desk.search.search_link", args: { doctype: "File", txt: "" } });
			return r.message;
		});
		w.note("editor", "file box now offers: " + JSON.stringify(files));
		await w.go(page, `/desk/pim-media-asset/total_tidli20668_main`);
		const picked = await w.setField(page, "file", "placeholder_product_image");
		await w.shot(page, "p9_media_asset_pick_file");
		if (!picked && files && files.length) {
			await page.evaluate((v) => cur_frm.set_value("file", v), files[0].value);
			w.note("editor", "file had to be set by its record id " + files[0].value);
		}
		r = await w.save(page);
		await w.messages(page);
		await w.shot(page, "p9_media_asset_saved");
		w.note("editor", "media asset: " + JSON.stringify(await page.evaluate(() => ({ file: cur_frm.doc.file, file_name: cur_frm.doc.file_name, is_private: cur_frm.doc.is_private, url: cur_frm.doc.file_url }))));
	}
	await createDoc(page, "pim-product-media", { product_model: "TOTAL 66 Nm", media_asset: "TOTAL TIDLI20668", media_role: "Primary Image" }, {}, { shot: "p9_product_media" });

	// --- customer text
	await createDoc(
		page,
		"pim-localized-content",
		{
			product_model: "TOTAL 66 Nm",
			locale: "en-GH",
			title: "TOTAL 66 Nm Compact Brushless Cordless Impact Drill TIDLI20668",
			slug: "total-66nm-compact-brushless-cordless-impact-drill-tidli20668",
			short_description: "Compact brushless cordless impact drill from TOTAL with 66 Nm maximum torque. Model TIDLI20668.",
			long_description: "<p>The TOTAL TIDLI20668 is a compact cordless impact drill with a brushless motor and 66 Nm of maximum torque.</p>",
			seo_title: "TOTAL 66 Nm Brushless Cordless Impact Drill TIDLI20668",
			meta_description: "TOTAL TIDLI20668 compact brushless cordless impact drill, 66 Nm maximum torque.",
		},
		{},
		{ shot: "p9_content" }
	);

	// --- SKU, offer, listing
	const sku = await createDoc(page, "pim-sku", { product_model: "TOTAL 66 Nm", erp_item: "TIDLI20668" }, {}, { shot: "p9_sku" });
	await createDoc(page, "pim-sellable-offer", { offer_code: "total_tidli20668_unit", display_label: "1 unit", sku: "TIDLI20668", quantity: 1 }, {}, { shot: "p9_offer" });
	await createDoc(page, "pim-listing", { sellable_offer: "1 unit", sales_surface: "CETECH web store", locale: "en-GH" }, { listing_audiences: [{ audience: "retail" }] }, { shot: "p9_listing" });

	await browser.close();
	w.finish();
})().catch((e) => {
	console.error(e);
	w.finish();
	process.exit(1);
});
