const w = require("../lib");
const { createDoc } = require("../common");

(async () => {
	const { browser, page } = await w.open("manager");

	// Can a manager add the ERPNext masters a product needs?
	for (const dt of ["item", "brand", "uom", "item-group"]) {
		await w.go(page, `/desk/${dt}/new`);
		const st = await w.formState(page);
		await w.messages(page);
		w.note("manager", `open /desk/${dt}/new -> form=${st.form} buttons=${JSON.stringify(st.primary)} ${st.text || ""}`);
	}

	await createDoc(page, "pim-attribute-group", { group_code: "performance", group_name: "Performance" });
	await createDoc(page, "pim-attribute-group", { group_code: "general", group_name: "General" });
	await createDoc(page, "pim-attribute", { attribute_code: "max_torque", attribute_name: "Maximum torque", attribute_group: "Performance", data_type: "Measurement" }, {}, { shot: "attribute_torque" });
	await createDoc(page, "pim-attribute", { attribute_code: "motor_type", attribute_name: "Motor type", attribute_group: "Performance", data_type: "Select" });
	await createDoc(page, "pim-attribute", { attribute_code: "power_source", attribute_name: "Power source", attribute_group: "General", data_type: "Text" });
	await createDoc(page, "pim-attribute-option", { attribute: "motor_type", option_code: "brushless", option_label: "Brushless" });
	await createDoc(page, "pim-attribute-option", { attribute: "motor_type", option_code: "brushed", option_label: "Brushed" });

	await createDoc(
		page,
		"pim-product-family",
		{ family_code: "power_drills", family_name: "Power Drills" },
		{
			family_attributes: [
				{ attribute: "max_torque", required: 1, filterable: 1, comparable: 1, sort_order: 10 },
				{ attribute: "motor_type", required: 1, filterable: 1, sort_order: 20 },
				{ attribute: "power_source", required: 0, sort_order: 30 },
			],
		},
		{ shot: "family_power_drills" }
	);

	await createDoc(page, "pim-category", { category_code: "tools", category_name: "Tools", is_group: 1 });
	await createDoc(page, "pim-category", { category_code: "drills", category_name: "Drills", parent_pim_category: "Tools", is_group: 1 });
	await createDoc(page, "pim-category", { category_code: "handheld_power_drills", category_name: "Handheld Power Drills", parent_pim_category: "Drills" }, {}, { shot: "category_leaf" });

	await createDoc(page, "pim-external-system", { system_code: "woocommerce", system_name: "WooCommerce", system_kind: "Commerce" });
	await createDoc(page, "pim-external-instance", { instance_code: "cetech_store_local", instance_name: "CETECH web store (laptop rehearsal)", external_system: "WooCommerce", environment: "Development" }, {}, { shot: "external_instance" });
	await createDoc(
		page,
		"pim-sales-surface",
		{ surface_code: "cetech_web_store", surface_name: "CETECH web store", external_instance: "CETECH web store", surface_kind: "Ecommerce" },
		{ allowed_audiences: [{ audience: "retail" }] },
		{ shot: "sales_surface" }
	);

	await browser.close();
	w.finish();
})().catch((e) => {
	console.error(e);
	w.finish();
	process.exit(1);
});
