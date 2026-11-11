const w = require("../lib");
const { createDoc } = require("../common");
(async () => {
	const { browser, page } = await w.open("manager");
	await createDoc(page, "pim-attribute", { attribute_code: "volume", attribute_name: "Volume", attribute_group: "General", data_type: "Measurement" });
	await createDoc(page, "pim-attribute", { attribute_code: "colour", attribute_name: "Colour", attribute_group: "General", data_type: "Select" });
	await createDoc(page, "pim-attribute", { attribute_code: "finish", attribute_name: "Finish", attribute_group: "General", data_type: "Text" });
	await createDoc(page, "pim-attribute", { attribute_code: "length", attribute_name: "Length", attribute_group: "General", data_type: "Measurement" });
	await createDoc(page, "pim-attribute", { attribute_code: "diameter", attribute_name: "Diameter", attribute_group: "General", data_type: "Measurement" });
	for (const [code, label] of [["cream", "Cream"], ["grey", "Grey"], ["magnolia", "Magnolia"]]) await createDoc(page, "pim-attribute-option", { attribute: "Colour", option_code: code, option_label: label });
	await createDoc(page, "pim-product-family", { family_code: "emulsion_paint", family_name: "Emulsion Paint" }, { family_attributes: [
		{ attribute: "volume", required: 1, variant_dimension: 1, filterable: 1, sort_order: 10 },
		{ attribute: "colour", required: 1, variant_dimension: 1, filterable: 1, sort_order: 20 },
		{ attribute: "finish", required: 0, sort_order: 30 },
	] }, { shot: "family_emulsion_paint" });
	// open one family row to see where the variant flag lives
	await page.locator(".page-container:not([style*='display: none']) [data-fieldname='family_attributes'] .grid-row .btn-open-row").first().click().catch(() => {});
	await w.settle(page, 600);
	await w.shot(page, "family_attribute_row_variant_flag");
	await page.keyboard.press("Escape");
	await createDoc(page, "pim-product-family", { family_code: "screws", family_name: "Screws" }, { family_attributes: [
		{ attribute: "length", required: 1, sort_order: 10 },
		{ attribute: "diameter", required: 1, sort_order: 20 },
		{ attribute: "finish", required: 0, sort_order: 30 },
	] });
	await createDoc(page, "pim-category", { category_code: "hardware", category_name: "Hardware", is_group: 1 });
	await createDoc(page, "pim-category", { category_code: "paint", category_name: "Paint", parent_pim_category: "Hardware" });
	await createDoc(page, "pim-category", { category_code: "screws", category_name: "Screws", parent_pim_category: "Hardware" });
	await browser.close();
	w.finish();
})().catch((e) => { console.error(e); w.finish(); process.exit(1); });
