// Step 3a screen check: an Editor adds a product picture in one step.
const w = require("../lib");
const path = require("path");
const VIS = ".page-container:not([style*='display: none'])";
const MODEL = process.env.WALK_MODEL || "lpg_gas_hose_8mm";
const PICTURE = path.join(__dirname, "..", "placeholder_product_image.png");

async function pictureMenu(page) {
	const btn = page.locator(`${VIS} .page-actions button:has-text("Pictures"), ${VIS} .form-inner-toolbar button:has-text("Pictures")`).first();
	if (!(await btn.isVisible().catch(() => false))) return null;
	await btn.click();
	await page.waitForTimeout(600);
	const items = await page.evaluate(() => [...document.querySelectorAll('[role="menuitem"], .dropdown-menu.show .dropdown-item')].filter((e) => e.offsetParent).map((e) => e.innerText.trim()));
	return items;
}

async function state(page) {
	return page.evaluate(async (model) => ({
		readiness: cur_frm.doc.base_publication_readiness,
		score: cur_frm.doc.completeness_score,
		findings: ((document.querySelector(".page-container:not([style*='display: none']) [data-fieldname='open_quality_findings']") || {}).innerText || "").replace(/\s+/g, " ").slice(0, 420),
		placements: await frappe.db.get_list("PIM Product Media", { filters: { product_model: model }, fields: ["name", "media_asset", "media_role", "enabled"], order_by: "creation asc" }),
		attachments: (cur_frm.attachments ? cur_frm.attachments.get_attachments() : []).map((a) => a.file_name),
	}), MODEL);
}

async function add(page, label, tag) {
	const items = await pictureMenu(page);
	w.note(page.role, `Pictures menu offers: ${JSON.stringify(items)}`);
	await w.shot(page, `${tag}_pictures_menu`);
	if (!items || !items.includes(label)) {
		await page.keyboard.press("Escape");
		w.note(page.role, `"${label}" is not offered`);
		return false;
	}
	await page.getByRole("menuitem", { name: label, exact: true }).first().click();
	await w.settle(page, 900);
	await page.locator(".modal.show input[type=file]").first().setInputFiles(PICTURE);
	await w.settle(page, 900);
	await w.shot(page, `${tag}_upload_box`);
	await page.locator('.modal.show button:has-text("Upload")').last().click();
	await w.settle(page, 3500);
	const msgs = await w.messages(page, false);
	await w.shot(page, `${tag}_after`);
	await w.messages(page);
	w.note(page.role, `after "${label}": messages=${JSON.stringify(msgs)} ${JSON.stringify(await state(page))}`);
	return true;
}

(async () => {
	let s = await w.open("editor");
	await w.go(s.page, `/desk/pim-product-model/${MODEL}`);
	await s.page.waitForTimeout(1200);
	w.note("editor", "before: " + JSON.stringify(await state(s.page)));
	await s.page.locator(`${VIS} [data-fieldname='open_quality_findings']`).scrollIntoViewIfNeeded();
	await w.shot(s.page, "finding_points_to_the_button");
	await s.page.evaluate(() => window.scrollTo(0, 0));
	await s.page.locator(`${VIS} .page-head`).first().scrollIntoViewIfNeeded();
	await add(s.page, "Add main picture", "main");
	await w.go(s.page, `/desk/pim-product-model/${MODEL}`);
	await s.page.waitForTimeout(1200);
	await add(s.page, "Add another picture", "another");
	await w.go(s.page, `/desk/pim-product-model/${MODEL}`);
	await s.page.waitForTimeout(1200);
	const menu = await pictureMenu(s.page);
	w.note("editor", "menu once a main picture exists: " + JSON.stringify(menu));
	await s.page.keyboard.press("Escape");
	await s.browser.close();

	for (const role of ["reviewer", "manager"]) {
		s = await w.open(role);
		await w.go(s.page, `/desk/pim-product-model/${MODEL}`);
		await s.page.waitForTimeout(1200);
		const items = await pictureMenu(s.page);
		w.note(role, "Pictures menu: " + JSON.stringify(items));
		if (role === "reviewer") await w.shot(s.page, "no_pictures_button");
		await s.page.keyboard.press("Escape");
		await s.browser.close();
	}
	w.finish();
})().catch((e) => {
	console.error(e);
	w.finish();
	process.exit(1);
});
