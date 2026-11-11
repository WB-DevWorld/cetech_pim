// Step 3 screen check: Item is pick-only for catalogue staff, and the SKU form still works.
const w = require("../lib");
const VIS = ".page-container:not([style*='display: none'])";
const FREE_ITEM = process.env.WALK_FREE_ITEM || "AZAR-AZARTEX-4L-MAGNOLIA";
const COST_ITEM = process.env.WALK_COST_ITEM || "TIDLI20668";

async function look(page, route, name) {
	await w.go(page, route);
	await page.waitForTimeout(800);
	const msgs = await w.messages(page, false);
	const text = await page.evaluate(() => (document.querySelector(".page-container:not([style*='display: none'])") || document.body).innerText.replace(/\s+/g, " ").slice(0, 260));
	await w.shot(page, name);
	await w.messages(page);
	w.note(page.role, `${route} -> ${msgs.length ? JSON.stringify(msgs) : ""} ${text}`);
}

(async () => {
	for (const role of ["editor", "manager"]) {
		const { browser, page } = await w.open(role);
		await look(page, `/desk/item/${COST_ITEM}`, "item_form_refused");
		await look(page, "/desk/item", "item_list_empty");
		await look(page, `/printview?doctype=Item&name=${COST_ITEM}&format=Standard`, "item_print_refused");
		if (role === "editor") {
			// the SKU form: pick an Item through the box, see the snapshot, save
			await w.go(page, "/desk/pim-sku/new");
			await w.setField(page, "product_model", "Azar Azartex");
			const input = page.locator(`${VIS} .frappe-control[data-fieldname="erp_item"] input`).first();
			await input.click();
			await input.pressSequentially("magnolia", { delay: 20 });
			await page.waitForTimeout(1500);
			const offered = await page.evaluate(() => [...document.querySelectorAll(".page-container:not([style*='display: none']) .frappe-control[data-fieldname='erp_item'] [role='option']")].map((o) => o.innerText.trim().replace(/\s+/g, " ")));
			w.note(role, "Item box offers for 'magnolia': " + JSON.stringify(offered));
			await w.shot(page, "sku_item_box_offers");
			const pick = page.locator(`${VIS} .frappe-control[data-fieldname="erp_item"] [role='option']`, { hasText: FREE_ITEM }).first();
			if (await pick.isVisible().catch(() => false)) {
				await pick.click();
				await w.settle(page, 1200);
				const msgs = await w.messages(page, false);
				const snap = await page.evaluate(() => ({ erp_item: cur_frm.doc.erp_item, item_code: cur_frm.doc.item_code, item_name: cur_frm.doc.item_name, stock_uom: cur_frm.doc.stock_uom }));
				w.note(role, `after picking: ${JSON.stringify(snap)} messages=${JSON.stringify(msgs)}`);
				await page.locator(`${VIS} .frappe-control[data-fieldname="erp_item"]`).scrollIntoViewIfNeeded();
				await w.shot(page, "sku_item_picked_snapshot_shown");
				await w.messages(page);
				await w.setField(page, "variant_label", "4 L / Magnolia");
				const r = await w.save(page);
				await w.messages(page);
				w.note(role, "SKU save: " + JSON.stringify({ isNew: r.st.isNew, name: r.st.name, msgs: r.msgs }));
				await w.shot(page, "sku_saved_with_picked_item");
				// a second enabled SKU for the same Item must be refused with the plain message
				await w.go(page, "/desk/pim-sku/new");
				await w.setField(page, "product_model", "Azar Azartex");
				await w.setField(page, "erp_item", FREE_ITEM, { search: "magnolia" });
				const again = await w.save(page);
				w.note(role, "second SKU for the same Item: " + JSON.stringify({ isNew: again.st.isNew, msgs: again.msgs }));
				await w.shot(page, "sku_second_for_same_item_refused");
				await w.messages(page);
			} else {
				w.note(role, `STUCK ${FREE_ITEM} is not offered in the Item box`);
			}
			// the ERPNext tile and what is behind it
			await look(page, "/desk", "home_tiles");
			await look(page, "/desk/stock", "stock_workspace");
		}
		await browser.close();
	}
	w.finish();
})().catch((e) => {
	console.error(e);
	w.finish();
	process.exit(1);
});
