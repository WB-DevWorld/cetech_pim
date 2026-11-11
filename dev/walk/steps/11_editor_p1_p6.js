const w = require("../lib");
const { createDoc, addPrimaryImage } = require("../common");
const VIS = ".page-container:not([style*='display: none'])";

async function addSpecs(page, model, rows) {
	await w.go(page, `/desk/pim-product-model/${model}`);
	await page.evaluate(async (rs) => {
		for (const r of rs) {
			const row = cur_frm.add_child("attribute_values", { attribute: r.attribute });
			cur_frm.refresh_field("attribute_values");
			const rest = Object.assign({}, r);
			delete rest.attribute;
			await frappe.model.set_value(row.doctype, row.name, rest);
		}
	}, rows);
	await w.settle(page, 500);
	const r = await w.save(page);
	await w.messages(page);
	return r;
}

async function findings(page, model) {
	await w.go(page, `/desk/pim-product-model/${model}`);
	return page.evaluate(() => ({
		score: cur_frm.doc.completeness_score,
		readiness: cur_frm.doc.base_publication_readiness,
		findings: ((document.querySelector(".page-container:not([style*='display: none']) [data-fieldname='open_quality_findings']") || {}).innerText || "").replace(/\s+/g, " ").slice(0, 900),
		specs: ((document.querySelector(".page-container:not([style*='display: none']) [data-fieldname='pim_specification_guidance']") || {}).innerText || "").replace(/\s+/g, " ").slice(0, 500),
	}));
}

(async () => {
	const { browser, page } = await w.open("editor");

	// ================= product 1: paint, Volume x Colour
	const P1 = "azar_azartex_vinyl_matt";
	await createDoc(page, "pim-product-model", { product_model_code: P1, product_name: "Azar Azartex Vinyl Matt Emulsion Paint", product_family: "Emulsion Paint", brand: "AZAR", lifecycle_status: "Active", primary_category: "Paint" });
	await addSpecs(page, P1, [{ attribute: "finish", value_text: "Vinyl matt" }]);
	let f = await findings(page, P1);
	w.note("editor", "p1 with only non-variant specs entered: " + JSON.stringify(f));
	await page.locator(`${VIS} [data-fieldname='attribute_values']`).scrollIntoViewIfNeeded();
	await w.shot(page, "p1_specs_variant_dimensions_demanded_on_product");
	// today's build wants one Volume and one Colour for the whole product
	await addSpecs(page, P1, [
		{ attribute: "volume", measurement_value: 4, measurement_uom: "Litre" },
		{ attribute: "colour", value_option: "colour-cream" },
	]);
	await addPrimaryImage(page, P1, "Azar Azartex", "azar_azartex_main", "Azar Azartex main image (placeholder)", "p1");
	await createDoc(page, "pim-localized-content", {
		product_model: "Azar Azartex", locale: "en-GH", title: "Azar Azartex Vinyl Matt Emulsion Paint", slug: "azar-azartex-vinyl-matt-emulsion-paint",
		short_description: "Azar Azartex vinyl matt emulsion paint, sold by the bucket in several volumes and colours.",
		long_description: "<p>Azar Azartex vinyl matt emulsion paint for interior walls and ceilings.</p>",
		seo_title: "Azar Azartex Vinyl Matt Emulsion Paint", meta_description: "Azar Azartex vinyl matt emulsion paint in 4 L and 10 L buckets.",
	});
	const variants = [["4L", "4 L", "Cream"], ["4L", "4 L", "Grey"], ["10L", "10 L", "Cream"], ["10L", "10 L", "Grey"]];
	const p1Listings = [];
	let first = true;
	for (const [volCode, vol, col] of variants) {
		const item = `AZAR-AZARTEX-${volCode}-${col.toUpperCase()}`;
		const sku = await createDoc(page, "pim-sku", { product_model: "Azar Azartex", erp_item: item, variant_label: `${vol} / ${col}` }, {}, first ? { shot: "p1_sku" } : {});
		const offerCode = `azar_azartex_${volCode.toLowerCase()}_${col.toLowerCase()}_bucket`;
		await createDoc(page, "pim-sellable-offer", { offer_code: offerCode, display_label: "1 bucket", sku: `${vol} ${col}`, quantity: 1 }, {}, first ? { shot: "p1_offer" } : {});
		const listing = await createDoc(page, "pim-listing", { sellable_offer: offerCode, sales_surface: "CETECH web store", locale: "en-GH" }, { listing_audiences: [{ audience: "retail" }] }, first ? { shot: "p1_listing" } : {});
		p1Listings.push(listing);
		first = false;
	}
	w.note("editor", "p1 listings: " + JSON.stringify(p1Listings));
	// duplicate combination: a second SKU with the same label on another Item
	const dup = await createDoc(page, "pim-sku", { product_model: "Azar Azartex", erp_item: "AZAR-AZARTEX-20L-CREAM", variant_label: "4 L / Cream" });
	w.note("editor", `p1 a SKU repeating the label "4 L / Cream" for a different Item was ${dup ? "ACCEPTED as " + dup : "refused"}`);
	f = await findings(page, P1);
	w.note("editor", "p1 health after entry: " + JSON.stringify(f));
	await w.go(page, "/desk/pim-sku");
	await w.shot(page, "p1_sku_list");
	await w.go(page, "/desk/pim-sellable-offer");
	await w.shot(page, "p1_offer_list");
	await w.go(page, "/desk/pim-listing");
	await w.shot(page, "p1_listing_list_all_named_alike");

	// ================= product 6: screws, one SKU sold three ways
	const P6 = "bronze_wood_screw_4x70";
	await createDoc(page, "pim-product-model", { product_model_code: P6, product_name: "4 x 70 Bronze Wood Screws", product_family: "Screws", lifecycle_status: "Active", primary_category: "Screws" });
	await addSpecs(page, P6, [
		{ attribute: "length", measurement_value: 70, measurement_uom: "Millimeter" },
		{ attribute: "diameter", measurement_value: 4, measurement_uom: "Millimeter" },
		{ attribute: "finish", value_text: "Bronze" },
	]);
	await addPrimaryImage(page, P6, "4 x 70 Bronze", "bronze_wood_screw_4x70_main", "4 x 70 bronze wood screw main image (placeholder)", "p6");
	await createDoc(page, "pim-localized-content", {
		product_model: "4 x 70 Bronze", locale: "en-GH", title: "4 x 70 Bronze Wood Screws", slug: "4x70-bronze-wood-screws",
		short_description: "Bronze-finish wood screws, 4 x 70 mm, sold by the piece, half box or box.",
		long_description: "<p>Bronze-finish wood screws, 4 mm diameter and 70 mm long.</p>",
		seo_title: "4 x 70 Bronze Wood Screws", meta_description: "4 x 70 mm bronze wood screws by the piece, half box of 100 or box of 200.",
	});
	await createDoc(page, "pim-sku", { product_model: "4 x 70 Bronze", erp_item: "SCREW-BRONZE-4X70" }, {}, { shot: "p6_sku" });
	const p6Listings = [];
	for (const [code, label, qty] of [["piece", "1 piece", 1], ["half_box", "Half box (100 pieces)", 100], ["box", "Box (200 pieces)", 200]]) {
		const offerCode = `bronze_wood_screw_4x70_${code}`;
		await createDoc(page, "pim-sellable-offer", { offer_code: offerCode, display_label: label, sku: "Bronze Wood Screw", quantity: qty }, {}, { shot: `p6_offer_${code}` });
		p6Listings.push(await createDoc(page, "pim-listing", { sellable_offer: offerCode, sales_surface: "CETECH web store", locale: "en-GH" }, { listing_audiences: [{ audience: "retail" }] }));
	}
	w.note("editor", "p6 listings: " + JSON.stringify(p6Listings));
	f = await findings(page, P6);
	w.note("editor", "p6 health after entry: " + JSON.stringify(f));

	await browser.close();
	w.finish();
})().catch((e) => {
	console.error(e);
	w.finish();
	process.exit(1);
});
