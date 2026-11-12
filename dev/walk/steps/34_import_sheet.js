// Screen check for 0.11, on the laptop rehearsal site (PILOT_BASE=http://localhost:8091):
// the Editor imports the Vaultex safety boots (six sizes) from one sheet. A second product in
// the same sheet reuses one of the Items on purpose, so it is left out whole.
// The sheet is built from the headings the server gives for the family. The file is uploaded
// with the Editor's own session; only the upload box itself is not clicked.
const w = require("../lib");
const VIS = ".page-container:not([style*='display: none'])";
const FAMILY = "safety_footwear";
const LABEL = "Import products from a sheet";

async function openImport(page) {
	await w.go(page, "/desk/pim-product-model");
	await page.waitForTimeout(2000);
	return page.evaluate((label) => {
		const entry = [...cur_list.page.menu.find(".dropdown-item, a")].find((e) => e.innerText.trim().includes(label));
		if (!entry) return false;
		entry.click();
		return true;
	}, LABEL);
}

async function report(page) {
	return page.evaluate(() => cur_dialog.fields_dict.report.$wrapper.text().replace(/\s+/g, " ").trim());
}

(async () => {
	let s = await w.open("editor");
	const page = s.page;
	w.note("editor", "menu entry found: " + (await openImport(page)));
	await page.waitForTimeout(800);
	await page.evaluate((family) => cur_dialog.set_value("product_family", family), FAMILY);
	await w.settle(page, 2000);
	await w.shot(page, "import_dialog_with_how_to");
	w.note("editor", "how to fill: " + (await page.evaluate(() => cur_dialog.fields_dict.how.$wrapper.text().replace(/\s+/g, " ").trim().slice(0, 700))));

	const made = await page.evaluate(async (family) => {
		const template = (await frappe.call({ method: "cetech_pim.services.product_import.import_template", args: { product_family: family } })).message;
		const fixed = ["Product name", "Product code", "Brand", "Manufacturer model", "Category", "Title", "Short description", "ERPNext Item", "Offer name", "Quantity", "Pack unit", "Material"];
		const size = template.headings.find((heading) => !fixed.includes(heading));
		const line = (cells) => template.headings.map((heading) => (cells[heading] === undefined ? "" : cells[heading])).join(",");
		const rows = [template.headings.join(",")];
		[41, 42, 43, 44, 45, 46].forEach((number, index) => {
			const cells = { "ERPNext Item": "VAULTEX-BOOT-" + number, "Offer name": "1 pair", Quantity: 1, "Pack unit": "Pair" };
			cells[size] = number;
			if (index === 0) Object.assign(cells, { "Product name": "Vaultex Leather Safety Boots", Brand: "Vaultex", "Manufacturer model": "none", Category: "Safety Footwear", Title: "Vaultex leather safety boots", "Short description": "Leather safety boots with a steel toe cap.", Material: "Leather" });
			rows.push(line(cells));
		});
		const wrong = { "Product name": "Boots Entered Twice", "ERPNext Item": "VAULTEX-BOOT-46", "Offer name": "1 pair", Quantity: 1, "Pack unit": "Pair" };
		wrong[size] = 46;
		rows.push(line(wrong));
		const body = new FormData();
		body.append("file", new File([rows.join("\r\n")], "vaultex_boots.csv", { type: "text/csv" }));
		body.append("is_private", "1");
		const response = await fetch("/api/method/upload_file", { method: "POST", headers: { "X-Frappe-CSRF-Token": frappe.csrf_token }, body });
		const uploaded = (await response.json()).message;
		await cur_dialog.set_value("sheet", uploaded.file_url);
		return { headings: template.headings, lines: rows.length - 1, file: uploaded.file_url, size };
	}, FAMILY);
	w.note("editor", "sheet: " + JSON.stringify(made));
	await page.waitForTimeout(600);

	await page.evaluate(() => cur_dialog.get_primary_btn()[0].click());
	await w.settle(page, 6000);
	w.note("editor", "after Check: " + (await report(page)));
	w.note("editor", "products saved by the check: " + (await page.evaluate(async () => (await frappe.db.count("PIM Product Model", { filters: { name: "vaultex_leather_safety_boots" } })))));
	w.note("editor", "import button: " + (await page.evaluate(() => { const b = cur_dialog.get_secondary_btn(); return b.hasClass("hide") ? "hidden" : b.text().trim(); })));
	await w.shot(page, "after_check", { full: false });

	await page.evaluate(() => cur_dialog.get_secondary_btn()[0].click());
	await w.settle(page, 8000);
	w.note("editor", "after Import: " + (await report(page)));
	await w.shot(page, "after_import");
	const saved = await page.evaluate(async () => ({
		product: await frappe.db.get_value("PIM Product Model", "vaultex_leather_safety_boots", ["product_name", "editorial_state", "brand", "primary_category", "no_manufacturer_model"]).then((r) => r.message),
		items: (await frappe.db.get_list("PIM SKU", { filters: { product_model: "vaultex_leather_safety_boots" }, fields: ["sku_code", "erp_item", "variant_label"], order_by: "creation asc" })).map((r) => `${r.sku_code} ${r.erp_item} [${r.variant_label}]`),
		offers: (await frappe.db.get_list("PIM Sellable Offer", { filters: { item_code: ["like", "VAULTEX-BOOT-%"] }, fields: ["store_sku", "display_label"], order_by: "creation asc" })).map((r) => `${r.store_sku} ${r.display_label}`),
		wrong: await frappe.db.count("PIM Product Model", { filters: { name: "boots_entered_twice" } }),
	}));
	w.note("editor", "saved: " + JSON.stringify(saved));
	await page.keyboard.press("Escape");
	await w.go(page, "/desk/pim-product-model/vaultex_leather_safety_boots");
	await page.waitForTimeout(2000);
	await w.shot(page, "imported_product", { full: true });
	await s.browser.close();

	s = await w.open("reviewer");
	w.note("reviewer", "menu entry found: " + (await openImport(s.page)));
	await s.browser.close();
	w.finish();
})().catch((error) => {
	console.error(error);
	process.exit(1);
});
