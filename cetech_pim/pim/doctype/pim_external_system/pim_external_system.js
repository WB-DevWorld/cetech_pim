// Copyright (c) 2026, CETECH Ghana
// License: MIT. See license.txt

// System Code is a choice (decision D28). The kinds of store come from the apps that work with
// them (services/external.py, store_system_choices). A saved record keeps its own code even
// when no installed app declares it.
frappe.ui.form.on("PIM External System", {
	refresh(frm) {
		frappe
			.call("cetech_pim.services.external.read_store_system_choices", {
				current: frm.is_new() ? null : frm.doc.system_code,
			})
			.then((r) => {
				const choices = r.message || [];
				frm.__store_system_choices = choices;
				frm.set_df_property("system_code", "options", [{ value: "", label: "" }, ...choices]);
				if (frm.is_new() && !choices.length) {
					frm.set_intro(
						__("No app that works with a store is installed, so there is no kind of store to choose. Ask whoever looks after the site."),
						"orange",
					);
				}
			});
	},
	system_code(frm) {
		const chosen = (frm.__store_system_choices || []).find((row) => row.value === frm.doc.system_code);
		if (chosen && !frm.doc.system_name) {
			frm.set_value("system_name", chosen.label);
		}
	},
});
