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
	call() {
		throw new Error("unexpected call");
	},
};
global.__ = function (text) {
	return text;
};

const api = require("../../public/js/pim_form_guidance.js");
const root = path.join(__dirname, "..", "..");

function productForm() {
	const actions = [];
	return {
		doc: {
			product_family: "ux02a_r1_family",
			editorial_state: "Draft",
			attribute_values: [{ attribute: "ux02a_note", value_text: "kept" }],
		},
		actions,
		set_df_property() {},
		set_query(field, table, fn) {
			actions.push("query:" + field + ":" + table);
			if (typeof fn === "function") {
				fn(this.doc, "PIM Product Attribute Value", "row1");
			}
		},
		set_intro(html) {
			actions.push(html);
		},
		set_value() {
			throw new Error("guidance must not set a value");
		},
		save() {
			throw new Error("guidance must not save");
		},
		add_child() {
			throw new Error("guidance must not add a row");
		},
		is_new() {
			return false;
		},
	};
}

test("product guidance filters the picker and does not write the form", () => {
	const source = fs.readFileSync(path.join(root, "public", "js", "pim_form_guidance.js"), "utf8");
	assert.doesNotMatch(source, /set_value|frm\.save|add_child|grid\.remove|remove_all/);
	const frm = productForm();
	const methods = [];
	let specArgs;
	api.attachProduct(frm, {
		call(options) {
			methods.push(options.method);
			if (options.method.endsWith("read_specification_guidance")) {
				specArgs = options.args;
				options.callback({
					message: {
						missing: [
							{
								attribute: "voltage",
								attribute_name: '<img alt="x">',
								data_type: "Integer",
								enabled: 1,
							},
						],
						reason: "There is no safe empty placeholder.",
					},
				});
				return;
			}
			options.callback({ message: { lines: ["You can keep editing this working copy."] } });
		},
	});
	assert.deepEqual(methods, [
		"cetech_pim.services.form_guidance.read_specification_guidance",
		"cetech_pim.services.form_guidance.read_review_guidance",
	]);
	assert.ok(frm.actions.some((item) => item === "query:attribute:attribute_values"));
	assert.ok(frm.actions.some((item) => item === "query:value_option:attribute_values"));
	assert.ok(frm.actions.some((item) => item === "query:measurement_uom:attribute_values"));
	const intro = frm.actions.find((item) => String(item).includes("specification"));
	assert.match(intro, /does not remove specification rows/);
	assert.match(intro, /&lt;img alt=&quot;x&quot;&gt;/);
	assert.doesNotMatch(intro, /<img/);
	const sent = JSON.parse(specArgs.value_rows);
	assert.equal(sent[0].attribute, "ux02a_note");
	assert.equal(sent[0].value_text, "kept");
	assert.equal(Object.prototype.hasOwnProperty.call(sent[0], "value_integer"), false);
});

test("sent specification rows are the current values only", () => {
	const rows = api.valueRows({
		attribute_values: [{ attribute: "note", value_integer: 0, value_boolean: 0, ignored: "no" }],
	});
	assert.equal(rows[0].value_integer, 0);
	assert.equal(rows[0].value_boolean, 0);
	assert.equal(rows[0].ignored, undefined);
});

test("listing guidance asks for status without saving", () => {
	const frm = productForm();
	frm.doc = { name: "PIM-LIST-00001", editorial_state: "Approved" };
	const methods = [];
	let reviewArgs;
	api.attachListing(frm, {
		call(options) {
			methods.push(options.method);
			if (options.method.endsWith("read_review_guidance")) {
				reviewArgs = options.args;
				options.callback({ message: { lines: ["Reopen sends this approved record back to Enrichment."] } });
				return;
			}
			options.callback({
				message: {
					lines: [
						"This listing's own approval is current.",
						"Combined preparation is not allowed.",
					],
				},
			});
		},
	});
	assert.deepEqual(methods, [
		"cetech_pim.services.form_guidance.read_review_guidance",
		"cetech_pim.services.form_guidance.read_listing_status",
	]);
	const intro = frm.actions.find((item) => String(item).includes("Combined preparation"));
	assert.match(intro, /Reopen/);
	assert.match(intro, /Combined preparation is not allowed/);
	assert.equal(reviewArgs.record_kind, "listing");
	assert.equal(reviewArgs.name, "PIM-LIST-00001");
	assert.equal(reviewArgs.is_new, 0);
});

function lastIntro(frm) {
	const html = frm.actions.filter((item) => typeof item === "string" && item.includes("<p>"));
	return html[html.length - 1] || "";
}

function installTimers() {
	const queued = [];
	const prevTimeout = global.setTimeout;
	const prevClear = global.clearTimeout;
	global.setTimeout = (fn) => {
		queued.push(fn);
		return queued.length;
	};
	global.clearTimeout = () => {};
	return {
		flush() {
			const batch = queued.splice(0, queued.length);
			batch.forEach((fn) => fn());
		},
		restore() {
			global.setTimeout = prevTimeout;
			global.clearTimeout = prevClear;
		},
	};
}

test("guidance follows family selection, answers, and removal without writing", () => {
	const timers = installTimers();
	const calls = [];
	global.frappe.call = (options) => {
		calls.push(options);
	};
	try {
		assert.equal(typeof registered["PIM Product Model"].product_family, "function");
		assert.equal(registered["PIM Product Model"].attribute_values_add, undefined);
		assert.equal(registered["PIM Product Model"].attribute_values_remove, undefined);
		for (const fieldname of api.valueEventFields) {
			assert.equal(typeof registered["PIM Product Attribute Value"][fieldname], "function");
		}
		const frm = productForm();
		frm.doc.product_family = "";
		frm.doc.attribute_values = [];
		const before = JSON.stringify(frm.doc);
		registered["PIM Product Model"].product_family(frm);
		assert.match(lastIntro(frm), /Choose a product family/);
		frm.doc.product_family = "family_b";
		registered["PIM Product Model"].product_family(frm);
		assert.match(lastIntro(frm), /Checking specifications/);
		timers.flush();
		assert.equal(calls.length, 1);
		assert.equal(calls[0].args.product_family, "family_b");
		assert.deepEqual(JSON.parse(calls[0].args.value_rows), []);
		calls[0].callback({
			message: {
				missing: [{ attribute: "voltage", attribute_name: "Voltage", data_type: "Integer", enabled: 1 }],
			},
		});
		assert.equal(calls[1].args.record_kind, "product");
		assert.equal(calls[1].args.is_new, 0);
		assert.equal(Object.prototype.hasOwnProperty.call(calls[1].args, "name"), false);
		calls[1].callback({ message: { lines: ["Your actions in Draft: Begin Enrichment."] } });
		assert.match(lastIntro(frm), /Voltage/);
		assert.doesNotMatch(lastIntro(frm), /No required family specification is unanswered/);

		frm.doc.attribute_values = [{ attribute: "voltage", value_integer: 0, value_boolean: 0 }];
		registered["PIM Product Attribute Value"].value_integer(frm);
		registered["PIM Product Attribute Value"].value_boolean(frm);
		registered["PIM Product Attribute Value"].value_option(frm);
		timers.flush();
		const answered = calls.filter((call) => call.method.endsWith("read_specification_guidance")).at(-1);
		const sent = JSON.parse(answered.args.value_rows);
		assert.equal(sent.length, 1);
		assert.equal(sent[0].value_integer, 0);
		assert.equal(sent[0].value_boolean, 0);
		answered.callback({ message: { missing: [], reason: "There is no safe empty placeholder." } });
		calls.at(-1).callback({ message: { lines: ["Your actions in Draft: Begin Enrichment."] } });
		assert.match(lastIntro(frm), /No required family specification is unanswered/);
		assert.match(lastIntro(frm), /zero|placeholder|false|empty/i);

		const removedDoc = JSON.parse(JSON.stringify(frm.doc));
		frm.doc.attribute_values = [{ attribute: "colour", value_option: "red" }];
		registered["PIM Product Attribute Value"].attribute(frm);
		timers.flush();
		const changed = calls.filter((call) => call.method.endsWith("read_specification_guidance")).at(-1);
		const changedRows = JSON.parse(changed.args.value_rows);
		assert.equal(changedRows.length, 1);
		assert.equal(changedRows[0].attribute, "colour");
		assert.equal(changedRows[0].value_option, "red");
		assert.equal(Object.prototype.hasOwnProperty.call(changedRows[0], "value_integer"), false);
		assert.equal(Object.prototype.hasOwnProperty.call(changedRows[0], "value_boolean"), false);
		assert.equal(JSON.stringify(frm.doc.attribute_values), JSON.stringify([{ attribute: "colour", value_option: "red" }]));
		assert.notEqual(JSON.stringify(frm.doc), before);
		assert.equal(removedDoc.attribute_values[0].value_integer, 0);
	} finally {
		timers.restore();
		global.frappe.call = () => {
			throw new Error("unexpected call");
		};
	}
});

test("a delayed family response cannot replace the family now on the form", () => {
	const timers = installTimers();
	const calls = [];
	global.frappe.call = (options) => {
		calls.push(options);
	};
	try {
		const frm = productForm();
		frm.doc.product_family = "family_a";
		frm.doc.attribute_values = [{ attribute: "voltage", value_integer: 0 }];
		api.scheduleProduct(frm);
		timers.flush();
		const familyA = calls[0];
		frm.doc.product_family = "family_b";
		frm.doc.attribute_values = [];
		api.scheduleProduct(frm);
		familyA.callback({
			message: {
				missing: [{ attribute: "old", attribute_name: "Old family", data_type: "Text", enabled: 1 }],
			},
		});
		assert.doesNotMatch(lastIntro(frm), /Old family/);
		assert.match(lastIntro(frm), /Checking specifications/);
		timers.flush();
		const familyB = calls.filter((call) => call.args && call.args.product_family === "family_b").at(-1);
		familyB.callback({
			message: {
				missing: [{ attribute: "new", attribute_name: "New family", data_type: "Text", enabled: 1 }],
			},
		});
		calls.at(-1).callback({ message: { lines: ["Your actions in Draft: Begin Enrichment."] } });
		assert.match(lastIntro(frm), /New family/);
		familyA.callback({
			message: {
				missing: [{ attribute: "old", attribute_name: "Old family", data_type: "Text", enabled: 1 }],
			},
		});
		assert.match(lastIntro(frm), /New family/);
		assert.doesNotMatch(lastIntro(frm), /Old family/);
		assert.equal(frm.doc.product_family, "family_b");
		assert.deepEqual(frm.doc.attribute_values, []);
	} finally {
		timers.restore();
		global.frappe.call = () => {
			throw new Error("unexpected call");
		};
	}
});

test("clearing the family ignores a requirement list that arrives later", () => {
	const timers = installTimers();
	const calls = [];
	global.frappe.call = (options) => {
		calls.push(options);
	};
	try {
		const frm = productForm();
		frm.doc.product_family = "family_a";
		frm.doc.attribute_values = [{ attribute: "note", value_text: "kept" }];
		api.scheduleProduct(frm);
		timers.flush();
		const pending = calls[0];
		frm.doc.product_family = "";
		api.scheduleProduct(frm);
		assert.match(lastIntro(frm), /Choose a product family/);
		pending.callback({
			message: {
				missing: [{ attribute: "old", attribute_name: "Old family", data_type: "Text", enabled: 1 }],
			},
		});
		pending.error();
		assert.match(lastIntro(frm), /Choose a product family/);
		assert.doesNotMatch(lastIntro(frm), /Old family/);
		assert.doesNotMatch(lastIntro(frm), /No required family specification is unanswered/);
		const before = calls.length;
		timers.flush();
		assert.equal(calls.length, before);
		assert.equal(frm.doc.attribute_values[0].value_text, "kept");
	} finally {
		timers.restore();
		global.frappe.call = () => {
			throw new Error("unexpected call");
		};
	}
});

test("a failed or malformed specification response is not a complete specification", () => {
	const frm = productForm();
	frm.doc.attribute_values = [{ attribute: "voltage", value_integer: 0, value_boolean: 0 }];
	const original = JSON.parse(JSON.stringify(frm.doc));
	api.attachProduct(frm, {
		call(options) {
			options.error();
		},
	});
	assert.match(lastIntro(frm), /could not be loaded/);
	assert.doesNotMatch(lastIntro(frm), /No required family specification is unanswered/);
	assert.deepEqual(frm.doc, original);
	api.attachProduct(frm, {
		call(options) {
			options.callback({ message: { missing: "denied" } });
		},
	});
	assert.match(lastIntro(frm), /could not be loaded/);
	assert.doesNotMatch(lastIntro(frm), /No required family specification is unanswered/);
	assert.deepEqual(frm.doc, original);
	api.attachProduct(frm, {
		call(options) {
			options.callback({});
		},
	});
	assert.doesNotMatch(lastIntro(frm), /No required family specification is unanswered/);
	assert.deepEqual(frm.doc, original);
});

test("opening and rendering guidance does not save or change values", () => {
	const timers = installTimers();
	let specifications = 0;
	global.frappe.call = (options) => {
		if (options.method.endsWith("read_specification_guidance")) {
			specifications += 1;
			options.callback({ message: { missing: [] } });
			return;
		}
		options.callback({ message: { lines: ["Your actions in Draft: Begin Enrichment."] } });
	};
	try {
		const frm = productForm();
		frm.doc.attribute_values = [{ attribute: "voltage", value_integer: 0, value_boolean: 0 }];
		const before = JSON.stringify(frm.doc);
		registered["PIM Product Model"].refresh(frm);
		registered["PIM Product Model"].refresh(frm);
		timers.flush();
		assert.equal(specifications, 1);
		assert.equal(JSON.stringify(frm.doc), before);
		assert.match(lastIntro(frm), /No required family specification is unanswered/);
		assert.equal(frm.doc.attribute_values[0].value_integer, 0);
		assert.equal(frm.doc.attribute_values[0].value_boolean, 0);
	} finally {
		timers.restore();
		global.frappe.call = () => {
			throw new Error("unexpected call");
		};
	}
});

test("hooks keep the quality script and load guidance separately", () => {
	const hooks = fs.readFileSync(path.join(root, "hooks.py"), "utf8");
	// The product form loads this script first; the Google category and write-up scripts come after it.
	assert.match(hooks, /"PIM Product Model": \[?\s*"public\/js\/pim_product_quality\.js"/);
	// 0.18.1: a second script for every page fills a value line's Value column while it is typed.
	assert.match(hooks, /app_include_js = \[\s*"\/assets\/cetech_pim\/js\/pim_form_guidance\.js",/);
	assert.match(hooks, /"\/assets\/cetech_pim\/js\/pim_value_row\.js"/);
});

test("list indicators do not use one green Ready or Approved claim", () => {
	const listing = fs.readFileSync(
		path.join(root, "pim", "doctype", "pim_listing", "pim_listing_list.js"),
		"utf8"
	);
	const product = fs.readFileSync(
		path.join(root, "pim", "doctype", "pim_product_model", "pim_product_model_list.js"),
		"utf8"
	);
	assert.match(listing, /Listing approved/);
	assert.doesNotMatch(listing, /__\("Approved"\)/);
	assert.doesNotMatch(listing, /__\("Ready"\)/);
	assert.match(product, /Base catalogue ready/);
	assert.doesNotMatch(product, /__\("Ready"\)/);
});

test("an unreadable specification definition is not a complete assessment", () => {
	const frm = productForm();
	const original = JSON.parse(JSON.stringify(frm.doc));
	api.attachProduct(frm, {
		call(options) {
			if (options.method.endsWith("read_specification_guidance")) {
				options.callback({
					message: {
						missing: [],
						assessed: false,
						reason: "There is no safe empty placeholder.",
					},
				});
				return;
			}
			options.callback({ message: { lines: ["Your actions in Draft: Begin Enrichment."] } });
		},
	});
	const intro = lastIntro(frm);
	assert.match(intro, /could not be read/);
	assert.match(intro, /was assessed/);
	assert.doesNotMatch(intro, /No required family specification is unanswered/);
	assert.doesNotMatch(intro, /restricted/);
	assert.deepEqual(frm.doc, original);
});

function dispatchChild(eventName, frm) {
	const handler = registered["PIM Product Attribute Value"][eventName];
	if (typeof handler === "function") {
		handler(frm);
	}
}

function finishReview(calls) {
	calls.at(-1).callback({ message: { lines: ["Your actions in Draft: Begin Enrichment."] } });
}

test("child-table add and remove are registered on the attribute row", () => {
	const child = registered["PIM Product Attribute Value"];
	const parent = registered["PIM Product Model"];
	assert.equal(typeof child.attribute_values_add, "function");
	assert.equal(typeof child.attribute_values_remove, "function");
	assert.equal(parent.attribute_values_add, undefined);
	assert.equal(parent.attribute_values_remove, undefined);
	assert.equal(typeof parent.refresh, "function");
	assert.equal(typeof parent.product_family, "function");
});

test("child-table removal of the last answered row requests the empty specification", () => {
	const timers = installTimers();
	const calls = [];
	global.frappe.call = (options) => {
		calls.push(options);
	};
	try {
		const frm = productForm();
		frm.doc.product_family = "family_b";
		frm.doc.attribute_values = [{ attribute: "voltage", value_integer: 0, value_boolean: 0 }];
		api.scheduleProduct(frm);
		timers.flush();
		const answered = calls.at(-1);
		const sent = JSON.parse(answered.args.value_rows);
		assert.equal(sent.length, 1);
		assert.equal(sent[0].value_integer, 0);
		assert.equal(sent[0].value_boolean, 0);
		answered.callback({ message: { missing: [], assessed: true } });
		finishReview(calls);
		assert.match(lastIntro(frm), /No required family specification is unanswered/);

		const beforeRemove = calls.length;
		frm.doc.attribute_values = [];
		dispatchChild("attribute_values_remove", frm);
		assert.match(lastIntro(frm), /Checking specifications/);
		assert.doesNotMatch(lastIntro(frm), /No required family specification is unanswered/);
		timers.flush();
		assert.equal(calls.length, beforeRemove + 1);
		const removed = calls.at(-1);
		assert.equal(removed.args.product_family, "family_b");
		assert.deepEqual(JSON.parse(removed.args.value_rows), []);
		removed.callback({
			message: {
				missing: [{ attribute: "voltage", attribute_name: "Voltage", data_type: "Integer", enabled: 1 }],
				assessed: true,
			},
		});
		finishReview(calls);
		assert.match(lastIntro(frm), /Voltage/);
		assert.doesNotMatch(lastIntro(frm), /No required family specification is unanswered/);
		assert.deepEqual(frm.doc.attribute_values, []);
	} finally {
		timers.restore();
		global.frappe.call = () => {
			throw new Error("unexpected call");
		};
	}
});

test("child-table add schedules the current row without writing product facts", () => {
	const timers = installTimers();
	const calls = [];
	global.frappe.call = (options) => {
		calls.push(options);
	};
	try {
		const frm = productForm();
		frm.doc.product_family = "family_b";
		frm.doc.attribute_values = [];
		api.scheduleProduct(frm);
		timers.flush();
		calls.at(-1).callback({ message: { missing: [], assessed: true } });
		finishReview(calls);
		assert.match(lastIntro(frm), /No required family specification is unanswered/);

		frm.doc.attribute_values = [{}];
		const snapshot = JSON.stringify(frm.doc);
		const beforeAdd = calls.length;
		dispatchChild("attribute_values_add", frm);
		assert.match(lastIntro(frm), /Checking specifications/);
		assert.equal(JSON.stringify(frm.doc), snapshot);
		timers.flush();
		assert.equal(calls.length, beforeAdd + 1);
		const added = JSON.parse(calls.at(-1).args.value_rows);
		assert.equal(added.length, 1);
		assert.equal(added[0].attribute, undefined);
		assert.equal(JSON.stringify(frm.doc), snapshot);
	} finally {
		timers.restore();
		global.frappe.call = () => {
			throw new Error("unexpected call");
		};
	}
});

test("child-table removal ignores a response started before the row was removed", () => {
	const timers = installTimers();
	const calls = [];
	global.frappe.call = (options) => {
		calls.push(options);
	};
	try {
		const frm = productForm();
		frm.doc.product_family = "family_b";
		frm.doc.attribute_values = [{ attribute: "voltage", value_integer: 0, value_boolean: 0 }];
		api.scheduleProduct(frm);
		timers.flush();
		const pending = calls.at(-1);
		frm.doc.attribute_values = [];
		dispatchChild("attribute_values_remove", frm);
		const beforeLate = calls.length;
		pending.callback({ message: { missing: [], assessed: true } });
		if (calls.length > beforeLate) {
			finishReview(calls);
		}
		assert.doesNotMatch(lastIntro(frm), /No required family specification is unanswered/);
		assert.match(lastIntro(frm), /Checking specifications/);
		timers.flush();
		const current = calls.filter((call) => call.method.endsWith("read_specification_guidance")).at(-1);
		assert.notEqual(current, pending);
		assert.deepEqual(JSON.parse(current.args.value_rows), []);
		current.callback({
			message: {
				missing: [{ attribute: "voltage", attribute_name: "Voltage", data_type: "Integer", enabled: 1 }],
				assessed: true,
			},
		});
		finishReview(calls);
		assert.match(lastIntro(frm), /Voltage/);
		assert.doesNotMatch(lastIntro(frm), /No required family specification is unanswered/);
		assert.deepEqual(frm.doc.attribute_values, []);
	} finally {
		timers.restore();
		global.frappe.call = () => {
			throw new Error("unexpected call");
		};
	}
});

test("a family with no attributes says so instead of claiming nothing is unanswered", () => {
	const empty = api.renderMissing({ missing: [], assessed: true, family_attributes: 0 });
	assert.match(empty, /This product family has no attributes yet/);
	assert.match(empty, /Ask a PIM Manager/);
	assert.doesNotMatch(empty, /No required family specification is unanswered/);

	const optionalOnly = api.renderMissing({ missing: [], assessed: true, family_attributes: 2 });
	assert.match(optionalOnly, /No required family specification is unanswered/);
	assert.doesNotMatch(optionalOnly, /has no attributes yet/);

	// An older server response without the count keeps the earlier sentence.
	const legacy = api.renderMissing({ missing: [], assessed: true });
	assert.match(legacy, /No required family specification is unanswered/);
});

function listingIndicator(doc) {
	const settings = {};
	const source = fs.readFileSync(
		path.join(root, "pim", "doctype", "pim_listing", "pim_listing_list.js"),
		"utf8"
	);
	const cint = (value) => parseInt(value, 10) || 0;
	new Function("frappe", "cint", "__", source)({ listview_settings: settings }, cint, (text) => text);
	assert.ok(settings["PIM Listing"].add_fields.includes("product_approval_current"));
	return settings["PIM Listing"].get_indicator(doc);
}

test("an approved listing whose product needs approval again is not shown green", () => {
	const stale = listingIndicator({
		editorial_state: "Approved",
		approval_current: 1,
		product_approval_current: 0,
		listing_readiness: "Ready",
	});
	assert.equal(stale[0], "Product approval stale");
	assert.equal(stale[1], "orange");
	assert.equal(stale[2], "approval_current,=,1|product_approval_current,=,0");

	const current = listingIndicator({
		editorial_state: "Approved",
		approval_current: 1,
		product_approval_current: 1,
		listing_readiness: "Ready",
	});
	assert.deepEqual(current.slice(0, 2), ["Listing approved", "green"]);

	// The listing's own stale approval is still reported first, in its own words.
	const own = listingIndicator({
		editorial_state: "Approved",
		approval_current: 0,
		product_approval_current: 0,
		listing_readiness: "Ready",
	});
	assert.equal(own[0], "Approved, then changed");
	assert.equal(own[2], "editorial_state,=,Approved|approval_current,=,0");

	// A listing that is not approved yet says nothing about the product's approval.
	const draft = listingIndicator({
		editorial_state: "Draft",
		approval_current: 0,
		product_approval_current: 0,
		listing_readiness: "Ready",
	});
	assert.equal(draft[0], "Listing checks passed");
});

test("the listing form names a stale product approval as the reason preparation is blocked", () => {
	const facts = {
		listing_readiness: "Ready",
		listing_approval_current: true,
		product_approval_current: false,
		product_unreadable: false,
		eligible: false,
	};
	assert.equal(api.productApprovalStale(facts), true);
	const frm = productForm();
	frm.doc = { name: "PIM-LIST-00009", editorial_state: "Approved" };
	api.paintListing(frm, { lines: [] }, { facts: facts, lines: ["The product approval is missing or stale."] });
	assert.match(lastIntro(frm), /Product approval stale: the product changed after it was approved/);
	assert.match(lastIntro(frm), /until the product is approved again/);

	// Not claimed when the product cannot be read, when the listing is not approved, or when all is well.
	assert.equal(api.productApprovalStale(Object.assign({}, facts, { product_unreadable: true })), false);
	assert.equal(api.productApprovalStale(Object.assign({}, facts, { listing_approval_current: false })), false);
	assert.equal(api.productApprovalStale(Object.assign({}, facts, { product_approval_current: true })), false);
	assert.equal(api.productApprovalStale(null), false);
	const other = productForm();
	other.doc = { name: "PIM-LIST-00010", editorial_state: "Draft" };
	api.paintListing(other, { lines: [] }, {
		facts: Object.assign({}, facts, { listing_approval_current: false }),
		lines: ["This listing does not have a current approval."],
	});
	assert.doesNotMatch(lastIntro(other), /Product approval stale/);
	assert.match(lastIntro(other), /Local catalogue snapshot preparation is blocked\./);
});

test("the product form says which values are entered on each SKU instead", () => {
	const html = api.renderMissing({
		missing: [],
		assessed: true,
		family_attributes: 1,
		variant_dimensions: ["Volume", "Colour"],
	});
	assert.match(html, /differ from item to item, so they are entered on each SKU and not here: Volume, Colour\./);
	const none = api.renderMissing({ missing: [], assessed: true, family_attributes: 1, variant_dimensions: [] });
	assert.doesNotMatch(none, /entered on each SKU/);
});

function savedForm() {
	return { doc: { editorial_state: "Approved" }, is_new() { return false; }, is_dirty() { return false; } };
}

test("Reopen on an approved record is not presented as the next step", () => {
	const html = api.renderReview({ state: "Approved", actions: ["Reopen"], approval_current: true, lines: [] }, savedForm());
	assert.match(html, /This record is approved\. Nothing more is needed here\./);
	assert.match(html, /Only if it has to be changed: Actions → Reopen sends it back to Enrichment/);
	assert.doesNotMatch(html, /Next step:/);
	// Any other single action is still the next step.
	const approve = api.renderReview({ state: "Reviewed", actions: ["Approve", "Request Changes"], lines: [] }, savedForm());
	assert.match(approve, /Next step: Actions → Approve \/ Request Changes\./);
	// Someone who cannot reopen is not told to.
	const editor = api.renderReview({ state: "Approved", actions: [], approval_current: true, lines: [] }, savedForm());
	assert.doesNotMatch(editor, /Reopen/);
});

test("an approved record changed afterwards does not say nothing more is needed", () => {
	const changed = "This product was approved, then changed. A PIM Manager reopens it with Actions → Reopen, so that it is reviewed and approved again.";
	// The Manager, who can reopen it, and an Editor, who cannot, read the same: it names who reopens it.
	[["Reopen"], []].forEach(function (actions) {
		const html = api.renderReview({ state: "Approved", actions: actions, approval_current: false, lines: [] }, savedForm());
		assert.ok(html.includes("<p>" + changed + "</p>"), html);
		assert.doesNotMatch(html, /Nothing more is needed|Nothing is needed from you/);
		assert.doesNotMatch(html, /stored approval|[Ss]tale/);
	});
	const listing = savedForm();
	listing.doc.doctype = "PIM Listing";
	assert.match(
		api.renderReview({ state: "Approved", actions: ["Reopen"], approval_current: false, lines: [] }, listing),
		/This listing was approved, then changed\. A PIM Manager reopens it with Actions → Reopen, so that it is reviewed and approved again\./
	);
	// Unsaved edits still come first.
	const dirty = savedForm();
	dirty.is_dirty = function () { return true; };
	const unsaved = api.renderReview({ state: "Approved", actions: ["Reopen"], approval_current: false, lines: [] }, dirty);
	assert.match(unsaved, /Save your changes/);
	assert.doesNotMatch(unsaved, /approved, then changed/);
});

test("the product list shows an approved product changed afterwards as Approved, then changed", () => {
	const settings = {};
	const source = fs.readFileSync(
		path.join(root, "pim", "doctype", "pim_product_model", "pim_product_model_list.js"),
		"utf8"
	);
	const cint = (value) => parseInt(value, 10) || 0;
	new Function("frappe", "cint", "__", source)({ listview_settings: settings }, cint, (text) => text);
	const changed = settings["PIM Product Model"].get_indicator({ editorial_state: "Approved", approval_current: 0 });
	assert.deepEqual(changed, ["Approved, then changed", "orange", "editorial_state,=,Approved|approval_current,=,0"]);
	const current = settings["PIM Product Model"].get_indicator({ editorial_state: "Approved", approval_current: 1 });
	assert.deepEqual(current.slice(0, 2), ["Approved", "green"]);
});

test("the person who sent a record for review is told someone else has to pass it", () => {
	const review = api.renderReview(
		{ state: "Ready for Review", actions: ["Request Changes"], own_submission: true, lines: [] },
		savedForm()
	);
	assert.match(review, /You sent this for review yourself, so another PIM Reviewer has to review it\./);
	assert.match(review, /You can still use: Actions → Request Changes\./);
	assert.doesNotMatch(review, /Next step:/);
	const approve = api.renderReview({ state: "Reviewed", actions: [], own_submission: true, lines: [] }, savedForm());
	assert.match(approve, /You sent this for review yourself, so another PIM Manager has to approve it\./);
	assert.doesNotMatch(approve, /You can still use/);
	// Unsaved edits come first, as before.
	const dirty = savedForm();
	dirty.is_dirty = function () { return true; };
	assert.match(api.renderReview({ state: "Reviewed", actions: [], own_submission: true, lines: [] }, dirty), /Save your changes/);
});

test("a measurement's unit box asks the server for the units of its attribute", () => {
	const frm = productForm();
	const queries = {};
	frm.set_query = function (field, table, fn) {
		queries[field] = fn;
	};
	global.locals = { "PIM Product Attribute Value": { row1: { attribute: "torque" }, row2: {} } };
	api.attachProduct(frm, {
		call(options) {
			options.callback({ message: { lines: [] } });
		},
	});
	assert.equal(api.unitQuery, "cetech_pim.services.attributes.unit_query");
	assert.deepEqual(queries.measurement_uom(frm.doc, "PIM Product Attribute Value", "row1"), {
		query: "cetech_pim.services.attributes.unit_query",
		filters: { attribute: "torque" },
	});
	// A row with no attribute chosen yet asks for every unit.
	assert.deepEqual(queries.measurement_uom(frm.doc, "PIM Product Attribute Value", "row2").filters, { attribute: "" });
	delete global.locals;
});

test("ticked rows in different stages are named, rows in one stage are not", () => {
	assert.deepEqual(api.mixedStages([{ editorial_state: "Reviewed" }, { editorial_state: "Reviewed" }]), []);
	assert.deepEqual(api.mixedStages([]), []);
	assert.deepEqual(
		api.mixedStages([{ editorial_state: "Draft" }, { editorial_state: "Reviewed" }, { editorial_state: "Draft" }]),
		["Draft", "Reviewed"]
	);
	assert.equal(api.mixedSelectionMessage([{ editorial_state: "Reviewed" }]), "");
	assert.equal(
		api.mixedSelectionMessage([{ editorial_state: "Draft" }, { editorial_state: "Reviewed" }]),
		"The ticked rows are in different stages: Draft, Reviewed. The review steps (Submit for Review, Mark Reviewed, Approve) work only on rows of one stage."
	);
	// Other actions, such as Prepare catalogue snapshots, work on rows of any stage: nobody is told to untick.
	assert.doesNotMatch(
		api.mixedSelectionMessage([{ editorial_state: "Draft" }, { editorial_state: "Approved" }]),
		/[Uu]ntick|Tick rows of one stage/
	);
});

test("the list says so once when a mixed selection is ticked, and again only when it changes", () => {
	const alerts = [];
	let handler = null;
	let checked = [];
	const listview = {
		$result: { on(event, selector, fn) { handler = fn; } },
		get_checked_items() { return checked; },
	};
	const before = global.frappe.show_alert;
	global.frappe.show_alert = function (options) { alerts.push(options.message); };
	api.watchSelection(listview);
	checked = [{ editorial_state: "Draft" }];
	handler();
	assert.equal(alerts.length, 0);
	checked = [{ editorial_state: "Draft" }, { editorial_state: "Approved" }];
	handler();
	handler();
	assert.equal(alerts.length, 1);
	assert.match(alerts[0], /different stages: Draft, Approved/);
	checked = [{ editorial_state: "Approved" }];
	handler();
	checked = [{ editorial_state: "Approved" }, { editorial_state: "Reviewed" }];
	handler();
	assert.equal(alerts.length, 2);
	global.frappe.show_alert = before;
	// A list without the pieces this needs is left alone.
	api.watchSelection(null);
	api.watchSelection({});
});

test("both review lists load the mixed-selection notice", () => {
	for (const file of ["pim/doctype/pim_listing/pim_listing_list.js", "pim/doctype/pim_product_model/pim_product_model_list.js"]) {
		const source = fs.readFileSync(path.join(root, file), "utf8");
		assert.match(source, /onload\(listview\)/);
		assert.match(source, /pimFormGuidance\.watchSelection\(listview\)/);
		assert.match(source, /pimFormGuidance\.guardStepMenu\(listview\)/);
	}
});

function fakeStep(visible) {
	function node(start) {
		const element = { style: { display: start ? "" : "none" } };
		return {
			0: element,
			toggle(value) { element.style.display = value ? "" : "none"; },
			get shown() { return element.style.display !== "none"; },
		};
	}
	const link = node(visible);
	link.row = node(visible);
	link.closest = function () { return link.row; };
	return link;
}

function fakeList(steps, checked) {
	const handlers = {};
	const listview = {
		asked: 0,
		handlers: handlers,
		workflow_action_items: steps,
		$result: { on(event, selector, fn) { handlers.change = fn; } },
		page: {
			actions_btn_group: {
				find() { return { on(event, fn) { handlers["button." + event] = fn; } }; },
			},
		},
		get_checked_items() { return checked.rows; },
		// Frappe's own step: it shows what the server allowed. Here the server allows one.
		toggle_workflow_actions() {
			listview.asked += 1;
			steps["Submit for Review"].toggle(true);
			steps["Submit for Review"].row.toggle(true);
		},
	};
	return listview;
}

test("a list's steps are hidden from the start and whenever the ticks change", () => {
	const steps = { "Submit for Review": fakeStep(true), Approve: fakeStep(true), Reopen: fakeStep(true) };
	const checked = { rows: [] };
	const listview = fakeList(steps, checked);
	api.guardStepMenu(listview);
	for (const step of Object.values(steps)) {
		assert.equal(step.shown, false);
		assert.equal(step.row.shown, false);
	}
	// Frappe's answer puts the allowed step back; the next change of ticks hides it again.
	listview.toggle_workflow_actions();
	assert.equal(api.anyStepShown(listview), true);
	checked.rows = [{ name: "A" }];
	listview.handlers.change();
	assert.equal(api.anyStepShown(listview), false);
	assert.equal(listview.asked, 1, "ticking leaves the asking to Frappe");
});

test("opening the menu asks the server again only when no step is on show and rows are ticked", () => {
	const steps = { "Submit for Review": fakeStep(true), Approve: fakeStep(true) };
	const checked = { rows: [] };
	const listview = fakeList(steps, checked);
	api.guardStepMenu(listview);
	// Nothing ticked: nothing to ask about.
	listview.handlers["button.click"]();
	assert.equal(listview.asked, 0);
	// Rows ticked and no step on show: the answer may be missing, so it is fetched.
	checked.rows = [{ name: "A" }];
	listview.handlers["button.click"]();
	assert.equal(listview.asked, 1);
	assert.equal(steps["Submit for Review"].shown, true);
	assert.equal(steps.Approve.shown, false);
	// A step is on show: the answer is there, and the menu is left as it is.
	listview.handlers["button.click"]();
	assert.equal(listview.asked, 1);
});

test("a step is on show only when both its link and its row are", () => {
	const step = fakeStep(true);
	const listview = { workflow_action_items: { Approve: step } };
	assert.equal(api.anyStepShown(listview), true);
	step.row.toggle(false);
	assert.equal(api.anyStepShown(listview), false);
	assert.equal(api.anyStepShown({}), false);
});

test("a list without the pieces the step guard needs is left alone", () => {
	api.guardStepMenu(null);
	api.guardStepMenu({});
	api.guardStepMenu({ $result: {}, page: {} });
	api.guardStepMenu({ page: { actions_btn_group: { find() { return null; } } } });
	api.hideSteps(null);
	api.hideSteps({ workflow_action_items: { Approve: null, Reopen: {} } });
});
