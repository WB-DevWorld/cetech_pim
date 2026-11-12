// Screen check: the Editor enters the nine items of the Azar paint in one table, with a
// one-bucket offer for each, then lists all nine offers on the web store in one step.
// Runs on the rehearsal site (PILOT_BASE=http://localhost:8091), which holds the Items,
// the Emulsion Paint family and the sales surface.
const w = require("../lib");
const { createDoc } = require("../common");
const VIS = ".page-container:not([style*='display: none'])";
const MODEL = "azar_azartex_vinyl_matt";
const VOLUMES = [4, 10, 20];
const COLOURS = [["CREAM", "colour-cream"], ["GREY", "colour-grey"], ["MAGNOLIA", "colour-magnolia"]];

async function menu(page, group, label) {
	const btn = page.locator(`${VIS} .page-actions button:has-text("${group}"), ${VIS} .form-inner-toolbar button:has-text("${group}")`).first();
	if (!(await btn.isVisible().catch(() => false))) return null;
	await btn.click();
	await page.waitForTimeout(600);
	const items = await page.evaluate(() => [...document.querySelectorAll('[role="menuitem"], .dropdown-menu.show .dropdown-item')].filter((e) => e.offsetParent).map((e) => e.innerText.trim()));
	const item = page.getByRole("menuitem", { name: label, exact: true }).first();
	if (!(await item.isVisible().catch(() => false))) {
		await page.keyboard.press("Escape");
		return items;
	}
	await item.click();
	await w.settle(page, 1500);
	return items;
}

async function fillTable(page, rows) {
	await page.evaluate((lines) => {
		const field = cur_dialog.fields_dict.items;
		const data = field.df.data;
		data.length = 0;
		lines.forEach((line, index) => data.push(Object.assign({ idx: index + 1, name: "row" + (index + 1) }, line)));
		field.grid.refresh();
	}, rows);
	await page.waitForTimeout(600);
}

// Press the dialog's own main button, whatever the page calls its markup.
async function press(page, label) {
	const pressed = await page.evaluate((text) => {
		const button = cur_dialog.get_primary_btn();
		const found = button && button.length ? button.text().trim() : "";
		if (found !== text) return found || "no button";
		button[0].click();
		return true;
	}, label);
	if (pressed !== true) w.note(page.role, `STUCK expected the button "${label}", found "${pressed}"`);
	await w.settle(page, 3500);
}

(async () => {
	const { browser, page } = await w.open("editor");
	const exists = await page.evaluate(async (model) => !!(await frappe.db.exists("PIM Product Model", model)), MODEL);
	if (exists) await w.go(page, `/desk/pim-product-model/${MODEL}`);
	else if (!(await createDoc(page, "pim-product-model", { product_model_code: MODEL, product_name: "Azar Azartex Vinyl Matt Emulsion Paint", product_family: "Emulsion Paint", brand: "AZAR", lifecycle_status: "Active", primary_category: "Emulsion Paints" }))) throw new Error("product not created");
	await page.waitForTimeout(1000);

	const offered = await menu(page, "Items", "Add several items");
	w.note("editor", "Items menu offers: " + JSON.stringify(offered));
	const dialog = await page.evaluate(() => ({
		title: cur_dialog.title,
		columns: cur_dialog.fields_dict.items.df.fields.map((f) => f.label + " (" + f.fieldtype + ")"),
		intro: cur_dialog.fields_dict.intro.$wrapper.text().trim(),
		unit_default: (cur_dialog.fields_dict.items.df.fields.find((f) => f.fieldname === "u_volume") || {}).default,
	}));
	w.note("editor", "the table: " + JSON.stringify(dialog));

	// nine lines; the sixth repeats the fifth's volume and colour by mistake
	const rows = [];
	for (const litres of VOLUMES) for (const [code, option] of COLOURS) rows.push({ erp_item: `AZAR-AZARTEX-${litres}L-${code}`, v_volume: litres, u_volume: "Litre", v_colour: option });
	rows[5].v_colour = rows[4].v_colour;
	await fillTable(page, rows);
	await page.evaluate(() => cur_dialog.set_value("offer_label", "1 bucket"));
	await w.shot(page, "nine_items_in_one_table");
	await press(page, "Create items");
	const after = await page.evaluate(() => ({
		open: !!(window.cur_dialog && cur_dialog.display),
		left: window.cur_dialog ? cur_dialog.fields_dict.items.df.data.map((r) => r.erp_item) : [],
		says: window.cur_dialog ? cur_dialog.fields_dict.result.$wrapper.text().replace(/\s+/g, " ").trim() : "",
	}));
	w.note("editor", "after the first try: " + JSON.stringify(after));
	await w.shot(page, "one_line_refused_with_its_reason");

	// correct the one line and send it again
	await page.evaluate(() => {
		const field = cur_dialog.fields_dict.items;
		field.df.data[0].v_colour = "colour-magnolia";
		field.grid.refresh();
	});
	await press(page, "Create items");
	await w.messages(page);
	const state = await page.evaluate(async (model) => {
		const skus = await frappe.db.get_list("PIM SKU", { filters: { product_model: model }, fields: ["sku_code", "variant_label", "item_code"], order_by: "sku_code asc", limit: 50 });
		const offers = await frappe.db.get_list("PIM Sellable Offer", { filters: { item_code: ["like", "AZAR-AZARTEX-%"] }, fields: ["name", "display_label", "store_sku"], order_by: "store_sku asc", limit: 50 });
		return { dialog_open: !!(window.cur_dialog && cur_dialog.display), skus: skus.map((s) => `${s.sku_code} ${s.variant_label} [${s.item_code}]`), offers: offers.map((o) => `${o.store_sku} ${o.display_label}`) };
	}, MODEL);
	w.note("editor", "after correcting the line: " + JSON.stringify(state));
	await w.go(page, "/desk/pim-sku?product_model=" + MODEL);
	await page.waitForTimeout(1200);
	await w.shot(page, "nine_items_created");

	// listings for all nine offers in one step
	await w.go(page, `/desk/pim-product-model/${MODEL}`);
	await page.waitForTimeout(1000);
	await menu(page, "Items", "Add listings for all offers");
	await page.evaluate(() => cur_dialog.set_value("sales_surface", "cetech_web_store"));
	await page.waitForTimeout(700);
	await w.shot(page, "listings_for_all_offers");
	await press(page, "Create listings");
	const msgs = await w.messages(page);
	const listings = await page.evaluate(async (model) => (await frappe.db.get_list("PIM Listing", { filters: { product_model: model }, fields: ["listing_title", "store_sku", "editorial_state"], order_by: "store_sku asc", limit: 50 })).map((l) => `${l.store_sku} | ${l.listing_title} | ${l.editorial_state}`), MODEL);
	w.note("editor", `listings made: ${listings.length} ${JSON.stringify(msgs)} ` + JSON.stringify(listings.slice(0, 3)) + " ...");
	await w.go(page, "/desk/pim-listing?product_model=" + MODEL);
	await page.waitForTimeout(1200);
	await w.shot(page, "nine_listings_created");
	await browser.close();

	// the Reviewer has no Items menu
	const r = await w.open("reviewer");
	await w.go(r.page, `/desk/pim-product-model/${MODEL}`);
	await r.page.waitForTimeout(1000);
	const seen = await menu(r.page, "Items", "Add several items");
	w.note("reviewer", "Items menu for the Reviewer: " + JSON.stringify(seen));
	await r.browser.close();
	w.finish();
})().catch((e) => {
	console.error(e);
	w.finish();
	process.exit(1);
});
