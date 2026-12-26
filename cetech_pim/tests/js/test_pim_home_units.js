// Selling units on the simple product page (D77): the pack a picture shows, and who a pack is sold to.

const test = require("node:test");
const assert = require("node:assert/strict");

const page = require("./support/pim_home_page.js");

function picture(id, changes) {
	return Object.assign({ product_media: id, label: id, alt_text: "", url: "/" + id + ".jpg", is_main: id === "m", versions: [], units: [] }, changes || {});
}

function product(changes) {
	return Object.assign({ name: "p1", pictures: [], picture_versions: [], picture_units: [], versions: [], differs_by: [], can_edit: true, can_add_items: true }, changes || {});
}

const ways = [
	{ key: "1", label: "1 piece" },
	{ key: "72 carton", label: "Carton of 72" },
];

test("a picture says which pack it shows, after the version it shows", () => {
	const carton = picture("c", { units: [{ key: "72 carton", label: "Carton of 72" }], versions: [{ attribute: "colour", key: "r", label: "Red" }] });
	const html = page.pictureStrip(product({ pictures: [picture("m"), carton], picture_units: ways }));
	assert.match(html, /Shows Red, Carton of 72/);
	assert.equal(html.match(/pim-picture-shows/g).length, 1, "a picture nobody has marked says nothing");
});

test("Pack is offered where the product is sold two ways or more, and never to a reader", () => {
	const p = product({ pictures: [picture("m"), picture("a")] });
	assert.doesNotMatch(page.pictureStrip(p), /picture-units/, "nothing to choose while it is sold one way");
	p.picture_units = ways;
	const html = page.pictureStrip(p);
	assert.equal(html.match(/data-act="picture-units"/g).length, 2);
	assert.match(html, /aria-label="Say which pack a shows"[^>]*>Pack</);
	p.can_edit = false;
	assert.doesNotMatch(page.pictureStrip(p), /<button/);
});

test("a mark for a pack that is no longer sold can still be taken off", () => {
	const old = picture("a", { units: [{ key: "500 pallet", label: "Pallet of 500" }] });
	const html = page.pictureStrip(product({ pictures: [picture("m"), old] }));
	assert.match(html, /Shows Pallet of 500/);
	assert.equal(html.match(/data-act="picture-units"/g).length, 1, "only on the picture that has the mark");
});

test("a pack says who it is sold to, and only where that is not everyone", () => {
	const version = {
		sku: "S1", code: "PIM-1", label: "Red", item: "PIM-1", item_name: "Red", made_here: 1,
		sold_as: [
			{ offer: "O1", label: "1 piece", sold_to: "" },
			{ offer: "O2", label: "Carton of 72", sold_to: "Trade customers" },
		],
	};
	const html = page.versionsHtml({ product: product({ versions: [version] }) });
	assert.match(html, /<span class="pim-tag">1 piece<\/span>/);
	assert.match(html, /<span class="pim-tag">Carton of 72 · Trade customers<\/span>/);
});

test("adding a pack asks who it is sold to, and a pallet is a pack", () => {
	const version = { sku: "S1", code: "PIM-1", label: "", item: "PIM-1", item_name: "Brush", made_here: 1, sold_as: [] };
	const html = page.versionsHtml({ product: product({ versions: [version] }), packing: true });
	assert.match(html, /<label for="pim-pack-for">Who is the pack sold to\?<\/label>/);
	assert.deepEqual(
		html.match(/<select id="pim-pack-for"[^]*?<\/select>/)[0].match(/<option value="[^"]+">/g),
		['<option value="Everyone">', '<option value="Shop customers">', '<option value="Trade customers">'],
		"Everyone comes first, so a pack is for everyone unless somebody says otherwise"
	);
	assert.match(html, /<option>Pallet<\/option>/);
});

// With the box in PIM Settings ticked, the PIM also writes the units of the stock items it made.

function soldInCartons(itemUnits) {
	const version = {
		sku: "S1", code: "PIM-1", label: "Red", item: "PIM-1", item_name: "Red", made_here: 1,
		sold_as: [{ offer: "O2", label: "Carton of 72", sold_to: "" }],
	};
	return page.versionsHtml({ product: product(Object.assign({ versions: [version] }, itemUnits ? { item_units: itemUnits } : {})) });
}

test("the page says which packs ERPNext does not have, in the server's words", () => {
	const line = "Red · Carton of 72: ERPNext says one Carton is 48 Nos, and this pack has 72. <b>";
	const html = soldInCartons({ lines: [line], can_tell: false });
	assert.match(html, /data-key="item-units"><strong>Packs that ERPNext does not have as they are here<\/strong>/);
	assert.match(html, /<p>Red · Carton of 72: ERPNext says one Carton is 48 Nos, and this pack has 72\. &lt;b&gt;<\/p>/);
	assert.doesNotMatch(html, /tell-units/, "nothing to press where the PIM cannot write the row, or the person may not");
});

test("a pack ERPNext does not know yet can be told from the page by who may", () => {
	const html = soldInCartons({ lines: ["Red · Carton of 72: ERPNext does not know yet that one Carton is 72 Nos."], can_tell: true });
	assert.equal(html.match(/<button class="pim-btn" data-act="tell-units">Tell ERPNext about these packs<\/button>/g).length, 1);
	assert.match(html, /No price and no stock is changed, and a number ERPNext already has stays\./);
});

test("with the box unticked, or nothing to say, the page is as it was", () => {
	const plain = soldInCartons();
	assert.doesNotMatch(plain, /item-units|tell-units/);
	assert.equal(soldInCartons({ lines: [], can_tell: false }), plain);
});
