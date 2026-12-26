// The barcode, size and weight at check-in (D57): what the page draws.

const test = require("node:test");
const assert = require("node:assert/strict");

const page = require("./support/pim_home_page.js");

const none = { barcode: "", sizes: [null, null, null], size_unit: "", weight: null, weight_unit: "", measured: "", size_units: ["Centimeter", "Inch"], weight_units: ["Kg", "Gram"] };
const slots = [{ slot: "pack_front", group: "pack", label: "Front of the pack" }];
const photo = { photo: "a", slot: "pack_front", label: "Front of the pack", url: "/a.png", text: "", take_again: "" };

function photos(changes, more) {
	const state = Object.assign({ reads: false, slots, many: [], name: "C1", photos: [photo], read_state: "Not read", same: [], read: { versions: [] } }, changes);
	return Object.assign({ name: "photos", page: state, form: {} }, more);
}

test("nothing of it shows while the switch is off", () => {
	const html = page.photosHtml(photos());
	assert.doesNotMatch(html, /pim-barcode|pim-measures/);
});

test("the barcode comes before the photos and the size after them", () => {
	const html = page.photosHtml(photos({ measures: none }));
	assert.ok(html.indexOf("pim-barcode") < html.indexOf("In its pack, still closed"));
	assert.ok(html.indexOf("pim-measures") > html.indexOf("The product, out of its pack"));
	assert.doesNotMatch(page.photosHtml(photos({ measures: none, photos: [] })), /pim-measures/);
});

test("goods with the same barcode are shown before anything is photographed", () => {
	const measures = Object.assign({}, none, { barcode: "4006381333931" });
	const known = [{ product: "P1", item: "", label: "Marker", why: "Same barcode" }];
	const html = page.photosHtml(photos({ measures, photos: [], name: "" }, { known }));
	assert.match(html, /Marker/);
	assert.match(html, /data-go="product" data-name="P1"/);
	assert.match(page.photosHtml(photos({ measures, photos: [], name: "" }, { known: [] })), /No goods here have this barcode yet/);
});

test("a short UPC-E code becomes the 12 digits it stands for", () => {
	assert.equal(page.wholeBarcode("04252614", "UPC_E"), "042100005264");
	assert.equal(page.wholeBarcode("01234565", "UPC_E"), "012345000065");
	assert.equal(page.wholeBarcode(" 4006381333931 ", "EAN_13"), "4006381333931");
	assert.equal(page.wholeBarcode("96385074", "EAN_8"), "96385074");
});

test("what was measured at check-in stands in the boxes until it is saved", () => {
	const waiting = { sizes: [30, 12, 5], size_unit: "Inch", weight: 0.6, weight_unit: "Gram", measured: "Measured by Ama on 25-12-2026" };
	const row = { offer: "O1", label: "1 piece", sold_as: "1 piece", sizes: [null, null, null], size_unit: "", weight: null, weight_unit: "", source: "", measured: "", waiting };
	const packs = { rows: [row], can_edit: true, size_units: none.size_units, weight_units: none.weight_units, photos: [] };
	const html = page.packsHtml({ packs });
	assert.match(html, /Filled in from check-in\. Measured by Ama/);
	assert.match(html, /name="s0"[^>]*value="30"/);
	assert.match(html, /<option selected>Inch/);
	assert.match(html, /value="Measured" checked/);
	// Dark on the old page; in steps the one dark button is the step's own.
	assert.match(html, /pim-btn primary" type="submit">Save size and weight/);
	const inSteps = page.packsHtml({ packs, step: "publish", product: { path: {} } });
	assert.match(inSteps, /pim-btn" type="submit">Save size and weight/);
	const two = page.packsHtml({ packs: Object.assign({}, packs, { rows: [row, Object.assign({}, row, { offer: "O2", waiting: undefined })] }) });
	assert.match(two, /Measured at check-in, not saved here yet/);
	assert.match(two, /Not filled in yet/);
});

function versions(changes, more) {
	const product = Object.assign({ name: "p1", versions: [], differs_by: [], makes_items: true, item_unit: "Nos", item_barcode: { from_check_in: "4006381333931" } }, changes);
	return Object.assign({ product, chosen: {}, items: {}, sold_as: "1 piece" }, more);
}

test("a new stock item is offered the barcode read at check-in, when there is one version", () => {
	assert.match(page.addVersionsHtml(versions()), /id="pim-item-barcode-0"[^>]*value="4006381333931"/);
	assert.doesNotMatch(page.addVersionsHtml(versions({ item_barcode: undefined })), /pim-item-barcode/);
	assert.doesNotMatch(page.addVersionsHtml(versions({}, { items: { "": { value: "ITEM-1", label: "Marker" } } })), /pim-item-barcode/);
	const size = { attribute: "size", label: "Size", required: 1, has_box: true, kind: "Select", options: [{ value: "s", label: "4 L" }, { value: "l", label: "20 L" }] };
	const two = page.addVersionsHtml(versions({ differs_by: [size] }, { chosen: { size: size.options } }));
	assert.match(two, /id="pim-item-barcode-1"/);
	assert.doesNotMatch(two, /4006381333931/);
	assert.match(page.addVersionsHtml(versions({ differs_by: [size] }, { chosen: { size: size.options }, barcodes: { "20 L": "96385074" } })), /id="pim-item-barcode-1"[^>]*value="96385074"/);
});
