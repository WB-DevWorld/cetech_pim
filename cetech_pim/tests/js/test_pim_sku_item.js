const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("fs");
const path = require("path");

const registered = {};
global.frappe = {
	ui: {
		form: {
			on(doctype, events) {
				registered[doctype] = events;
			},
		},
	},
};

const api = require("../../pim/doctype/pim_sku/pim_sku.js");
const root = path.join(__dirname, "..", "..");

function form(doc) {
	const queries = {};
	const refreshed = [];
	return {
		doc: doc,
		queries: queries,
		refreshed: refreshed,
		set_query(fieldname, fn) {
			queries[fieldname] = fn;
		},
		refresh_field(fieldname) {
			refreshed.push(fieldname);
		},
	};
}

test("the Item box uses the PIM lookup and registers on the SKU form", () => {
	assert.ok(registered["PIM SKU"].setup);
	assert.ok(registered["PIM SKU"].erp_item);
	const frm = form({});
	registered["PIM SKU"].setup(frm);
	assert.deepEqual(frm.queries.erp_item(), { query: "cetech_pim.services.sku.item_link_query" });
});

test("picking an Item shows its code, name and stock unit and asks for nothing else", () => {
	const frm = form({ erp_item: "DRILL-1" });
	const calls = [];
	api.showItemSnapshot(frm, {
		call(options) {
			calls.push(options);
			options.callback({ message: { item_code: "DRILL-1", item_name: "Drill", stock_uom: "Nos", valuation_rate: 9 } });
		},
	});
	assert.equal(calls.length, 1);
	assert.equal(calls[0].method, "cetech_pim.services.sku.read_item_snapshot");
	assert.deepEqual(calls[0].args, { erp_item: "DRILL-1" });
	assert.equal(frm.doc.item_code, "DRILL-1");
	assert.equal(frm.doc.item_name, "Drill");
	assert.equal(frm.doc.stock_uom, "Nos");
	assert.equal(frm.doc.valuation_rate, undefined);
	assert.deepEqual(frm.refreshed, ["item_code", "item_name", "stock_uom"]);
});

test("clearing the Item clears the three fields without a call", () => {
	const frm = form({ erp_item: "", item_code: "OLD", item_name: "Old", stock_uom: "Nos" });
	api.showItemSnapshot(frm, {
		call() {
			throw new Error("no call expected");
		},
	});
	assert.equal(frm.doc.item_code, null);
	assert.equal(frm.doc.item_name, null);
	assert.equal(frm.doc.stock_uom, null);
});

test("an answer for an Item that is no longer chosen is ignored", () => {
	const frm = form({ erp_item: "FIRST" });
	let answer;
	api.showItemSnapshot(frm, {
		call(options) {
			answer = options.callback;
		},
	});
	frm.doc.erp_item = "SECOND";
	answer({ message: { item_code: "FIRST", item_name: "First", stock_uom: "Nos" } });
	assert.equal(frm.doc.item_code, undefined);
});

test("the SKU fields no longer ask Frappe to fetch from the Item", () => {
	const meta = JSON.parse(fs.readFileSync(path.join(root, "pim", "doctype", "pim_sku", "pim_sku.json"), "utf8"));
	for (const fieldname of api.snapshotFields) {
		const df = meta.fields.find((row) => row.fieldname === fieldname);
		assert.equal(df.fetch_from, undefined, fieldname);
		if (fieldname === "stock_uom") {
			// 0.16: open only on a new SKU with no Item, where the PIM may make the Item with this unit.
			// The server still copies the Item's own unit over it once an Item is linked.
			assert.equal(df.read_only_depends_on, "eval:doc.erp_item || !doc.__islocal", fieldname);
		} else {
			assert.equal(df.read_only, 1, fieldname);
		}
	}
});

function variantForm(doc) {
	const queries = {};
	const properties = {};
	return {
		doc: doc,
		queries: queries,
		properties: properties,
		set_query(fieldname, tableOrFn, maybeFn) {
			if (typeof tableOrFn === "function") queries[fieldname] = tableOrFn;
			else queries[tableOrFn + "." + fieldname] = maybeFn;
		},
		set_df_property(fieldname, property, value) {
			properties[fieldname + "." + property] = value;
		},
	};
}

test("a new variant row is offered only this product's variant dimensions", () => {
	const frm = variantForm({ product_model: "paint" });
	api.setVariantQueries(frm, { locals: { "PIM Product Attribute Value": { row1: { attribute: "colour" } } } });
	assert.deepEqual(frm.queries["variant_values.attribute"]({ product_model: "paint" }), {
		query: "cetech_pim.services.variants.variant_dimension_query",
		filters: { product_model: "paint" },
	});
	assert.deepEqual(frm.queries["variant_values.value_option"]({}, "PIM Product Attribute Value", "row1"), {
		filters: { attribute: "colour", enabled: 1 },
	});
});

test("the form says what the product's items differ by, and locks the label", () => {
	const frm = variantForm({ product_model: "paint" });
	const calls = [];
	api.showVariantDimensions(frm, {
		call(options) {
			calls.push(options);
			options.callback({
				message: [
					{ attribute: "volume", attribute_name: "Volume" },
					{ attribute: "colour", attribute_name: "Colour" },
				],
			});
		},
	});
	assert.equal(calls[0].method, "cetech_pim.services.variants.read_variant_dimensions");
	assert.deepEqual(calls[0].args, { product_model: "paint" });
	assert.match(frm.properties["variant_values.description"], /differ by: Volume, Colour\./);
	assert.equal(frm.properties["variant_label.read_only"], 1);
});

test("a family without variant dimensions says so and leaves the label to be typed", () => {
	const frm = variantForm({ product_model: "cable" });
	api.showVariantDimensions(frm, {
		call(options) {
			options.callback({ message: [] });
		},
	});
	assert.equal(frm.properties["variant_values.description"], api.noDimensions);
	assert.equal(frm.properties["variant_label.read_only"], 0);
});

test("no product yet asks for one, and a late answer for another product is ignored", () => {
	const empty = variantForm({});
	api.showVariantDimensions(empty, {
		call() {
			throw new Error("no call expected");
		},
	});
	assert.match(empty.properties["variant_values.description"], /Choose the product first/);

	const frm = variantForm({ product_model: "first" });
	let answer;
	api.showVariantDimensions(frm, {
		call(options) {
			answer = options.callback;
		},
	});
	frm.doc.product_model = "second";
	answer({ message: [{ attribute: "size", attribute_name: "Size" }] });
	assert.equal(frm.properties["variant_values.description"], undefined);
});

test("the form redraws the hint under the variant table, not only its stored text", () => {
	const drawn = [];
	const frm = variantForm({ product_model: "paint" });
	frm.get_field = function (fieldname) {
		const grid = {
			df: {},
			set_grid_description() {
				drawn.push([fieldname, grid.df.description]);
			},
		};
		return { grid: grid };
	};
	api.showVariantDimensions(frm, {
		call(options) {
			options.callback({ message: [{ attribute: "size", attribute_name: "Size" }] });
		},
	});
	assert.equal(drawn.length, 1);
	assert.equal(drawn[0][0], "variant_values");
	assert.match(drawn[0][1], /differ by: Size\./);
	assert.equal(frm.properties["variant_values.description"], drawn[0][1]);
});

function makingForm(doc) {
	const reqd = {};
	const properties = {};
	const df = { description: "Pick the Item." };
	return {
		doc: doc,
		fields_dict: { erp_item: { df: df } },
		reqd: reqd,
		properties: properties,
		toggle_reqd(fieldname, value) {
			reqd[fieldname] = value;
		},
		set_df_property(fieldname, property, value) {
			properties[fieldname + "." + property] = value;
			if (fieldname === "erp_item") df[property] = value;
		},
	};
}

const MAKING = { enabled: true, may_make: true, item_group: "Paints", stock_uom: "Nos" };

test("a PIM Manager may leave the Item empty on a new SKU when the PIM makes Items", () => {
	const frm = makingForm({ __islocal: 1 });
	api.applyItemMaking(frm, MAKING);
	assert.equal(frm.reqd.erp_item, false);
	const text = frm.properties["erp_item.description"];
	assert.match(text, /PIM makes the ERPNext Item when you save/);
	assert.match(text, /item group Paints/);
	assert.match(text, /or Nos if none is chosen/);
	assert.match(text, /No price, cost or stock is written/);
});

test("a new form takes the unit of PIM Settings once, and keeps the one the person chooses", () => {
	const frm = makingForm({ __islocal: 1, name: "new-1", stock_uom: "Nos" });
	const pieces = { ...MAKING, stock_uom: "Pieces" };
	api.applyItemMaking(frm, pieces);
	assert.equal(frm.doc.stock_uom, "Pieces");
	frm.doc.stock_uom = "Meter";
	api.applyItemMaking(frm, pieces);
	assert.equal(frm.doc.stock_uom, "Meter");
	frm.doc = { __islocal: 1, name: "new-2", stock_uom: "Nos" };
	api.applyItemMaking(frm, { ...MAKING, stock_uom: null });
	assert.equal(frm.doc.stock_uom, "Nos");
	api.applyItemMaking(frm, { ...pieces, may_make: false });
	assert.equal(frm.doc.stock_uom, "Nos");
});

test("the Item stays required when the switch is off, for an Editor, or on a saved SKU", () => {
	for (const making of [
		{ ...MAKING, enabled: false },
		{ ...MAKING, may_make: false },
		null,
	]) {
		const frm = makingForm({ __islocal: 1 });
		api.applyItemMaking(frm, making);
		assert.equal(frm.reqd.erp_item, true);
		assert.equal(frm.properties["erp_item.description"], "Pick the Item.");
	}
	const saved = makingForm({ name: "PIM-SKU-00001", erp_item: "PIM-000001" });
	api.applyItemMaking(saved, MAKING);
	assert.equal(saved.reqd.erp_item, true);
	const picked = makingForm({ __islocal: 1, erp_item: "SKU001" });
	assert.equal(api.mayLeaveItemEmpty(picked, MAKING), false);
});

test("a saved SKU does not ask the server whether the Item may be made", () => {
	let calls = 0;
	const frm = makingForm({ name: "PIM-SKU-00001", erp_item: "PIM-000001" });
	api.showItemMaking(frm, { call: () => (calls += 1) });
	assert.equal(calls, 0);
	assert.equal(frm.reqd.erp_item, true);
	const fresh = makingForm({ __islocal: 1 });
	api.showItemMaking(fresh, {
		call(options) {
			calls += 1;
			assert.equal(options.method, "cetech_pim.services.items.read_item_making");
			options.callback({ message: MAKING });
		},
	});
	assert.equal(calls, 1);
	assert.equal(fresh.reqd.erp_item, false);
});

test("an empty stock unit reads as a dash, not as undefined", () => {
	assert.match(api.itemMakingText({ item_group: "Paints", stock_uom: null }), /or - if none/);
});

test("a family with no item group says what to do, and does not say the Item will be made", () => {
	const text = api.itemMakingText({ item_group: "", stock_uom: "Nos" });
	assert.equal(
		text,
		"The PIM can make the ERPNext Item for this item, but this product's family has no ERPNext item group yet, and PIM Settings has none. Pick an existing ERPNext Item, or set the group on the family first."
	);
	assert.doesNotMatch(text, /Leave this empty/);
});

test("the form names the shop the Item gets, and says what to do when every Item needs one and none is chosen", () => {
	assert.match(api.itemMakingText({ ...MAKING, cost_centre: "Paint Shop - C" }), /Its sales count for Paint Shop - C\.$/);
	assert.doesNotMatch(api.itemMakingText(MAKING), /sales count/);
	const missing = api.itemMakingText({ ...MAKING, cost_centre_missing: true });
	assert.match(missing, /choose Shop or Business Cost Centre on the product or its family first/);
	assert.doesNotMatch(missing, /Leave this empty/);
});

test("the form asks for the chosen product's group, and ignores a late answer for another product", () => {
	const frm = makingForm({ __islocal: 1, product_model: "paint" });
	let pending;
	api.showItemMaking(frm, {
		call(options) {
			assert.deepEqual(options.args, { product_model: "paint" });
			pending = options.callback;
		},
	});
	frm.doc.product_model = "screws";
	pending({ message: MAKING });
	assert.equal(frm.reqd.erp_item, undefined);
});

test("after the save the Item box gets its own help back", () => {
	const frm = makingForm({ __islocal: 1 });
	api.applyItemMaking(frm, MAKING);
	assert.match(frm.properties["erp_item.description"], /Leave this empty/);
	frm.doc = { name: "PIM-SKU-00001", erp_item: "PIM-000001" };
	api.showItemMaking(frm, { call: () => assert.fail("no call for a saved SKU") });
	assert.equal(frm.properties["erp_item.description"], "Pick the Item.");
	assert.equal(frm.reqd.erp_item, true);
});
