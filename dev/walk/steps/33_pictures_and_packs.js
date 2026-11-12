// Screen check for 0.11, on the laptop pilot site: the pictures of a product are shown on its
// page; the Editor replaces the main picture and removes another picture in one step each;
// the Reviewer sees the pictures and can change none; the same pack under a second name is
// refused with the first one named.
const w = require("../lib");
const path = require("path");
const VIS = ".page-container:not([style*='display: none'])";
const MODEL = process.env.WALK_MODEL || "lpg_gas_hose_8mm";
const PICTURE = path.join(__dirname, "..", "placeholder_product_image.png");

async function strip(page) {
	return page.evaluate(() => {
		const images = [...document.querySelectorAll(".page-container:not([style*='display: none']) .pim-picture img")];
		return {
			pictures: images.length,
			loaded: images.filter((image) => image.complete && image.naturalWidth > 0).length,
			captions: [...document.querySelectorAll(".page-container:not([style*='display: none']) .pim-picture .text-muted")].map((e) => e.innerText.trim()),
			removeLinks: document.querySelectorAll(".page-container:not([style*='display: none']) .pim-picture-remove").length,
		};
	});
}

async function placements(page) {
	return page.evaluate(
		async (model) =>
			(
				await frappe.db.get_list("PIM Product Media", {
					filters: { product_model: model },
					fields: ["name", "media_role", "enabled"],
					order_by: "creation asc",
				})
			).map((row) => `${row.name} ${row.media_role} ${row.enabled ? "on" : "off"}`),
		MODEL
	);
}

async function pictureMenu(page) {
	const btn = page.locator(`${VIS} .page-actions button:has-text("Pictures"), ${VIS} .form-inner-toolbar button:has-text("Pictures")`).first();
	if (!(await btn.isVisible().catch(() => false))) return null;
	await btn.click();
	await page.waitForTimeout(600);
	return page.evaluate(() => [...document.querySelectorAll('[role="menuitem"], .dropdown-menu.show .dropdown-item')].filter((e) => e.offsetParent).map((e) => e.innerText.trim()));
}

(async () => {
	let s = await w.open("editor");
	await w.go(s.page, `/desk/pim-product-model/${MODEL}`);
	await s.page.waitForTimeout(2500);
	w.note("editor", "pictures on the page: " + JSON.stringify(await strip(s.page)));
	w.note("editor", "placements before: " + JSON.stringify(await placements(s.page)));
	await w.shot(s.page, "pictures_on_the_page");

	const items = await pictureMenu(s.page);
	w.note("editor", "Pictures menu offers: " + JSON.stringify(items));
	await w.shot(s.page, "pictures_menu");
	if (items && items.includes("Replace main picture")) {
		await s.page.getByRole("menuitem", { name: "Replace main picture", exact: true }).first().click();
		await w.settle(s.page, 900);
		await s.page.locator(".modal.show input[type=file]").first().setInputFiles(PICTURE);
		await w.settle(s.page, 900);
		await s.page.locator('.modal.show button:has-text("Upload")').last().click();
		await w.settle(s.page, 4000);
		w.note("editor", "after Replace main picture: messages=" + JSON.stringify(await w.messages(s.page, false)));
		await w.messages(s.page);
		w.note("editor", "placements after replace: " + JSON.stringify(await placements(s.page)));
		w.note("editor", "pictures on the page: " + JSON.stringify(await strip(s.page)));
		await w.shot(s.page, "after_replace");
	} else {
		await s.page.keyboard.press("Escape");
		w.note("editor", "STUCK Replace main picture is not offered");
	}

	// Remove the other picture from the strip.
	const other = s.page.locator(`${VIS} .pim-picture-remove[data-main="0"]`).first();
	if (await other.isVisible().catch(() => false)) {
		await other.click();
		await w.settle(s.page, 800);
		await w.shot(s.page, "remove_question");
		w.note("editor", "question: " + JSON.stringify(await s.page.evaluate(() => (document.querySelector(".modal.show .modal-body") || {}).innerText || "")));
		await s.page.locator('.modal.show button:has-text("Yes")').first().click();
		await w.settle(s.page, 3500);
		w.note("editor", "placements after remove: " + JSON.stringify(await placements(s.page)));
		w.note("editor", "pictures on the page: " + JSON.stringify(await strip(s.page)));
		await w.shot(s.page, "after_remove");
	} else {
		w.note("editor", "no other picture to remove on this product");
	}

	// The same pack under a second name.
	const refusal = await s.page.evaluate(async () => {
		try {
			await frappe.call({
				method: "frappe.client.insert",
				args: { doc: { doctype: "PIM Sellable Offer", offer_code: "walk_same_pack_again", sku: "PIM-SKU-00007", display_label: "Two hundred screws", quantity: 200, enabled: 1 } },
			});
			return "SAVED";
		} catch (error) {
			return (document.querySelector(".modal.show .msgprint") || {}).innerText || String(error);
		}
	});
	await w.settle(s.page, 800);
	await w.shot(s.page, "same_pack_refused");
	w.note("editor", "same pack under a second name: " + JSON.stringify(refusal));
	await w.messages(s.page);
	await s.browser.close();

	s = await w.open("reviewer");
	await w.go(s.page, `/desk/pim-product-model/${MODEL}`);
	await s.page.waitForTimeout(2500);
	w.note("reviewer", "pictures on the page: " + JSON.stringify(await strip(s.page)));
	w.note("reviewer", "Pictures menu: " + JSON.stringify(await pictureMenu(s.page)));
	await w.shot(s.page, "pictures_read_only");
	await s.browser.close();
	w.finish();
})().catch((error) => {
	console.error(error);
	process.exit(1);
});
