// Rehearsal on a fresh site: three real products from nothing to an approved listing and a
// store plan, by the three pilot logins, after the setup data was loaded from the import files.
//
//   PILOT_BASE=http://localhost:8091 WALK_OUT=... node steps/30_rehearsal.js
//
// Products (numbers from the pilot product file):
//   9  TOTAL impact drill          one item, one offer                      -> simple product
//   3  High visibility overall     four items, two things to choose (gaps)  -> variable product
//   6  Bronze wood screws          one item sold three ways (packs)         -> variable product
// The picture is the placeholder that ships with these scripts. Nothing is fetched from the store.
const w = require("../lib");
const { createDoc } = require("../common");
const path = require("path");
const VIS = ".page-container:not([style*='display: none'])";
const PICTURE = path.join(__dirname, "..", "placeholder_product_image.png");
const SURFACE = "CETECH web store";

const PRODUCTS = [
	{
		tag: "p9",
		code: "total_tidli20668",
		name: "TOTAL 66 Nm Compact Brushless Cordless Impact Drill TIDLI20668",
		search: "TOTAL 66 Nm",
		family: "Power Drills",
		brand: "TOTAL",
		model: "TIDLI20668",
		category: "Drills",
		specs: [],
		slug: "total-66nm-compact-brushless-cordless-impact-drill-tidli20668",
		short: "Compact brushless cordless impact drill from TOTAL with 66 Nm maximum torque. Model TIDLI20668.",
		long: "<p>The TOTAL TIDLI20668 is a compact cordless impact drill with a brushless motor and 66 Nm of maximum torque.</p>",
		topology: "Simple",
		skus: [
			{
				item: "TIDLI20668",
				variants: [{ attribute: "torque", measurement_value: 66, measurement_uom: "Newton Meter" }],
				offers: [{ code: "total_tidli20668_unit", label: "1 unit", quantity: 1 }],
			},
		],
	},
	{
		tag: "p3",
		code: "hivis_safety_overall",
		name: "High Visibility Safety Overall",
		search: "High Visibility Safety Overall",
		family: "Protective Workwear",
		category: "Workwear",
		specs: [],
		slug: "high-visibility-safety-overall",
		short: "Durable protective overall for safe working in low light, with or without reflector strips.",
		long: "<p>A durable high visibility safety overall for work in low-light conditions. Available in several sizes, with or without reflector strips.</p>",
		topology: "Variable",
		skus: [
			["L", "l", "WITH", "with_reflector"],
			["XL", "xl", "WITH", "with_reflector"],
			["2XL", "xxl", "WITH", "with_reflector"],
			["2XL", "xxl", "WITHOUT", "without_reflector"],
		].map(([size, sizeCode, reflector, reflectorCode]) => ({
			item: `HIVIS-OVERALL-${size}-${reflector}REFLECTOR`,
			variants: [
				{ attribute: "clothing_size", value_option: `clothing_size-${sizeCode}` },
				{ attribute: "reflector", value_option: `reflector-${reflectorCode}` },
			],
			offers: [{ code: `hivis_overall_${sizeCode}_${reflector.toLowerCase()}_piece`, label: "1 piece", quantity: 1 }],
		})),
	},
	{
		tag: "p6",
		code: "bronze_wood_screw_4x70",
		name: "4 x 70 Bronze Wood Screws",
		search: "4 x 70 Bronze Wood Screws",
		family: "Screws",
		category: "Screws",
		specs: [
			{ attribute: "diameter", measurement_value: 4, measurement_uom: "Millimeter" },
			{ attribute: "length", measurement_value: 70, measurement_uom: "Millimeter" },
			{ attribute: "material", value_text: "Bronze" },
		],
		slug: "4-x-70-bronze-wood-screws",
		short: "4 x 70 mm bronze wood screws for wooden fixtures and installation work. Sold by the piece, half box and box.",
		long: "<p>Practical 4 x 70 mm bronze screws for wooden fixtures and installation projects.</p>",
		topology: "Variable",
		skus: [
			{
				item: "SCREW-BRONZE-4X70",
				variants: [],
				offers: [
					{ code: "bronze_wood_screw_4x70_piece", label: "1 piece", quantity: 1 },
					{ code: "bronze_wood_screw_4x70_half_box", label: "Half box (100 pieces)", quantity: 100, pack_unit: "Box" },
					{ code: "bronze_wood_screw_4x70_box", label: "Box (200 pieces)", quantity: 200, pack_unit: "Box" },
				],
			},
		],
	},
];

async function addRows(page, table, rows) {
	if (!rows.length) return;
	await page.evaluate(async ([t, rs]) => {
		for (const r of rs) {
			const row = cur_frm.add_child(t, { attribute: r.attribute });
			cur_frm.refresh_field(t);
			const rest = Object.assign({}, r);
			delete rest.attribute;
			await frappe.model.set_value(row.doctype, row.name, rest);
		}
		cur_frm.dirty();
	}, [table, rows]);
	await w.settle(page, 400);
}

async function addMainPicture(page, product) {
	await w.go(page, `/desk/pim-product-model/${product.code}`);
	const btn = page.locator(`${VIS} .page-actions button:has-text("Pictures"), ${VIS} .form-inner-toolbar button:has-text("Pictures")`).first();
	if (!(await btn.isVisible().catch(() => false))) {
		w.note(page.role, `STUCK ${product.tag}: no Pictures menu on the product`);
		return;
	}
	await btn.click();
	await page.waitForTimeout(600);
	await page.getByRole("menuitem", { name: "Add main picture", exact: true }).first().click();
	await w.settle(page, 900);
	await page.locator(".modal.show input[type=file]").first().setInputFiles(PICTURE);
	await w.settle(page, 900);
	await page.locator('.modal.show button:has-text("Upload")').last().click();
	await w.settle(page, 3500);
	const msgs = await w.messages(page);
	w.note(page.role, `${product.tag}: main picture added ${msgs.length ? JSON.stringify(msgs) : ""}`);
}

async function act(page, slug, name, action) {
	await w.go(page, `/desk/${slug}/${name}`);
	const ok = await w.clickWorkflow(page, action);
	const msgs = await w.messages(page);
	const st = await w.formState(page);
	if (!ok || msgs.some((m) => m.startsWith("dialog"))) w.note(page.role, `STUCK ${name}: "${action}" -> ${ok ? st.state : "NOT AVAILABLE"} ${JSON.stringify(msgs)}`);
	return ok;
}

async function groupButton(page, group, label) {
	const btn = page.locator(`${VIS} .page-actions button:has-text("${group}"), ${VIS} .form-inner-toolbar button:has-text("${group}")`).first();
	if (!(await btn.isVisible().catch(() => false))) return false;
	await btn.click();
	await page.waitForTimeout(600);
	const item = page.getByRole("menuitem", { name: label }).first();
	if (!(await item.isVisible().catch(() => false))) {
		await page.keyboard.press("Escape");
		return false;
	}
	await item.click();
	await w.settle(page, 2500);
	return true;
}

async function cards(page) {
	await w.go(page, "/desk/product-information-management");
	await page.waitForTimeout(1800);
	return page.evaluate(() => [...document.querySelectorAll(".number-widget-box, .widget.number-widget-box")].map((c) => c.innerText.trim().replace(/\s+/g, " ")));
}

(async () => {
	// ================= Manager: the three records the import files do not carry
	let s = await w.open("manager");
	let page = s.page;
	const seen = await page.evaluate(async () => ({
		families: (await frappe.db.get_list("PIM Product Family", { fields: ["name"], limit: 50 })).length,
		attributes: (await frappe.db.get_list("PIM Attribute", { fields: ["name"], limit: 50 })).length,
		categories: (await frappe.db.get_list("PIM Category", { fields: ["name"], limit: 50 })).length,
	}));
	w.note("manager", "setup loaded from the import files, as the Manager sees it: " + JSON.stringify(seen));
	await w.go(page, "/desk/pim-product-family/protective_workwear");
	await w.shot(page, "family_from_import_file", { full: true });
	await createDoc(page, "pim-external-system", { system_code: "woocommerce", system_name: "WooCommerce", system_kind: "Commerce" });
	await createDoc(page, "pim-external-instance", { instance_code: "cetech_store_local", instance_name: "CETECH web store (laptop rehearsal)", external_system: "WooCommerce", environment: "Development" });
	await createDoc(page, "pim-sales-surface", { surface_code: "cetech_web_store", surface_name: SURFACE, external_instance: "CETECH web store", surface_kind: "Ecommerce" }, { allowed_audiences: [{ audience: "retail" }] });
	await s.browser.close();

	// ================= Editor: the three products
	s = await w.open("editor");
	page = s.page;
	for (const p of PRODUCTS) {
		const fields = { product_model_code: p.code, product_name: p.name, product_family: p.family, lifecycle_status: "Active", primary_category: p.category };
		if (p.brand) fields.brand = p.brand;
		if (p.model) fields.manufacturer_model = p.model;
		const made = await createDoc(page, "pim-product-model", fields, {}, { beforeSave: (pg) => addRows(pg, "attribute_values", p.specs) });
		if (!made) continue;
		await addMainPicture(page, p);
		await createDoc(page, "pim-localized-content", { product_model: p.search, locale: "en-GH", title: p.name, slug: p.slug, short_description: p.short, long_description: p.long, seo_title: p.name, meta_description: p.short });
		p.listings = [];
		for (const sku of p.skus) {
			sku.name = await createDoc(page, "pim-sku", { product_model: p.search, erp_item: sku.item }, {}, { beforeSave: (pg) => addRows(pg, "variant_values", sku.variants) });
			if (!sku.name) continue;
			sku.codeGiven = await page.evaluate(() => ({ code: cur_frm.doc.sku_code, label: cur_frm.doc.variant_label || "" }));
			if (p.tag !== "p9" && sku === p.skus[0]) await w.shot(page, `${p.tag}_first_sku`, { full: true });
			for (const offer of sku.offers) {
				const offerFields = { offer_code: offer.code, display_label: offer.label, sku: sku.item, quantity: offer.quantity };
				if (offer.pack_unit) offerFields.pack_unit = offer.pack_unit;
				const offerName = await createDoc(page, "pim-sellable-offer", offerFields);
				if (!offerName) continue;
				offer.storeSku = await page.evaluate(() => cur_frm.doc.store_sku);
				const listing = await createDoc(page, "pim-listing", { sellable_offer: offer.code, sales_surface: SURFACE, locale: "en-GH" }, { listing_audiences: [{ audience: "retail" }] });
				if (listing) p.listings.push(listing);
			}
		}
		w.note("editor", `${p.tag} ${p.name}: items ${JSON.stringify(p.skus.map((x) => [x.item, x.codeGiven && x.codeGiven.code, x.codeGiven && x.codeGiven.label]))}; store SKUs ${JSON.stringify(p.skus.flatMap((x) => x.offers.map((o) => [o.label, o.storeSku])))}; listings ${JSON.stringify(p.listings)}`);
		await w.go(page, `/desk/pim-product-model/${p.code}`);
		await page.waitForTimeout(1200);
		const state = await page.evaluate(() => ({ readiness: cur_frm.doc.base_publication_readiness, score: cur_frm.doc.completeness_score, findings: ((document.querySelector(".page-container:not([style*='display: none']) [data-fieldname='open_quality_findings']") || {}).innerText || "").replace(/\s+/g, " ").slice(0, 300) }));
		w.note("editor", `${p.tag} product before review: ${JSON.stringify(state)}`);
		await w.shot(page, `${p.tag}_product_ready`, { full: true });
		await act(page, "pim-product-model", p.code, "Begin Enrichment");
		await act(page, "pim-product-model", p.code, "Submit for Review");
		for (const listing of p.listings) {
			await act(page, "pim-listing", listing, "Begin Enrichment");
			await act(page, "pim-listing", listing, "Submit for Review");
		}
	}
	await w.go(page, "/desk/pim-sku");
	await page.waitForTimeout(900);
	await w.shot(page, "editor_sku_list");
	await w.go(page, "/desk/pim-sellable-offer");
	await page.waitForTimeout(900);
	await w.shot(page, "editor_offer_list");
	await w.go(page, "/desk/pim-listing");
	await page.waitForTimeout(900);
	await w.shot(page, "editor_listing_list");
	await s.browser.close();

	// ================= Reviewer
	s = await w.open("reviewer");
	page = s.page;
	w.note("reviewer", "home cards: " + JSON.stringify(await cards(page)));
	await w.shot(page, "reviewer_home");
	for (const p of PRODUCTS) {
		await act(page, "pim-product-model", p.code, "Mark Reviewed");
		for (const listing of p.listings || []) await act(page, "pim-listing", listing, "Mark Reviewed");
	}
	await s.browser.close();

	// ================= Manager: approve, prepare, plan
	s = await w.open("manager");
	page = s.page;
	w.note("manager", "home cards before approving: " + JSON.stringify(await cards(page)));
	await w.shot(page, "manager_home_before_approving");
	for (const p of PRODUCTS) {
		await act(page, "pim-product-model", p.code, "Approve");
		for (const listing of p.listings || []) await act(page, "pim-listing", listing, "Approve");
		for (const listing of p.listings || []) {
			await w.go(page, `/desk/pim-listing/${listing}`);
			await page.waitForTimeout(700);
			const ok = await groupButton(page, "Local preparation", "Prepare");
			const msgs = await w.messages(page);
			if (!ok || msgs.length) w.note("manager", `STUCK ${listing}: prepare pressed=${ok} ${JSON.stringify(msgs)}`);
		}
		const profile = await createDoc(page, "pim-woocommerce-publication-profile", { external_instance: "CETECH web store", sales_surface: SURFACE, product_model: p.search, locale: "en-GH", topology: p.topology }, { participating_listings: (p.listings || []).map((l) => ({ listing: l })) });
		if (!profile) continue;
		const pressed = await groupButton(page, "Publication", "Capture plan for review");
		await w.settle(page, 2500);
		const msgs = await w.messages(page);
		const st = await w.formState(page);
		if (st.doctype !== "PIM WooCommerce Plan Snapshot") {
			w.note("manager", `STUCK ${p.tag}: plan not captured (pressed=${pressed}) ${JSON.stringify(msgs)}`);
			continue;
		}
		const plan = await page.evaluate(() => {
			const x = JSON.parse(cur_frm.doc.provider_plan);
			const doc = (x.simple_product || x.variable_parent || {}).document || {};
			return {
				type: doc.type,
				name: doc.name,
				sku: doc.sku || null,
				blockers: x.blocking_dependencies.map((b) => b.message),
				warnings: x.warnings,
				selectors: (doc.attributes || []).filter((a) => a.variation).map((a) => a.name + ": " + a.options.join(" | ")),
				specifications: (doc.attributes || []).filter((a) => !a.variation).map((a) => a.name + ": " + a.options.join(" | ")),
				variations: x.variations.map((v) => v.document.attributes.map((a) => a.name + "=" + a.option).join(", ") + " [" + v.document.sku + "]"),
			};
		});
		w.note("manager", `${p.tag} plan ${st.name}: ${JSON.stringify(plan)}`);
		await w.shot(page, `${p.tag}_plan_review`, { full: true });
	}
	w.note("manager", "home cards at the end: " + JSON.stringify(await cards(page)));
	await w.go(page, "/desk/pim-listing");
	await page.waitForTimeout(900);
	await w.shot(page, "manager_listing_list_approved");
	await s.browser.close();
	w.finish();
})().catch((e) => {
	console.error(e);
	w.finish();
	process.exit(1);
});
