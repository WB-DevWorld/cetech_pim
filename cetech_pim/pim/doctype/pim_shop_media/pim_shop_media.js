// Copyright (c) 2026, CETECH Ghana
// License: MIT. See license.txt

frappe.ui.form.on("PIM Shop Media", {
	setup(frm) {
		frm.set_query("product_media", "chosen", () => ({
			filters: { product_model: frm.doc.product_model || "", enabled: 1 },
		}));
	},
	refresh(frm) {
		const own = [frm.doc.pictures, frm.doc.videos_and_documents].includes("Own Choice");
		frm.toggle_display("section_break_chosen", own);
		if (frm.doc.product_model) {
			frm.add_custom_button(__("Choose with the pictures in view"), () =>
				frappe.set_route("pim-home", "product", frm.doc.product_model)
			);
		}
	},
	pictures: (frm) => frm.trigger("refresh"),
	videos_and_documents: (frm) => frm.trigger("refresh"),
});
