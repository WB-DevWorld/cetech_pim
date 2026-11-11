const w = require("./lib");

// Open /desk/<slug>/new, type the fields, add child rows, press Save. Returns the saved name or null.
async function createDoc(page, slug, fields, children = {}, opts = {}) {
	await w.go(page, `/desk/${slug}/new`);
	let st = await w.formState(page);
	if (!st.form || !st.primary.includes("Save")) {
		await w.messages(page);
		w.note(page.role, `STUCK cannot create ${slug}: form=${st.form} buttons=${JSON.stringify(st.primary)}`);
		if (opts.shot) await w.shot(page, `${opts.shot}_cannot_create`);
		return null;
	}
	for (const [k, v] of Object.entries(fields)) {
		const ok = await w.setField(page, k, v);
		if (!ok) w.note(page.role, `STUCK ${slug}.${k} could not be set to "${v}"`);
	}
	for (const [table, rows] of Object.entries(children)) {
		await page.evaluate(
			([t, rs]) => {
				rs.forEach((r) => cur_frm.add_child(t, r));
				cur_frm.refresh_field(t);
				cur_frm.dirty();
			},
			[table, rows]
		);
		await w.settle(page, 300);
	}
	if (opts.beforeSave) await opts.beforeSave(page);
	if (opts.shot) await w.shot(page, `${opts.shot}_filled`, { full: true });
	const { msgs, st: after } = await w.save(page);
	if (after.isNew || msgs.some((m) => m.startsWith("dialog"))) {
		if (opts.shot || after.isNew) await w.shot(page, `${opts.shot || slug}_save_message`);
		await w.messages(page);
	}
	if (after.isNew) {
		w.note(page.role, `STUCK ${slug} not saved`);
		return null;
	}
	w.note(page.role, `saved ${after.doctype} ${after.name}`);
	if (opts.shot) await w.shot(page, `${opts.shot}_saved`, { full: true });
	return after.name;
}

module.exports = { createDoc };

const path = require("path");
const VIS = ".page-container:not([style*='display: none'])";

// Editor route found in the walk: attach the picture to the product, then point a media asset at it.
async function addPrimaryImage(page, model, modelSearch, assetCode, assetName, tag) {
	await w.go(page, `/desk/pim-product-model/${model}`);
	await page.locator(`${VIS} .form-sidebar .add-attachment-btn`).first().click();
	await w.settle(page, 800);
	await page.locator(".modal.show input[type=file]").first().setInputFiles(path.join(__dirname, "placeholder_product_image.png"));
	await w.settle(page, 800);
	await page.locator('.modal.show button:has-text("Upload")').last().click();
	await w.settle(page, 2500);
	await w.messages(page);
	const fileId = await page.evaluate(async (m) => {
		const r = await frappe.db.get_list("File", { filters: { attached_to_doctype: "PIM Product Model", attached_to_name: m }, fields: ["name", "file_name"], limit: 1, order_by: "creation desc" });
		return r && r[0] ? r[0].name : null;
	}, model);
	w.note(page.role, `uploaded picture on ${model}; File record id ${fileId}`);
	await w.go(page, "/desk/pim-media-asset/new");
	await w.setField(page, "asset_code", assetCode);
	await w.setField(page, "asset_name", assetName);
	await w.setField(page, "asset_kind", "Image");
	// several files now share the same file name; only the record id tells them apart
	const picked = await w.setField(page, "file", fileId, { search: "placeholder" });
	if (!picked) await page.evaluate((v) => cur_frm.set_value("file", v), fileId);
	if (tag) await w.shot(page, `${tag}_media_asset_file_choice`);
	const r = await w.save(page);
	await w.messages(page);
	if (r.st.isNew) w.note(page.role, `STUCK media asset ${assetCode} not saved`);
	return createDoc(page, "pim-product-media", { product_model: modelSearch, media_asset: assetName, media_role: "Primary Image" });
}

module.exports.addPrimaryImage = addPrimaryImage;
