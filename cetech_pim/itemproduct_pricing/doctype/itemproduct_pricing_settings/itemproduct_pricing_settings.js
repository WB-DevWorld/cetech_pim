// Copyright (c) 2026, CETECH Ghana
// License: MIT. See license.txt

frappe.ui.form.on("ItemProduct Pricing Settings", {
	refresh(frm) {
		[
			["Pricing Policy", __("Pricing Policies")],
			["Price Floor", __("Price Floors")],
			["Price Floor Exception", __("Price Floor Exceptions")],
		].forEach(([doctype, label]) => {
			if (frappe.model.can_read(doctype)) {
				frm.add_custom_button(label, () => frappe.set_route("List", doctype), __("Open"));
			}
		});
		frm.add_custom_button(__("Work Out All Floors Again"), () => {
			frappe
				.call("cetech_pim.itemproduct_pricing.engine.recalculate_all")
				.then((r) => {
					const count = r.message || 0;
					frappe.show_alert({
						message:
							count === 1
								? __("1 item is being worked out again in the background.")
								: __("{0} items are being worked out again in the background.", [count]),
						indicator: "blue",
					});
				});
		});
	},
});
