// Screen check for 0.12, on the laptop rehearsal site (PILOT_BASE=http://localhost:8091), which
// holds the four example Items: the Manager loads the example products with one click, opens
// one, and removes them with one click. The Editor sees the made-up lines in the import dialog
// and has no Example products entry.
const w = require("../lib");

async function openMenu(page, label) {
	await w.go(page, "/desk/pim-product-model");
	await page.waitForTimeout(2000);
	return page.evaluate((text) => {
		const entries = [...cur_list.page.menu.find(".dropdown-item, a")].map((e) => e.innerText.trim()).filter(Boolean);
		const entry = [...cur_list.page.menu.find(".dropdown-item, a")].find((e) => e.innerText.trim().includes(text));
		if (entry) entry.click();
		return { found: !!entry, entries: entries.filter((e) => /Import|Example/.test(e)) };
	}, label);
}

const body = (page) => page.evaluate(() => cur_dialog.fields_dict.body.$wrapper.text().replace(/\s+/g, " ").trim());
const counts = (page) =>
	page.evaluate(async () => ({
		products: await frappe.db.count("PIM Product Model", { filters: { name: ["like", "example_%"] } }),
		items: (await frappe.db.get_list("PIM SKU", { filters: { item_code: ["like", "EXAMPLE-%"] }, fields: ["sku_code", "variant_label"], order_by: "creation asc" })).map((r) => `${r.sku_code} [${r.variant_label}]`),
		offers: (await frappe.db.get_list("PIM Sellable Offer", { filters: { item_code: ["like", "EXAMPLE-%"] }, fields: ["store_sku"], order_by: "creation asc" })).map((r) => r.store_sku),
		families: await frappe.db.count("PIM Product Family", { filters: { name: ["like", "example_%"] } }),
		nextReal: (await frappe.db.get_list("PIM SKU", { filters: { sku_code: ["<", "CT-990000"] }, fields: ["sku_code"], order_by: "sku_code desc", limit: 1 })).map((r) => r.sku_code),
	}));

(async () => {
	let s = await w.open("manager");
	const page = s.page;
	w.note("manager", "menu: " + JSON.stringify(await openMenu(page, "Example products")));
	await w.settle(page, 2000);
	w.note("manager", "dialog: " + (await body(page)));
	w.note("manager", "before: " + JSON.stringify(await counts(page)));
	await w.shot(page, "examples_dialog_before");

	await page.locator(".modal.show .pim-examples-load").click();
	await w.settle(page, 9000);
	w.note("manager", "after Load: " + (await body(page)));
	w.note("manager", "loaded: " + JSON.stringify(await counts(page)));
	await w.shot(page, "examples_loaded");
	await page.keyboard.press("Escape");

	await w.go(page, "/desk/pim-product-model/example_heavy_duty_gloves");
	await page.waitForTimeout(2500);
	w.note("manager", "example product: " + JSON.stringify(await page.evaluate(() => ({ state: cur_frm.doc.editorial_state, family: cur_frm.doc.product_family, readiness: cur_frm.doc.base_publication_readiness, pictures: document.querySelectorAll(".page-container:not([style*='display: none']) .pim-picture img").length }))));
	await w.shot(page, "example_product_page", { full: true });

	await openMenu(page, "Example products");
	await w.settle(page, 2000);
	await page.locator(".modal.show .pim-examples-remove").click();
	await w.settle(page, 900);
	w.note("manager", "question: " + (await page.evaluate(() => [...document.querySelectorAll(".modal.show .modal-body")].pop().innerText.trim())));
	await page.locator('.modal.show button:has-text("Yes")').last().click();
	await w.settle(page, 9000);
	w.note("manager", "after Remove: " + (await body(page)));
	w.note("manager", "removed: " + JSON.stringify(await counts(page)));
	await w.shot(page, "examples_removed");
	await s.browser.close();

	s = await w.open("editor");
	const menu = await openMenu(s.page, "Import products from a sheet");
	w.note("editor", "menu: " + JSON.stringify(menu));
	await s.page.waitForTimeout(800);
	await s.page.evaluate(() => cur_dialog.set_value("product_family", "safety_footwear"));
	await w.settle(s.page, 2500);
	w.note("editor", "made-up lines: " + (await s.page.evaluate(() => [...cur_dialog.fields_dict.how.$wrapper.find("tbody tr")].map((row) => [...row.children].map((c) => c.innerText).join(" | ")).join(" // "))));
	w.note("editor", "buttons: " + (await s.page.evaluate(() => [...cur_dialog.fields_dict.how.$wrapper.find("button")].map((b) => b.innerText.trim()).join(", "))));
	await s.page.evaluate(() => document.activeElement && document.activeElement.blur());
	await s.page.keyboard.press("Escape");
	await w.shot(s.page, "import_dialog_with_made_up_lines");
	await s.browser.close();
	w.finish();
})().catch((error) => {
	console.error(error);
	process.exit(1);
});
