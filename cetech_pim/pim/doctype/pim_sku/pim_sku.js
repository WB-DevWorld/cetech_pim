// The PIM SKU form.
//
// ERPNext Item box: catalogue staff cannot list or open Items, so the box uses the PIM's own
// lookup (code and name only) and the three read-only Item fields are filled by a PIM call.
//
// Variant values: a new row can only pick one of the family's variant dimensions, and the
// form says which dimensions this product's items differ by. The label is written by the
// server from the values. Nothing here writes the Item.

(function (root, factory) {
	var api = factory(root);
	if (typeof module === "object" && module.exports) {
		module.exports = api;
	}
	if (root.frappe && root.frappe.ui && root.frappe.ui.form) {
		root.frappe.ui.form.on("PIM SKU", {
			setup: function (frm) {
				api.setItemQuery(frm);
				api.setVariantQueries(frm, root);
			},
			refresh: function (frm) {
				api.showVariantDimensions(frm, root.frappe);
			},
			product_model: function (frm) {
				api.showVariantDimensions(frm, root.frappe);
			},
			erp_item: function (frm) {
				api.showItemSnapshot(frm, root.frappe);
			},
		});
	}
})(typeof globalThis !== "undefined" ? globalThis : this, function (root) {
	var ITEM_QUERY = "cetech_pim.services.sku.item_link_query";
	var SNAPSHOT_METHOD = "cetech_pim.services.sku.read_item_snapshot";
	var SNAPSHOT_FIELDS = ["item_code", "item_name", "stock_uom"];
	var DIMENSION_QUERY = "cetech_pim.services.variants.variant_dimension_query";
	var UNIT_QUERY = "cetech_pim.services.attributes.unit_query";
	var DIMENSION_METHOD = "cetech_pim.services.variants.read_variant_dimensions";
	var VARIANT_TABLE = "variant_values";
	var NO_DIMENSIONS =
		"This product's family has no variant dimensions, so there is nothing to enter here. If this product comes in sizes, colours or similar, ask a PIM Manager to mark those attributes as variant dimensions on the family.";
	var CHOOSE_PRODUCT = "Choose the product first to see what its items differ by.";

	function translate(text) {
		return typeof root.__ === "function" ? root.__(text) : text;
	}

	function setItemQuery(frm) {
		frm.set_query("erp_item", function () {
			return { query: ITEM_QUERY };
		});
	}

	function setVariantQueries(frm, scope) {
		frm.set_query("attribute", VARIANT_TABLE, function (doc) {
			return { query: DIMENSION_QUERY, filters: { product_model: (doc && doc.product_model) || "" } };
		});
		frm.set_query("value_option", VARIANT_TABLE, function (doc, cdt, cdn) {
			var locals = scope && scope.locals;
			var row = locals && locals[cdt] ? locals[cdt][cdn] : null;
			return { filters: { attribute: (row && row.attribute) || "", enabled: 1 } };
		});
		// A measurement's unit box offers the units its attribute lists, or every unit when it lists none.
		frm.set_query("measurement_uom", VARIANT_TABLE, function (doc, cdt, cdn) {
			var locals = scope && scope.locals;
			var row = locals && locals[cdt] ? locals[cdt][cdn] : null;
			return { query: UNIT_QUERY, filters: { attribute: (row && row.attribute) || "" } };
		});
	}

	function dimensionText(dimensions) {
		if (!dimensions.length) return translate(NO_DIMENSIONS);
		var names = dimensions.map(function (row) {
			return row.attribute_name || row.attribute;
		});
		return (
			translate("Items of this product differ by:") + " " + names.join(", ") + ". " +
			translate("Add one row for each. The label is written from them when you save.")
		);
	}

	// A table's description is drawn once, by its grid. Setting the property alone does not redraw it.
	function describe(frm, text) {
		frm.set_df_property(VARIANT_TABLE, "description", text);
		var field = typeof frm.get_field === "function" ? frm.get_field(VARIANT_TABLE) : null;
		var grid = field && field.grid;
		if (grid && typeof grid.set_grid_description === "function") {
			if (grid.df) grid.df.description = text;
			grid.set_grid_description();
		}
	}

	function paintDimensions(frm, dimensions) {
		describe(frm, dimensionText(dimensions));
		// The label is typed by hand only where the family has no variant dimensions to write it from.
		frm.set_df_property("variant_label", "read_only", dimensions.length ? 1 : 0);
	}

	function showVariantDimensions(frm, desk) {
		var product = frm.doc && frm.doc.product_model;
		if (!product) {
			describe(frm, translate(CHOOSE_PRODUCT));
			return;
		}
		desk.call({
			method: DIMENSION_METHOD,
			args: { product_model: product },
			callback: function (response) {
				// The product may have been changed again while the answer was on its way.
				if (!frm.doc || frm.doc.product_model !== product) return;
				var dimensions = response && Array.isArray(response.message) ? response.message : null;
				if (!dimensions) return;
				paintDimensions(frm, dimensions);
			},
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
		dimensionQuery: DIMENSION_QUERY,
		dimensionMethod: DIMENSION_METHOD,
		noDimensions: NO_DIMENSIONS,
		setItemQuery: setItemQuery,
		setVariantQueries: setVariantQueries,
		dimensionText: dimensionText,
		showVariantDimensions: showVariantDimensions,
		showItemSnapshot: showItemSnapshot,
	};
});
