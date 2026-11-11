// The ERPNext Item box on a PIM SKU.
// Catalogue staff cannot list or open Items, so the box uses the PIM's own lookup (code and
// name only) and the three read-only Item fields are filled by a PIM call. Nothing here
// writes the Item.

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) {
		module.exports = api;
	}
	if (root.frappe && root.frappe.ui && root.frappe.ui.form) {
		root.frappe.ui.form.on("PIM SKU", {
			setup: function (frm) {
				api.setItemQuery(frm);
			},
			erp_item: function (frm) {
				api.showItemSnapshot(frm, root.frappe);
			},
		});
	}
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
	var ITEM_QUERY = "cetech_pim.services.sku.item_link_query";
	var SNAPSHOT_METHOD = "cetech_pim.services.sku.read_item_snapshot";
	var SNAPSHOT_FIELDS = ["item_code", "item_name", "stock_uom"];

	function setItemQuery(frm) {
		frm.set_query("erp_item", function () {
			return { query: ITEM_QUERY };
		});
	}

	function apply(frm, values) {
		SNAPSHOT_FIELDS.forEach(function (fieldname) {
			frm.doc[fieldname] = (values && values[fieldname]) || null;
			if (typeof frm.refresh_field === "function") frm.refresh_field(fieldname);
		});
	}

	function showItemSnapshot(frm, desk) {
		var item = frm.doc && frm.doc.erp_item;
		if (!item) {
			apply(frm, null);
			return;
		}
		desk.call({
			method: SNAPSHOT_METHOD,
			args: { erp_item: item },
			callback: function (response) {
				// The Item may have been changed again while the answer was on its way.
				if (!frm.doc || frm.doc.erp_item !== item) return;
				apply(frm, response && response.message);
			},
		});
	}

	return {
		itemQuery: ITEM_QUERY,
		snapshotMethod: SNAPSHOT_METHOD,
		snapshotFields: SNAPSHOT_FIELDS,
		setItemQuery: setItemQuery,
		showItemSnapshot: showItemSnapshot,
	};
});
