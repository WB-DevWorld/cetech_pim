// Photos of many products at once (D48): how the photos are divided, and what the page draws.

const test = require("node:test");
const assert = require("node:assert/strict");

const page = require("../../pim/page/pim_many_photos/pim_many_photos.js");
const home = require("../../pim/page/pim_home/pim_home.js");

const shots = (number) => Array.from({ length: number }, (_, index) => ({ url: "p" + index, first: !index, pack: false }));
const sizes = (photos) => page.groups(photos).map((group) => group.length);

function view(changes) {
	return Object.assign({ on: true, most_files: 60, most_photos: 12, families: [{ value: "h", label: "Hammers" }], photos: [], rows: [], more: 0, few: 0, made: [], said: "", trouble: "", failed: "", sending: "", reads: false }, changes);
}

function row(changes) {
	return Object.assign({ name: "c1", picture: "/a.png", count: 2, by: "", read_state: "Read", read_message: "", product_name: "Hammer", family: "h", brand: "", manufacturer_model: "", take_again: 0, same: [] }, changes);
}

test("photos are put in the order they were taken", () => {
	const files = [{ name: "b10.jpg", lastModified: 5 }, { name: "b2.jpg", lastModified: 5 }, { name: "z.jpg", lastModified: 1 }];
	assert.deepEqual(page.inOrder(files).map((file) => file.name), ["z.jpg", "b2.jpg", "b10.jpg"]);
});

test("every few photos are a product, and one can be split or joined", () => {
	const photos = shots(7);
	assert.deepEqual(sizes(photos), [7]);
	page.everyFew(photos, 3);
	assert.deepEqual(sizes(photos), [3, 3, 1]);
	page.split(photos, 4);
	assert.deepEqual(sizes(photos), [3, 1, 2, 1]);
	photos[3].first = false;
	assert.deepEqual(sizes(photos), [4, 2, 1]);
});

test("a photo split off a half sent product does not go to that product", () => {
	const photos = shots(3);
	photos.forEach((photo) => Object.assign(photo, { check_in: "old", kept_before: true }));
	page.split(photos, 1);
	assert.deepEqual(photos.map((photo) => photo.check_in), ["old", null, null]);
});

test("the first of the pack and the first of the product get their own place", () => {
	const photos = shots(4);
	photos[0].pack = photos[1].pack = true;
	assert.deepEqual(page.slots(photos), ["pack_front", "pack_more", "item_front", "item_more"]);
});

test("what the person typed or ticked is kept when the rows are read again", () => {
	const mine = row({ product_name: "Claw hammer", changed: { product_name: "Claw hammer" }, ticked: true });
	const [now, other] = page.merged([mine], [row({ product_name: "Read name", brand: "Ingco" }), row({ name: "c2" })]);
	assert.equal(now.product_name, "Claw hammer");
	assert.equal(now.brand, "Ingco");
	assert.equal(now.ticked, true);
	assert.equal(other.ticked, undefined);
	assert.equal(page.merged([mine], [row({ read_state: "Reading" })])[0].ticked, false);
});

test("a row without a name or a kind cannot be ticked", () => {
	assert.equal(page.ready(row()), true);
	assert.equal(page.ready(row({ product_name: " " })), false);
	assert.equal(page.ready(row({ family: "" })), false);
	assert.equal(page.ready(row({ read_state: "Reading" })), false);
	assert.match(page.pageHtml(view({ rows: [row({ family: "" })] })), /data-box="ticked" disabled/);
});

test("while the provider is busy the person can type it", () => {
	const busy = row({ read_state: "Reading", read_message: "Busy" });
	assert.equal(page.ready(busy), true);
	assert.match(page.pageHtml(view({ rows: [busy] })), /You can type it yourself/);
	assert.doesNotMatch(page.pageHtml(view({ rows: [row({ read_state: "Reading" })] })), /<input id="pim-many-0-name"/);
});

test("too many photos of one product are named and cannot be kept", () => {
	const html = page.pageHtml(view({ photos: shots(13) }));
	assert.match(html, /One product can have 12 photos/);
	assert.match(html, /data-act="keep" disabled/);
	assert.doesNotMatch(page.pageHtml(view({ photos: shots(12) })), /data-act="keep" disabled/);
});

test("what comes from people and goods is escaped", () => {
	const bad = "<img src=x>";
	const html = page.pageHtml(view({ rows: [row({ product_name: bad, brand: bad, by: bad, message: bad, same: [{ label: bad, why: bad }] })], made: [{ product: bad, label: bad }], trouble: bad, failed: bad }));
	assert.doesNotMatch(html, /<img src=x>/);
});

test("switched off, the page says who switches it on and the photo page does not mention it", () => {
	const html = page.pageHtml(view({ on: false }));
	assert.match(html, /switches it on in PIM Settings/);
	assert.doesNotMatch(html, /type="file"/);
	const photos = { name: "photos", form: {}, page: { slots: [], many: [], photos: [], read: { versions: [] }, same: [], read_state: "Not read" } };
	assert.doesNotMatch(home.photosHtml(photos), /many-photos/);
	photos.page.many_at_once = true;
	assert.match(home.photosHtml(photos), /\/desk\/pim-many-photos/);
});
