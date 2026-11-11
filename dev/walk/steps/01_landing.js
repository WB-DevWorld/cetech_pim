const w = require("../lib");

(async () => {
	for (const role of ["editor", "reviewer", "manager"]) {
		const { browser, page } = await w.open(role);
		w.note(role, "landed on " + page.url().replace(w.BASE, ""));
		await w.shot(page, "landing");
		await w.go(page, "/desk/product-information-management");
		await w.shot(page, "pim_workspace", { full: true });
		const links = await page.evaluate(() => [...document.querySelectorAll(".layout-main-section a, .layout-main-section .shortcut-widget-box")].map((a) => a.innerText.trim().replace(/\s+/g, " ")).filter(Boolean).slice(0, 60));
		w.note(role, "workspace entries: " + JSON.stringify(links));
		const side = await page.evaluate(() => [...document.querySelectorAll(".body-sidebar .sidebar-item-label, .body-sidebar .item-anchor")].map((a) => a.innerText.trim()).filter(Boolean));
		w.note(role, "sidebar: " + JSON.stringify(side));
		if (role === "editor") {
			await w.go(page, "/desk/pim-product-model");
			await w.shot(page, "product_list_empty");
			await w.go(page, "/desk/pim-product-model/new");
			await w.shot(page, "new_product_blank", { full: true });
			w.note(role, "new product form: " + JSON.stringify(await w.formState(page)));
			await w.setField(page, "product_family", "Power");
			await w.shot(page, "new_product_no_family");
			// Can the editor create the masters a product needs?
			for (const dt of ["pim-product-family", "pim-attribute", "pim-category", "pim-sales-surface", "item", "brand"]) {
				await w.go(page, `/desk/${dt}/new`);
				const st = await w.formState(page);
				await w.messages(page);
				w.note(role, `open /desk/${dt}/new -> ${JSON.stringify({ form: st.form, isNew: st.isNew, title: st.title, text: st.text, primary: st.primary })} url=${page.url().replace(w.BASE, "")}`);
				if (dt === "pim-product-family" || dt === "item") await w.shot(page, `new_${dt}_attempt`);
			}
		}
		await browser.close();
	}
	w.finish();
})().catch((e) => {
	console.error(e);
	w.finish();
	process.exit(1);
});
