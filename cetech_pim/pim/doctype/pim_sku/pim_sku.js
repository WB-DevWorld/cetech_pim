// The PIM SKU form.
//
// ERPNext Item box: catalogue staff cannot list or open Items, so the box uses the PIM's own
// lookup (code and name only) and the three read-only Item fields are filled by a PIM call.
//
// Variant values: a new row can only pick one of the family's variant dimensions, and the
// form says which dimensions this product's items differ by. The label is written by the
// server from the values.
//
// Item made by the PIM: where PIM Settings lets the PIM make ERPNext Items and the person may,
// the Item box of a new SKU may be left empty, and the box says what will happen. The Item is
// made by the server when the SKU is saved (services/items.py). Nothing here writes the Item.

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
				api.showItemMaking(frm, root.frappe);
			},
			product_model: function (frm) {
				api.showVariantDimensions(frm, root.frappe);
				api.showItemMaking(frm, root.frappe);
			},
			erp_item: function (frm) {
				api.showItemSnapshot(frm, root.frappe);
				api.showItemMaking(frm, root.frappe);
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
	var MAKING_METHOD = "cetech_pim.services.items.read_item_making";
	var MAKING_TEXT =
		"Leave this empty and the PIM makes the ERPNext Item when you save. Its Item code will be this item's PIM code. It goes in item group {0}, with the stock unit chosen below, or {1} if none is chosen. No price, cost or stock is written.";
	var MAKING_NO_GROUP_TEXT =
		"The PIM can make the ERPNext Item for this item, but this product's family has no ERPNext item group yet, and PIM Settings has none. Pick an existing ERPNext Item, or set the group on the family first.";
	var MAKING_SHOP_TEXT = "Its sales count for {0}.";
	var MAKING_NO_SHOP_TEXT =
		"The PIM can make the ERPNext Item for this item, but every Item needs its shop or business, and none is chosen. Pick an existing ERPNext Item, or choose Shop or Business Cost Centre on the product or its family first.";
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

	function format(text, values) {
		return text.replace(/\{(\d+)\}/g, function (match, index) {
			var value = values[Number(index)];
			return value === undefined || value === null || value === "" ? "-" : String(value);
		});
	}

	// True when this new SKU may be saved without an Item, because the PIM will make it.
	function mayLeaveItemEmpty(frm, making) {
		return Boolean(
			making && making.enabled && making.may_make && frm.doc && frm.doc.__islocal && !frm.doc.erp_item
		);
	}

	function itemMakingText(making) {
		if (!(making && making.item_group)) return translate(MAKING_NO_GROUP_TEXT);
		if (making.cost_centre_missing) return translate(MAKING_NO_SHOP_TEXT);
		var text = format(translate(MAKING_TEXT), [making.item_group, making.stock_uom]);
		if (making.cost_centre) text += " " + format(translate(MAKING_SHOP_TEXT), [making.cost_centre]);
		return text;
	}

	// The box's own help, kept the first time it is replaced, so that it comes back after the save.
	function ownHelp(frm) {
		if (frm.__pimItemHelp === undefined) {
			var field = frm.fields_dict && frm.fields_dict.erp_item;
			frm.__pimItemHelp = (field && field.df && field.df.description) || "";
		}
		return frm.__pimItemHelp;
	}

	function applyItemMaking(frm, making) {
		var leave = mayLeaveItemEmpty(frm, making);
		var help = ownHelp(frm);
		frm.toggle_reqd("erp_item", !leave);
		frm.set_df_property("erp_item", "description", leave ? itemMakingText(making) : help);
		if (leave) fillStockUnit(frm, making);
	}

	// A new form opens with ERPNext's own default unit. Put the one of PIM Settings there, once, so
	// that a unit the person chooses afterwards is kept.
	function fillStockUnit(frm, making) {
		var untouched = frm.__pimUnitFilledFor !== frm.doc.name;
		if (!making.stock_uom || !(untouched || !frm.doc.stock_uom)) return;
		frm.__pimUnitFilledFor = frm.doc.name;
		frm.doc.stock_uom = making.stock_uom;
		if (frm.refresh_field) frm.refresh_field("stock_uom");
	}

	function showItemMaking(frm, desk) {
		// Only a new SKU can have its Item made. A saved SKU always names its Item.
		if (!frm.doc || !frm.doc.__islocal) {
			applyItemMaking(frm, null);
			return;
		}
		var product = frm.doc.product_model || null;
		desk.call({
			method: MAKING_METHOD,
			args: { product_model: product },
			callback: function (response) {
				// The product may have been changed again while the answer was on its way.
				if (!frm.doc || (frm.doc.product_model || null) !== product) return;
				applyItemMaking(frm, response && response.message);
			},
		});
	}

	return {
		itemQuery: ITEM_QUERY,
		makingMethod: MAKING_METHOD,
		mayLeaveItemEmpty: mayLeaveItemEmpty,
		itemMakingText: itemMakingText,
		applyItemMaking: applyItemMaking,
		showItemMaking: showItemMaking,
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
