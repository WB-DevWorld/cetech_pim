// General details are done, the company SKUs on a version and "Can the till sell it?" (D73): what the
// simple page draws, and which versions the press would save.

const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("fs");
const path = require("path");

const page = require("./support/pim_home_page.js");

const colour = { attribute: "colour", label: "Colour", required: 1, has_box: true, kind: "Select", options: [{ value: "r", label: "Red" }, { value: "b", label: "Blue" }] };
const hammer = { sku: "SKU-1", code: "PIM-000101", label: "", item: "HAMMER-1", item_name: "Claw hammer", made_here: 0, sold_as: [{ offer: "o1", label: "1 piece" }] };

function general(changes) {
	return Object.assign({ done: null, can_press: true, owner_needed: false, owner: "Owner Ltd", company_skus: {}, can_add_company: false, companies: [], without_code: 0 }, changes || {});
}

function product(changes) {
	return Object.assign(
		{
			name: "p1",
			product_name: "Hammer",
			stage: { key: "draft", label: "Draft", tone: "gray" },
			text: { title: "Hammer", short_description: "", long_description: "", long_html: "", formatted: false },
			details: [],
			pictures: [],
			documents: [],
			versions: [],
			differs_by: [],
			places: [],
			left: [],
			later: [],
			given_to: [],
			can_edit: true,
			can_send: true,
			can_add_items: true,
			makes_items: false,
			general: general(),
		},
		changes || {}
	);
}

function view(changes, more) {
	return Object.assign({ name: "product", id: "p1", product: product(changes), chosen: {}, items: {}, sold_as: "1 piece", open: null, prices: null }, more || {});
}

const done = { by: "Ama Editor", on: "26 Dec 2026, 09:40" };

// ---- which versions the press saves

test("nothing is waiting where the PIM makes no stock item and none is chosen", () => {
	assert.deepEqual(page.pendingVersions(view()), []);
});

test("the stock item chosen for a product without choices is what the press saves", () => {
	const seen = view({}, { items: { "": { value: "HAMMER-1", label: "Claw hammer" } } });
	assert.deepEqual(page.pendingVersions(seen), [{ values: {}, label: "", erp_item: "HAMMER-1", barcode: "" }]);
});

test("where the PIM makes stock items, a version without one is waiting too", () => {
	assert.deepEqual(page.pendingVersions(view({ makes_items: true })), [{ values: {}, label: "", erp_item: "", barcode: "" }]);
});

test("ticked choices wait as versions, and a missing choice or a closed form means none", () => {
	const paint = { differs_by: [colour], makes_items: true };
	assert.deepEqual(page.pendingVersions(view(paint)), []);
	const ticked = view(paint, { chosen: { colour: colour.options } });
	assert.deepEqual(page.pendingVersions(ticked).map((row) => row.label), ["Red", "Blue"]);
	assert.deepEqual(page.pendingVersions(ticked)[0].values, { colour: "r" });
	// The product has versions and "Add another version" is not open: the form is not on the page.
	const closed = view(Object.assign({ versions: [Object.assign({}, hammer, { label: "Red" })] }, paint), { chosen: { colour: colour.options } });
	assert.deepEqual(page.pendingVersions(closed), []);
	closed.adding = true;
	assert.deepEqual(page.pendingVersions(closed).map((row) => row.label), ["Blue"]);
	// Someone who may not add versions has nothing waiting.
	assert.deepEqual(page.pendingVersions(view(Object.assign({ can_add_items: false }, paint), { chosen: { colour: colour.options } })), []);
});

test("the press and the versions' own button send the same rows", () => {
	const seen = view({ differs_by: [colour], makes_items: true }, { chosen: { colour: colour.options }, items: { Red: { value: "PAINT-RED", label: "Red paint" } } });
	assert.deepEqual(page.pendingVersions(seen), page.versionRows(seen));
	assert.deepEqual(page.versionRows(seen).map((row) => row.erp_item), ["PAINT-RED", ""]);
	const acts = fs.readFileSync(path.join(page.files.folder, "pim_home_versions_acts.js"), "utf8");
	assert.match(acts, /versions: JSON\.stringify\(versionRows\(view\)\)/);
});

// ---- the section

test("a page without the general details, or someone who may not press, sees no section", () => {
	const old = view();
	delete old.product.general;
	assert.equal(page.generalHtml(old), "");
	assert.equal(page.generalHtml(view({ general: general({ can_press: false }) })), "");
	assert.match(page.productHtml(view()), /data-act="details-done">General details are done</);
	assert.doesNotMatch(page.productHtml(view({ general: general({ can_press: false }) })), /pim-general/);
});

test("before the press: the button, whose goods they are, and what the press also saves", () => {
	const html = page.generalHtml(view());
	assert.match(html, /<h2>General details<\/h2>/);
	assert.match(html, /The goods belong to Owner Ltd\. It gets the first company SKU\./);
	assert.match(html, /data-act="details-done">General details are done</);
	assert.doesNotMatch(html, /data-act="owner"|data-till|pim-note/);
	const chosen = page.generalHtml(view({}, { items: { "": { value: "HAMMER-1", label: "Claw hammer" } } }));
	assert.match(chosen, /The press also saves the stock item you have chosen\./);
	assert.match(page.generalHtml(view({ makes_items: true })), /also has the PIM make its stock item in ERPNext/);
	const paint = view({ differs_by: [colour], makes_items: true }, { chosen: { colour: colour.options }, items: { Red: { value: "PAINT-RED", label: "Red paint" } } });
	assert.match(page.generalHtml(paint), /The press also saves the 2 versions you have put in\. The PIM makes 1 new stock item in ERPNext for them\./);
});

test("the business that owns the goods is chosen from the companies, and their names are only text", () => {
	const html = page.generalHtml(view({ general: general({ owner_needed: true, owner: "", companies: ["Owner Ltd", 'Bad "<img src=x>" Ltd'] }) }));
	assert.match(html, /Which business owns the goods\?/);
	assert.match(html, /data-act="owner" data-value="Owner Ltd">Owner Ltd</);
	assert.doesNotMatch(html, /<img src=x>/);
	assert.match(html, /data-value="Bad &quot;&lt;img src=x&gt;&quot; Ltd"/);
	assert.match(page.generalHtml(view({ general: general({ owner_needed: true, owner: "", companies: [] }) })), /No company is set up in ERPNext yet/);
});

test("what was still needed is listed with the part it is filled in on", () => {
	const left = [
		{ part: "basics", text: "Choose a category" },
		{ part: "versions", text: "Choose its stock item" },
		{ part: "general", text: "Choose the business that owns the goods" },
	];
	const html = page.generalHtml(view({ general: general({ owner_needed: true, companies: ["Owner Ltd"] }) }, { general_left: left }));
	assert.match(html, /role="alert"><strong>Not done yet\. When you pressed, this was still needed:/);
	assert.match(html, /data-act="open" data-part="basics">Choose a category<\/button> <span class="pim-muted">under Category and brand</);
	assert.match(html, /data-part="versions">Choose its stock item<\/button> <span class="pim-muted">under Stock item</);
	assert.match(html, /<li>Choose the business that owns the goods, just above<\/li>/);
	// The button stays: the person fills in and presses again.
	assert.match(html, /data-act="details-done"/);
	const approved = page.generalHtml(view({ general: general() }, { general_left: [left[2]] }));
	assert.match(approved, /Choose the business that owns the goods, on the full form/);
});

test("after the press: who and when, what it did, and the till's box", () => {
	const seen = view({ versions: [hammer], general: general({ done }) }, { general_said: ["The general details are marked as done.", "Owner Ltd sells it under the company SKU PIM-000102."] });
	const html = page.generalHtml(seen);
	assert.match(html, /<span class="pim-pill pim-green">Done<\/span> <span class="pim-muted">Ama Editor, 26 Dec 2026, 09:40</);
	assert.match(html, /role="status"><li>The general details are marked as done\.<\/li><li>Owner Ltd sells it under the company SKU PIM-000102\.</);
	assert.match(html, /<div data-till><\/div>/);
	assert.doesNotMatch(html, /data-act="details-done"/);
	// Everyone who may open the product reads that it is done; only who may press is offered the button.
	const later = { versions: [hammer], general: general({ done, without_code: 2 }) };
	assert.match(page.generalHtml(view(later)), /2 versions have no company SKU yet\.<\/p><button class="pim-btn small" data-act="details-done">Give the missing company SKUs</);
	later.general = general({ done, without_code: 0, can_press: false });
	const reader = page.productHtml(view(Object.assign({ can_edit: false }, later)));
	assert.match(reader, /pim-general/);
	assert.doesNotMatch(reader, /data-act="details-done"/);
	assert.match(page.generalHtml(view({ versions: [hammer], general: general({ done, without_code: 1 }) })), /1 version has no company SKU yet\./);
});

// ---- the company SKUs on a version

test("a version shows the company SKU of each company that sells it, read only", () => {
	const skus = { "SKU-1": [{ company: "Owner Ltd", code: "PIM-000102", owner: true }, { company: "Shop <b>Ltd</b>", code: "PIM-000140", owner: false }] };
	const html = page.versionsHtml(view({ versions: [hammer], general: general({ done, company_skus: skus }) }));
	assert.match(html, /HAMMER-1 · PIM-000101<\/span><span class="pim-muted pim-company-skus">Company SKU: PIM-000102 for Owner Ltd · PIM-000140 for Shop &lt;b&gt;Ltd&lt;\/b&gt;</);
	assert.doesNotMatch(html, /data-act="add-company"|<input[^>]*PIM-000102/);
	// Whoever only reads the product sees the codes too, and no button.
	const reader = page.versionsHtml(view({ versions: [hammer], can_add_items: false, general: general({ done, can_press: false, company_skus: skus }) }));
	assert.match(reader, /Company SKU: PIM-000102 for Owner Ltd/);
	assert.doesNotMatch(reader, /data-act=/);
	assert.doesNotMatch(page.versionsHtml(view({ versions: [hammer] })), /Company SKU/);
});

test("a PIM Manager is offered Add a company that sells this, also on a product that is no longer a draft", () => {
	const may = general({ done, can_add_company: true, companies: ["Owner Ltd", "Shop Ltd"] });
	const open = page.versionsHtml(view({ versions: [hammer], general: may }));
	assert.match(open, /data-act="remove-version"[^>]*>Remove<\/button><button class="pim-btn small" data-act="add-company" data-sku="SKU-1" data-label="Claw hammer">Add a company that sells this</);
	const approved = page.versionsHtml(view({ versions: [hammer], can_add_items: false, general: may }));
	assert.match(approved, /<span class="pim-version-acts"><button class="pim-btn small" data-act="add-company"/);
	assert.doesNotMatch(approved, /remove-version|change-item/);
});

// ---- can the till sell it?

const tillRow = {
	sku: "SKU-1",
	label: "Claw hammer",
	code: "PIM-000101",
	answer: false,
	missing: [
		{ key: "price", text: "No selling price on the price list of a till of Owner Ltd.", who: "Whoever looks after prices sets it in ERPNext. The PIM makes no price by itself." },
		{ key: "stock", text: "No stock at a till of Owner Ltd.", who: "Whoever receives the goods books them in, in ERPNext. The PIM never changes stock." },
	],
	tills: [{ till: "a till of Owner Ltd", company: "Owner Ltd", price: false, stock: false, can: false, price_list: "", warehouse: "" }],
};

test("the till's answer is yes or not yet for each version, with what is missing and who does it", () => {
	const html = page.tillHtml(view({}, { till: { rows: [tillRow], none: null, names: false } }));
	assert.match(html, /<h3>Can the till sell it\?<\/h3>/);
	assert.match(html, /<strong>Claw hammer<\/strong><span class="pim-muted">PIM-000101<\/span><\/span><span class="pim-pill pim-orange">Not yet</);
	assert.match(html, /<li>No stock at a till of Owner Ltd\. <span class="pim-muted">Whoever receives the goods books them in, in ERPNext\./);
	assert.match(html, /The PIM sets no price and books no stock by itself\./);
	assert.match(html, /data-act="ask-till">Look again</);
	const yes = Object.assign({}, tillRow, { answer: true, missing: [], tills: [Object.assign({}, tillRow.tills[0], { price: true, stock: true, can: true })] });
	const sold = page.tillHtml(view({}, { till: { rows: [yes], none: null, names: false } }));
	assert.match(sold, /PIM-000101 · at a till of Owner Ltd<\/span><\/span><span class="pim-pill pim-green">Yes</);
	assert.doesNotMatch(sold, /pim-till-missing/);
});

test("the till's box is empty until it has been read, and says why when there is no stock item", () => {
	assert.equal(page.tillHtml(view()), "");
	const none = { key: "no_item", text: "No stock item yet.", who: "Add it on this page, under Stock item: the PIM makes the stock item." };
	const html = page.tillHtml(view({}, { till: { rows: [], none, names: false } }));
	assert.match(html, /Not yet<\/span> No stock item yet\.<\/p><p class="pim-help">Add it on this page, under Stock item/);
});

test("what ERPNext's names hold is only ever text on the page", () => {
	const bad = Object.assign({}, tillRow, { label: "<img src=x>", missing: [{ key: "till", text: "No till for <script>x</script>.", who: "<b>who</b>" }] });
	const html = page.tillHtml(view({}, { till: { rows: [bad], none: null, names: true } }));
	assert.doesNotMatch(html, /<img src=x>|<script>|<b>who/);
});

test("the page has its two files, and they call only what the server offers for it", () => {
	const acts = fs.readFileSync(path.join(page.files.folder, "pim_home_codes_acts.js"), "utf8");
	const called = [...acts.matchAll(/call\((DETAILS|TILL|COMPANY_SKUS) \+ "(\w+)"/g)].map((match) => match[1] + "." + match[2]);
	assert.deepEqual(called.sort(), ["COMPANY_SKUS.add_company", "DETAILS.press", "DETAILS.still_needed", "TILL.read"]);
	// What is missing is asked for first; the press itself comes after it.
	assert.ok(acts.indexOf('DETAILS + "still_needed"') < acts.indexOf('DETAILS + "press"'));
});

// ---- the same product twice

const twin = { product: "PIM-PM-00007", item: "", label: "Claw Hammer 16oz", why: "Same name", code: "PIM-000123", kind: "Hand tools" };

test("a twin is shown with Open it, and the product is made only after the person says it is different", () => {
	const html = page.twinsHtml([twin]);
	assert.match(html, /role="alert"><strong>The PIM may have this product already\.</);
	assert.match(html, /<strong>This looks like PIM-000123, Claw Hammer 16oz\.<\/strong><span class="pim-muted">Same name · Hand tools</);
	assert.match(html, /data-go="product" data-name="PIM-PM-00007">Open it</);
	assert.match(html, /Open it, or say that yours is a different product\.<\/p><button type="button" class="pim-btn" data-act="different">Mine is a different product</);
	// A product without a version yet has no PIM code to name it by.
	assert.match(page.twinsHtml([Object.assign({}, twin, { code: "" })]), /<strong>This looks like Claw Hammer 16oz\.</);
	// A stock item the PIM does not have is brought in, not typed again.
	const item = page.twinsHtml([{ product: "", item: "HAMMER-1", label: "Claw hammer", why: "Same barcode", code: "", kind: "" }]);
	assert.match(item, /This looks like the stock item HAMMER-1, Claw hammer, which ERPNext has\./);
	assert.match(item, /data-go="items">Bring it in</);
	assert.doesNotMatch(page.twinsHtml([Object.assign({}, twin, { label: "<img src=x>" })]), /<img src=x>/);
});

test("with no twin the Add form is what it was, and it keeps the twins it was told of", () => {
	const add = { name: "add", files: [], family: "", family_label: "", families: [{ value: "tool", label: "Tool" }] };
	assert.equal(page.twinsHtml([]), "");
	assert.equal(page.twinsHtml(undefined), "");
	assert.match(page.addHtml(add), /<div data-twins><\/div><div class="pim-error"/);
	assert.match(page.addHtml(Object.assign({ twins: [twin] }, add)), /<div data-twins><div class="pim-note" role="alert">/);
	const acts = fs.readFileSync(path.join(page.files.folder, "pim_home_add_acts.js"), "utf8");
	// "It is different" is sent for the name it was said of, and for no other.
	assert.match(acts, /different: view\.different === name \? 1 : 0/);
	assert.match(acts, /view\.different = form\.elements\.product_name\.value\.trim\(\);/);
});
