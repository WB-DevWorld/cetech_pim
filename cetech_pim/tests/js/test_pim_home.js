// The simple product pages (D36): what the page works out for itself, and what it draws.

const test = require("node:test");
const assert = require("node:assert/strict");

const page = require("./support/pim_home_page.js");

const size = { attribute: "size", label: "Size", required: 1, has_box: true, kind: "Select", options: [{ value: "s", label: "4 L" }, { value: "l", label: "20 L" }] };
const colour = { attribute: "colour", label: "Colour", required: 1, has_box: true, kind: "Select", options: [] };
const both = { size: size.options, colour: [{ value: "w", label: "White" }] };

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
			places: [{ surface: "web", label: "Online shop", hint: "", on: false }],
			left: [
				{ part: "basics", text: "Choose a category" },
				{ part: "pictures", text: "Add a main picture" },
			],
			later: [{ part: "versions", text: "Link it to a stock item" }],
			given_to: [],
			can_edit: true,
			can_send: true,
			can_add_items: true,
		},
		changes || {}
	);
}

function view(changes) {
	return { name: "product", id: "p1", product: product(changes), chosen: {}, items: {}, sold_as: "1 piece", open: null, prices: null };
}

test("every combination of what was ticked is one version", () => {
	const rows = page.combinations([size, colour], both);
	assert.deepEqual(rows.map((row) => row.label), ["4 L / White", "20 L / White"]);
	assert.deepEqual(rows[0].values, { size: "s", colour: "w" });
	assert.deepEqual(page.combinations([size], {}), []);
});

test("a version the product has is not offered again", () => {
	const rows = page.newVersions([size, colour], both, [{ label: "4 L / White" }]);
	assert.deepEqual(rows.map((row) => row.label), ["20 L / White"]);
});

test("a difference with nothing chosen is named", () => {
	assert.deepEqual(page.missingDimensions([size, colour], { size: size.options }), ["Colour"]);
	assert.deepEqual(page.missingDimensions([size, colour], both), []);
});

test("Next goes down the page, whatever order the server lists things in", () => {
	assert.equal(page.firstNeeded(product()), "pictures");
	assert.equal(page.firstNeeded(product(), "pictures"), "basics");
	assert.equal(page.firstNeeded(product(), "versions"), "pictures");
	assert.match(page.nextHtml(view()), /Next: Add a main picture/);
});

test("Send appears only when nothing the review asks for is missing", () => {
	assert.doesNotMatch(page.nextHtml(view()), /data-act="send"/);
	const nearly = page.nextHtml(view({ left: [] }));
	assert.match(nearly, /Send for checking now/);
	assert.match(nearly, /Next: Link it to a stock item/);
	const done = page.nextHtml(view({ left: [], later: [] }));
	assert.match(done, /Send for checking</);
	assert.doesNotMatch(done, /data-act="next"/);
});

test("a checker sees the two answers, and the person who sent it does not", () => {
	const waiting = { can_edit: false, can_send: false, stage: { key: "check", label: "Being checked", tone: "blue" } };
	const checker = page.nextHtml(view(Object.assign({ can_pass: true, can_send_back: true, passes_to: "Reviewed" }, waiting)));
	assert.match(checker, /data-act="pass"/);
	assert.match(checker, /data-act="back"/);
	const own = page.nextHtml(view(Object.assign({ own_submission: true }, waiting)));
	assert.doesNotMatch(own, /data-act="pass"/);
	assert.match(own, /someone else checks it/);
});

test("the next one waiting is offered after a check, and stays when the page is drawn again", () => {
	const after = view({ can_edit: false, can_send: false });
	after.after = { name: "p2", product_name: "Saw" };
	assert.match(page.nextHtml(after), /Next to check: Saw/);
	after.after = null;
	assert.match(page.nextHtml(after), /Nothing else is waiting/);
});

test("what people typed is written as text, never as a tag", () => {
	const bad = '<img src=x onerror="1">';
	const drawn = page.productHtml(
		view({ product_name: bad, left: [{ part: "basics", text: bad }], sent_back: { by: bad, reason: bad }, given_to: [bad] })
	);
	assert.doesNotMatch(drawn, /<img src=x/);
	assert.doesNotMatch(page.homeHtml({ first_name: bad, can_add: true, groups: [], counts: {} }), /<img src=x/);
	assert.doesNotMatch(page.productsHtml({ rows: [], search: bad, stage: "" }), /<img src=x/);
});

test("the start asks for a name and a kind, and marks pictures as able to wait", () => {
	const html = page.addHtml({ files: [], family: "", families: [{ value: "a", label: "Hand Tool" }] });
	assert.equal((html.match(/type="text"|id="pim-new-name"/g) || []).length, 1);
	assert.match(html, /you can add them later/);
});

test("adding a product asks one question, and the form waits for the answer 'only its name'", () => {
	const families = [{ value: "a", label: "Hand Tool" }];
	const html = page.addHtml({ files: [], family: "", families });
	assert.match(html, /What do you have in front of you\?/);
	assert.match(html, /data-go="photos"[^]*data-go="items"[^]*data-act="by-name"/);
	assert.match(html, /<form[^>]* hidden>/);
	assert.doesNotMatch(page.addHtml({ files: [], family: "", families, by_name: true }), /<form[^>]* hidden>/);
});

test("a page with nothing on it says what to do first, to each person their own", () => {
	const home = (changes) => page.homeHtml(Object.assign({ groups: [], counts: {} }, changes));
	assert.match(home({ can_add: true }), /To start, press Add a product/);
	assert.match(home({ checks: true }), /note under the bell/);
	assert.match(home({}), /Find a product below to read it/);
});

test("the approver is told what is empty as advice, and what approving does", () => {
	const waiting = { can_edit: false, can_send: false, can_pass: true, passes_to: "Approved", stage: { key: "approve" }, worth: [{ part: "words", text: "Write the title in Google" }] };
	const html = page.nextHtml(view(Object.assign({ approving_readies: true }, waiting)));
	assert.match(html, /It stops nothing[^]*<li>Write the title in Google/);
	assert.match(html, /data-act="pass"/);
	assert.match(html, /Approving also makes it ready for the shops/);
	assert.doesNotMatch(page.nextHtml(view(Object.assign({ approving_readies: false }, waiting))), /Approving also/);
});

test("an approved product that is not ready says why and offers the button", () => {
	const approved = { can_edit: false, can_send: false, stage: { key: "approved", label: "Approved" } };
	const html = page.nextHtml(view(Object.assign({ shop_copies: { approved: 1, ready: 0, why: ["<b>Closed</b>"] } }, approved)));
	assert.match(html, /What stands in the way:[^]*&lt;b&gt;Closed/);
	assert.match(html, /data-act="shops"/);
	const plain = page.nextHtml(view(Object.assign({ shop_copies: { approved: 1, ready: 0 } }, approved)));
	assert.doesNotMatch(plain, /stands in the way/);
});

test("every row of a group is one press away, on a page of its own with a named way back", () => {
	const row = (name) => ({ name: name, product_name: "Hammer " + name, stage: { key: "sent_back", label: "Sent back" } });
	const group = { key: "sent_back", title: "Sent back to you", count: 8, rows: ["A", "B"].map(row) };
	const home = page.homeHtml({ groups: [group], photos: [{ name: "C 1", title: "Photos without a name yet", count: 2, by: "Ama" }], photos_count: 9, counts: {} });
	assert.match(home, /<button class="pim-btn link" data-go="waiting" data-name="sent_back">See all 8<\/button>/);
	assert.match(home, /Photos waiting to become products <span class="pim-count">9<\/span>/);
	assert.match(home, /data-go="waiting" data-name="photos">See all 9</);
	assert.doesNotMatch(page.homeHtml({ groups: [Object.assign({}, group, { count: 2 })], counts: {} }), /See all/);
	// The categories are decided on in a list of their own, with the reasons.
	assert.doesNotMatch(page.homeHtml({ groups: [Object.assign({}, group, { key: "google", opens: "google" })], counts: {} }), /See all/);

	const whole = page.waitingHtml(group);
	assert.match(whole, /data-go="home">Return to My Work<\/button>[^]*<h1>Sent back to you <span class="pim-count">8<\/span><\/h1>/);
	assert.equal(whole.match(/class="pim-row"/g).length, 2);
	assert.match(whole, /data-act="more-waiting">Show more</);
	assert.doesNotMatch(page.waitingHtml(Object.assign({}, group, { count: 2 })), /Show more/);
	assert.match(page.waitingHtml({ key: "photos", title: "Photos", count: 1, rows: [{ name: "C 1", title: "x", count: 1, by: "Ama" }] }), /href="\/desk\/pim-home\/photos\/C%201"/);
	// Done meanwhile, or a link of somebody else's: said, with the way back.
	const empty = page.waitingHtml({ key: "check", title: "", count: 0, rows: [] });
	assert.match(empty, /Return to My Work[^]*Nothing is waiting here[^]*Nothing in this list waits for you now\./);
	assert.equal(page.leaveWords({ from: "waiting", from_title: "Sent back to you" }), "Return to “Sent back to you”");
	assert.equal(page.leaveWords({ from: "waiting" }), "Return to My Work");
});

test("someone who may not add a product is not shown the button", () => {
	assert.doesNotMatch(page.homeHtml({ can_add: false, groups: [], counts: {} }), /data-go="add"/);
});

test("prices that are not set are marked as still to do", () => {
	const prices = { may_set: true, rows: [{ item_code: "A", label: "A", price: null }] };
	const parts = page.parts(product(), prices);
	assert.equal(parts[parts.length - 1].later.length, 1);
	prices.rows[0].price = 45;
	assert.equal(page.parts(product(), prices).pop().later.length, 0);
});

test("a new stock item asks for its unit, filled from the settings, and a linked one does not", () => {
	const draw = (changes, items) => {
		const shown = view(Object.assign({ makes_items: true, item_unit: "" }, changes));
		shown.open = "versions";
		Object.assign(shown.items, items);
		return page.productHtml(shown);
	};
	assert.match(draw({}), /data-item-unit><span class="pim-muted">Choose the unit/);
	assert.match(draw({ item_unit: "Nos" }), /data-value="Nos" data-item-unit/);
	assert.doesNotMatch(draw({}, { "": { value: "A", label: "A" } }), /data-item-unit/);
	assert.doesNotMatch(draw({ makes_items: false }), /data-item-unit/);
});

test("the shop chosen stays on the page until the stock item is made, and goods of another business are said", () => {
	const draw = (changes, items) => {
		const shown = view(Object.assign({ makes_items: true, item_unit: "Nos" }, changes));
		shown.open = "versions";
		Object.assign(shown.items, items);
		return page.productHtml(shown);
	};
	const chosen = { value: "Main - F", label: "Main (F <Ltd>)", business: "F <Ltd>", goods_of: "" };
	assert.match(draw({ shop_needed: true }), /Choose the shop/);
	assert.doesNotMatch(draw({}), /Which shop or business sells it/);
	const mine = draw({ shop_needed: false, shop_chosen: chosen });
	assert.match(mine, /data-kind="shop" data-value="Main - F" data-box="product.shop_cost_centre"><span>Main \(F &lt;Ltd&gt;\)/);
	assert.match(mine, /only until the stock item is made/);
	assert.doesNotMatch(mine, /The goods belong to/);
	assert.match(draw({ shop_chosen: Object.assign({}, chosen, { goods_of: "CB" }) }), /The goods belong to CB, and this shop is of F &lt;Ltd&gt;/);
	assert.doesNotMatch(draw({ shop_chosen: chosen }, { "": { value: "A", label: "A" } }), /Which shop or business sells it/);
});

// ---- Starting from photos, suggestions and words for a place (D37)

const slots = [
	{ slot: "pack_front", group: "pack", label: "Front of the pack" },
	{ slot: "pack_more", group: "pack", label: "Another side" },
	{ slot: "item_front", group: "item", label: "Front of the product" },
];

function photos(changes, form) {
	return {
		name: "photos",
		typing: false,
		form: Object.assign({ product_name: "", family: "", brand: "", manufacturer_model: "" }, form || {}),
		page: Object.assign(
			{
				reads: true,
				slots: slots,
				many: ["pack_more"],
				name: "c1",
				photos: [{ photo: "x", slot: "pack_front", label: "Front of the pack", url: "/private/files/a.jpg", text: "", take_again: "" }],
				read_state: "Not read",
				same: [],
				read: { versions: [] },
			},
			changes || {}
		),
	};
}

test("nothing is asked before the first photo, and the next product can always be started after it", () => {
	const empty = page.photosHtml(photos({ photos: [] }));
	assert.doesNotMatch(empty, /<form|data-act="read-photos"/);
	assert.match(page.photosHtml(photos()), /data-act="next-photos"/);
	assert.match(page.photosHtml(photos({ read_state: "Reading" })), /data-act="next-photos"/);
	assert.match(page.photosHtml(photos({ read_state: "Read" })), /data-act="next-photos"/);
});

test("a photo taken fills its place, and only the 'another' places stay open", () => {
	const html = page.photosHtml(
		photos({
			photos: [
				{ photo: "x", slot: "pack_front", label: "Front", url: "a" },
				{ photo: "y", slot: "pack_more", label: "More", url: "b" },
			],
		})
	);
	assert.doesNotMatch(html, /data-slot="pack_front"/);
	assert.match(html, /data-slot="pack_more"/);
});

test("with the AI off, or when it fails, the person is asked the same two questions", () => {
	for (const changes of [{ reads: false }, { read_state: "Could not read", read_message: "The limit is reached." }]) {
		const html = page.photosHtml(photos(changes));
		assert.match(html, /data-form="make"/);
		assert.doesNotMatch(html, /data-act="read-photos"/);
	}
	assert.match(page.photosHtml(photos()), /data-act="type-it"/);
});

test("goods that are here already are offered before a second one is made", () => {
	const html = page.photosHtml(
		photos({ read_state: "Read", same: [{ product: "p9", item: "", label: "Claw Hammer", why: "Same barcode" }] })
	);
	assert.match(html, /data-act="same-goods" data-product="p9"/);
});

const tip = {
	row: "r1",
	part: "words",
	box: "text.title",
	label: "Title",
	value: "Steel hammer",
	read_from: [{ label: "Front of the pack", picture: "/private/files/a.jpg" }],
	risk: "",
	may_use: true,
};

test("a suggestion stands beside its box with where it was read, and the box keeps its own words", () => {
	const v = view();
	v.open = "words";
	v.ai = { rows: [tip], questions: [], writing: false, can_ask: true };
	const html = page.productHtml(v);
	assert.match(html, /value="Hammer"/);
	assert.match(html, /Steel hammer/);
	assert.match(html, /Front of the pack/);
	assert.match(html, /data-row="r1" data-use="1"/);
	assert.match(html, /data-row="r1" data-use="0"/);
	assert.match(html, /1 suggested/);
});

test("a value for a specialist cannot be used by someone who is not one", () => {
	const v = view();
	v.open = "words";
	v.ai = { rows: [Object.assign({}, tip, { risk: "electrical", may_use: false })], questions: [], can_ask: true };
	const html = page.productHtml(v);
	assert.doesNotMatch(html, /data-use="1"/);
	assert.match(html, /A PIM Manager decides/);
});

function words(changes) {
	return Object.assign(
		{
			place: "ghana-accra",
			shop: "",
			place_name: "Accra",
			locale: "en-GH",
			label: "Ghana, Accra, English",
			stage: { key: "draft", label: "Draft", tone: "gray" },
			boxes: { title: "", short_description: "", long_description: "", search_words: "" },
			instead: { title: { value: "Claw hammer", source: "the main text" }, short_description: { value: "", source: "" } },
			areas: [],
			local_words: [],
			can_edit: true,
			can_send: false,
		},
		changes || {}
	);
}

test("an empty box for a place says what customers see instead", () => {
	const html = page.localHtml({ local: words() });
	assert.match(html, /customers see the main text: “Claw hammer”/);
	assert.match(html, /Nothing is written in this language yet/);
	assert.match(html, /Leave the rest empty/);
});

test("the words for a place replace the main boxes, so only one text is on the page", () => {
	const v = view();
	v.open = "words";
	v.local = words();
	const html = page.productHtml(v);
	assert.match(html, /data-local="title"/);
	assert.doesNotMatch(html, /data-box="text.title"/);
});

test("the one who sent the words takes them back, and a manager approves them", () => {
	const waiting = { can_edit: false, stage: { key: "check", label: "Being checked", tone: "blue" } };
	const own = page.localHtml({ local: words(Object.assign({ own: true }, waiting)) });
	assert.match(own, /Take it back/);
	assert.doesNotMatch(own, /local-approve/);
	const manager = page.localHtml({ local: words(Object.assign({ can_approve: true, sent_by: "Ama" }, waiting)) });
	assert.match(manager, /data-act="local-approve"/);
	assert.doesNotMatch(manager, /data-local=/);
});

test("words read from a pack or typed for a place are written as text, never as a tag", () => {
	const bad = '<img src=x onerror="1">';
	const read = page.photosHtml(
		photos({
			read_state: "Read",
			taken_by: bad,
			read: { versions: [bad], quantity: bad, brand_as_printed: bad },
			same: [{ item: "i", label: bad, why: bad }],
			photos: [{ photo: bad, slot: "pack_front", label: bad, url: bad, text: bad, take_again: bad }],
		}, { product_name: bad, brand: bad })
	);
	const v = view();
	v.open = "words";
	v.ai = { rows: [Object.assign({}, tip, { value: bad, read_from: [{ label: bad }] })], questions: [bad], can_ask: true };
	const local = page.localHtml({
		local: words({ label: bad, place_name: bad, areas: [bad], suggested: { title: bad }, suggest_state: "ready", suggest_note: bad, sent_back_reason: bad, instead: { title: { value: bad, source: bad } } }),
	});
	for (const html of [read, page.productHtml(v), local]) assert.doesNotMatch(html, /<img src=x/);
});

test("a town is found without its accent", () => {
	assert.equal(page.plainLetters("Lomé"), "lome");
});

test("stock items are ticked, and what was brought in is said with what is still missing", () => {
	const view = {
		groups: [{ name: "Paint", items: 2, family: "", family_name: "" }],
		group: "",
		search: "",
		rows: [
			{ code: "P-1", name: "Red paint", picture: "", brand: "Azar", item_group: "Paint", versions: 3 },
			{ code: "<b>", name: "<img src=x>", picture: "", brand: "", item_group: "Paint", versions: 0 },
		],
		chosen: { "P-1": 1 },
		family: "",
		result: null,
	};
	const html = page.itemsHtml(view);
	assert.match(html, /data-code="P-1" checked/);
	assert.match(html, /3 versions/);
	assert.match(html, /Start 1 product</);
	assert.doesNotMatch(html, /<img src=x/);
	view.chosen = {};
	view.result = {
		made: [{ name: "PIM-PM-1", product_name: "Red paint", picture: false }],
		failed: [{ label: "Saw", message: "No size" }],
	};
	const after = page.itemsHtml(view);
	assert.match(after, /data-go="product" data-name="PIM-PM-1">Open it and fill in the rest/);
	assert.match(after, /data-act="bring" disabled/);
	assert.match(after, /1 draft product started/);
	assert.match(after, /needs a picture/);
	assert.match(after, /1 was not started/);
	// While a person types only the rows are drawn again, with what was ticked before.
	view.chosen = { "P-1": 1 };
	assert.match(page.itemRowsHtml(view), /^<div class="pim-item-rows">[^]*data-code="P-1" checked/);
	assert.ok(page.itemsHtml(view).includes(page.itemRowsHtml(view)));
	view.chosen = {};
	// Goods of a company that the login does not cover are said, so that nobody adds them a second time.
	assert.doesNotMatch(after, /does not cover/);
	view.others = 2;
	assert.match(page.itemsHtml(view), /Not in this list: 2 that belong to companies/);
	view.rows = [];
	assert.doesNotMatch(page.itemsHtml(view), /Nothing found/);
	view.groups = [];
	assert.match(page.itemsHtml(view), /Not in this list: 2/);
	assert.doesNotMatch(page.itemsHtml(view), /in the PIM already/);
	view.others = 0;
	assert.match(page.itemsHtml(view), /in the PIM already/);
});

test("packed sizes: a pack without them is said, the form asks how they are known, and a reader gets no form", () => {
	const rows = [
		{ offer: "O1", label: "Red · 1 piece", sold_as: "1 piece", sizes: [20, 20, 25], size_unit: "Centimeter", weight: 5, weight_unit: "Kg", source: "Measured", measured: "Measured by Ama", fragile: 1 },
		{ offer: "O2", label: "Blue · 1 piece", sold_as: "1 piece", sizes: [null, null, null], size_unit: "", weight: null, weight_unit: "", source: "", measured: "", fragile: 0 },
	];
	const packs = { rows, can_edit: true, size_units: ["Centimeter"], weight_units: ["Kg"], photos: [] };
	const shown = page.packsHtml({ packs, pack: "O2" });
	assert.match(shown, /20 × 20 × 25 Centimeter · 5 Kg · Breaks easily/);
	assert.match(shown, /data-form="size" data-offer="O2"/);
	assert.match(shown, /How do you know/);
	assert.match(shown, /same for every version sold as 1 piece/);
	const read = page.packsHtml({ packs: Object.assign({}, packs, { can_edit: false }), pack: "" });
	assert.doesNotMatch(read, /<form|<button/);
	assert.equal(page.parts(product(), null, null, packs).filter((part) => part.key === "packs")[0].summary, "1 of 2 filled in");
});

test("a picture says what it shows, and offers to change the words", () => {
	const p = product();
	p.can_edit = true;
	p.pictures = [
		{ product_media: "M1", label: "IMG_1", alt_text: "Red claw hammer", url: "/files/a.jpg", is_main: true },
		{ product_media: "M2", label: "IMG_2", alt_text: "", url: "/files/b.jpg" },
	];
	const html = page.pictureStrip(p);
	assert.match(html, /alt="Red claw hammer"/);
	assert.match(html, /alt="IMG_2"/);
	assert.match(html, /aria-label="Described: Red claw hammer\. Change it"/);
	assert.match(html, /aria-label="Say what this picture shows"/);
	p.can_edit = false;
	assert.doesNotMatch(page.pictureStrip(p), /<button/);
});

test("a picture says which version it shows, and goes a place earlier behind the main one", () => {
	const one = (id, versions) => ({ product_media: id, label: id, url: "/" + id + ".jpg", is_main: id === "m", versions: versions || [] });
	const p = product({ pictures: [one("m"), one("a", [{ attribute: "colour", key: "r", label: "Red" }]), one("b")] });
	const html = page.pictureStrip(p);
	assert.match(html, /Shows Red/);
	assert.equal(html.match(/data-act="earlier"/g).length, 1, "neither the main picture nor the one after it");
	assert.doesNotMatch(html, /picture-versions/, "nothing to choose while the versions do not differ");
	p.picture_versions = [{ attribute: "colour", label: "Colour", values: [] }];
	assert.equal(page.pictureStrip(p).match(/data-act="picture-versions"/g).length, 3);
	assert.deepEqual(page.pictureOrder(p.pictures, "b"), ["m", "b", "a"]);
	assert.deepEqual(page.pictureOrder(p.pictures, "a"), ["m", "a", "b"], "the main one stays first");
	p.can_edit = false;
	assert.match(page.pictureStrip(p), /Shows Red/);
	assert.doesNotMatch(page.pictureStrip(p), /<button/);
});

const files = [
	{ id: "a", group: "pictures", label: "Front", kind: "", url: "/a.jpg", is_main: true, shared: true },
	{ id: "b", group: "pictures", label: "Back", kind: "", url: "/b.jpg", is_main: false, shared: false },
	{ id: "v", group: "videos_and_documents", label: "Film", kind: "Video", url: "https://v", is_main: false, shared: true },
];

function shop(changes) {
	return Object.assign(
		{
			surface: "web",
			label: "Online shop",
			sold: true,
			may_keep: false,
			picked: { pictures: "Own Choice", videos_and_documents: "Shop's Usual" },
			usual: { pictures: "Shared", videos_and_documents: "Shared" },
			now: { pictures: "Own Choice", videos_and_documents: "Shared" },
			shown: { pictures: ["a", "b"], videos_and_documents: ["v"] },
		},
		changes || {}
	);
}

test("a shop's order changes only where the shop has its own choice", () => {
	const shops = { files, rows: [shop()] };
	assert.deepEqual(page.shopOrder(shops, "web", "b", "earlier"), ["b", "a"]);
	assert.deepEqual(page.shopOrder(shops, "web", "a", "off"), ["b"]);
	shops.rows[0].shown.pictures = ["a"];
	assert.deepEqual(page.shopOrder(shops, "web", "b", "on"), ["a", "b"]);
});

test("the part says which shops differ, and offers Kept only where it can be", () => {
	const shops = { files, rows: [shop(), shop({ surface: "app", label: "App", may_keep: true, sold: false })], can_choose: true, can_share: true };
	const seen = view({ shops });
	seen.open = "shops";
	const html = page.productHtml(seen);
	assert.match(html, /Different in: Online shop, App/);
	assert.equal((html.match(/value="Kept in the Shop"/g) || []).length, 2);
	assert.match(html, /Not sold here yet/);
	assert.match(html, /data-act="shop-earlier" data-surface="web" data-file="b"/);
	assert.match(html, /data-act="share-file" data-file="a"[^>]*disabled/);
});

const goes = (changes) => Object.assign({ rows: [
	{ name: "hose", product_name: "Gas hose", brand: "", picture: "", in_use: true },
	{ name: "clip", product_name: "Hose <clip>", brand: "Acme", picture: "", in_use: false },
], can_choose: true, full: false }, changes);

test("what goes well with a product is added at the end, moved earlier and taken off", () => {
	assert.deepEqual(page.goesWithOrder(goes(), "spray", "on"), ["hose", "clip", "spray"]);
	assert.deepEqual(page.goesWithOrder(goes(), "hose", "on"), ["hose", "clip"]);
	assert.deepEqual(page.goesWithOrder(goes(), "clip", "earlier"), ["clip", "hose"]);
	assert.deepEqual(page.goesWithOrder(goes(), "hose", "earlier"), ["hose", "clip"]);
	assert.deepEqual(page.goesWithOrder(goes(), "hose", "off"), ["clip"]);
});

test("the part lists what goes well with it, and says when one is no longer sold", () => {
	const seen = view({ goes_with: goes() });
	seen.open = "goes_with";
	const html = page.productHtml(seen);
	assert.match(html, /Gas hose · Hose &lt;clip&gt;/);
	assert.match(html, /No longer sold, so shops do not show it/);
	assert.equal((html.match(/data-act="goes-earlier"/g) || []).length, 1);
	assert.match(html, /data-kind="product"[^>]*data-goes/);
	seen.product.goes_with = goes({ full: true });
	assert.doesNotMatch(page.productHtml(seen), /data-kind="product"/);
	const reader = page.productHtml(view({ can_edit: false, goes_with: goes({ can_choose: false }) }));
	assert.match(reader, /Goes well with/);
	assert.doesNotMatch(reader, /data-act="goes-|data-goes/);
	assert.doesNotMatch(page.productHtml(view({ can_edit: false, goes_with: goes({ rows: [], can_choose: false }) })), /Goes well with/);
});

test("somebody who may only look sees each shop without boxes", () => {
	const shops = { files, rows: [shop()], can_choose: false, can_share: false };
	const html = page.productHtml(view({ shops, can_edit: false }));
	assert.match(html, /Pictures in each shop/);
	assert.doesNotMatch(html, /data-act="shop-mode"|data-act="shop-file"/);
});

test("the page says for each shop whether the product is there, and what to do", () => {
	const rows = [
		{ title: "Online <shop>", label: "In the shop", tone: "green", note: "" },
		{ title: "Till", label: "Not there yet", tone: "gray", note: "Give it a price first." },
	];
	const html = page.productHtml(view({ in_shops: rows }));
	assert.match(html, /Is it in the shop\?/);
	assert.match(html, /Online &lt;shop&gt;<\/strong> <span class="pim-pill pim-green">In the shop/);
	assert.match(html, /Give it a price first\./);
	// Nothing to say: no store app answered, or a draft that no shop has.
	assert.doesNotMatch(page.productHtml(view()), /Is it in the shop/);
	assert.doesNotMatch(page.productHtml(view({ in_shops: [rows[1]] })), /Is it in the shop/);
	const unsent = Object.assign({}, rows[1], { tone: "orange", key: "not_sent" });
	assert.doesNotMatch(page.productHtml(view({ in_shops: [unsent] })), /Is it in the shop/);
	assert.match(page.productHtml(view({ in_shops: [rows[1]], can_edit: false })), /Is it in the shop/);
});

test("a stopped product says who stopped it and why, and each shop's line shows", () => {
	const rows = [{ title: "Shop", label: "Not sold here", tone: "gray", key: "not_listed" }];
	const selling = { stopped: true, by: "Ama <A>", on: "25 Dec, 14:05", reason: "Loose <head>", retired: "", can_stop: false, can_sell_again: true };
	const html = page.productHtml(view({ in_shops: rows, selling }));
	assert.match(html, /Ama &lt;A&gt; stopped it on 25 Dec, 14:05/);
	assert.match(html, /Loose &lt;head&gt;/);
	assert.match(html, /data-act="sell-again"/);
	assert.match(html, /Is it in the shop\?/);
	assert.doesNotMatch(html, /data-act="stop-selling"/);
	assert.doesNotMatch(page.productHtml(view({ selling: Object.assign({}, selling, { can_sell_again: false }) })), /data-act="sell-again"/);
	const retired = page.productHtml(view({ selling: { stopped: false, retired: "Discontinued", can_stop: false } }));
	assert.match(retired, /Its Lifecycle Status is Discontinued/);
	assert.doesNotMatch(retired, /sell-again/);
});

test("the stop button shows only to who may press it, at any stage", () => {
	assert.doesNotMatch(page.productHtml(view()), /stop-selling|data-key="stopped"/);
	const approved = { can_edit: false, can_send: false, stage: { key: "approved", label: "Approved", tone: "green" } };
	const may = { stopped: false, retired: "", can_stop: true };
	assert.match(page.productHtml(view(Object.assign({ selling: may }, approved))), /data-act="stop-selling">Stop selling this/);
	assert.match(page.productHtml(view({ selling: may })), /data-act="stop-selling"/);
	assert.doesNotMatch(page.productHtml(view(Object.assign({ selling: { can_stop: false } }, approved))), /stop-selling/);
});

test("a drawing is offered only while it is switched on and something was measured", () => {
	const packs = { can_edit: true, photos: [], size_units: ["Centimeter"], weight_units: ["Kg"], rows: [] };
	assert.equal(page.drawingHtml(packs), "");
	const on = (drawings) => page.drawingHtml(Object.assign({}, packs, { drawings: Object.assign({ may_add: true }, drawings) }));
	assert.match(on({ possible: 0, missing: 0 }), /Measure the length/);
	assert.match(on({ possible: 1, missing: 1 }), /data-act="draw-sizes"/);
	assert.doesNotMatch(on({ possible: 1, missing: 0 }), /<button/);
	assert.equal(page.drawingHtml(Object.assign({}, packs, { can_edit: false, drawings: { possible: 1, missing: 1, may_add: true } })), "");
});

test("white backgrounds are offered only while they are switched on, and a person chooses", () => {
	const product = { can_edit: true, pictures: [{}] };
	assert.equal(page.whiteHtml(product), "");
	const on = (white, more) => page.whiteHtml(Object.assign({}, product, { white_backgrounds: Object.assign({ may: true, copies: [] }, white) }, more));
	assert.match(on({}), /data-act="white"/);
	assert.equal(on({ may: false }), "");
	assert.equal(on({}, { can_edit: false }), "");
	assert.equal(on({}, { pictures: [] }), "");
	const waiting = on({ copies: [{ name: "C-1", original_url: "/a.jpg", copy_url: "/b.jpg" }] });
	assert.match(waiting, /data-copy="C-1" data-decision="accept"/);
	assert.match(waiting, /data-copy="C-1" data-decision="refuse"/);
	assert.doesNotMatch(waiting, /data-act="white"/);
});

test("a voice note is on the photo page only while it is switched on, and says who writes it down", () => {
	const view = (voice, more) => Object.assign({ page: { photos: [{}], voice: voice && Object.assign({ url: "", state: "", message: "", words: "", most_seconds: 120, writes: false }, voice) } }, more);
	assert.equal(page.voiceHtml(view(null)), "");
	assert.doesNotMatch(page.voiceHtml(view({})), /OpenAI/);
	assert.match(page.voiceHtml(view({ writes: true })), /OpenAI writes it down/);
	assert.match(page.voiceHtml(view({}, { recording: { seconds: 65 } })), /data-act="voice-stop".*1:05/);
	const kept = page.voiceHtml(view({ url: "/private/files/a.webm", words: "<b>Two</b>" }));
	assert.match(kept, /<audio controls/);
	assert.match(kept, /&lt;b&gt;Two/);
	assert.doesNotMatch(kept, /voice-write/);
	assert.match(page.voiceHtml(view({ url: "/a.webm", writes: true, state: "Could not write", message: "Why" })), /Why.*voice-write/s);
	assert.doesNotMatch(page.voiceHtml(view({ url: "/a.webm", writes: true, state: "Writing" })), /voice-write/);
});

// D62: what stopped the first two staff members who tried the page.
test("after bringing in one item the next step is the product, and the form waits behind a button", () => {
	const view = {
		groups: [{ name: "Nails", items: 2 }], group: "", search: "", rows: [], chosen: {}, family: "", more: false,
		result: { made: [{ name: "PIM-PM-1", product_name: "Nails <1.5>", picture: true }], failed: [] },
	};
	const html = page.itemsHtml(view);
	assert.match(html, /Open it and fill in the rest/);
	assert.match(html, /Bring in more stock items/);
	assert.match(html, /Nails &lt;1.5&gt;/);
	assert.doesNotMatch(html, /Tick the stock items first/);
	view.result = { made: [], failed: [{ label: "Plunger", message: "No versions", code: "P", set_up: true }] };
	assert.match(page.itemsHtml(view), /data-act="set-up" data-code="P"/);
});

test("a kind is offered only when every ticked item points to the same one", () => {
	const nails = { value: "nails", label: "Nails" };
	assert.deepEqual(page.kindOf({ a: nails, b: { value: "nails", label: "Nails" } }), nails);
	assert.equal(page.kindOf({ a: nails, b: {} }), null);
	assert.equal(page.kindOf({ a: {} }), null);
	assert.equal(page.kindOf({}), null);
});

test("goods whose names share no word are asked about", () => {
	assert.ok(page.alike("Work gloves", "Glove red XL"));
	assert.ok(page.alike("Étagère", "etagere en bois"));
	assert.ok(!page.alike("Work gloves", "Lemon soap 50g"));
	assert.ok(page.alike("Work gloves", "10062"));
});

test("a version can be corrected while the product is a draft, and not by a reader", () => {
	const product = {
		versions: [
			{ sku: "S1", code: "CT-1", label: "Red", item: "SOAP", item_name: "Soap", made_here: 0, sold_as: [] },
			{ sku: "S2", code: "CT-2", label: "Blue", item: "PIM-1", item_name: "Blue", made_here: 1, sold_as: [] },
		],
		differs_by: [], can_add_items: true,
	};
	const html = page.versionsHtml({ product });
	assert.match(html, /data-act="change-item" data-kind="item" data-sku="S1"/);
	assert.doesNotMatch(html, /data-act="change-item" data-kind="item" data-sku="S2"/);
	assert.match(html, /data-act="remove-version" data-sku="S2"/);
	assert.doesNotMatch(page.versionsHtml({ product: { ...product, can_add_items: false } }), /data-act=/);
});

test("whoever checks sees who or what said a detail, and an old one says nothing", () => {
	const said = "Suggested by the AI, accepted by Ama <b> on 25-12-2026.";
	const detail = { attribute: "grade", label: "Grade", kind: "Text", has_box: true, value: "A", shown: "A", said_by: said };
	const words = /<p class="pim-help">Suggested by the AI, accepted by Ama &lt;b&gt; on 25-12-2026\.<\/p>/;
	assert.match(page.detailHtml(detail), words);
	assert.doesNotMatch(page.detailHtml({ ...detail, said_by: "" }), /pim-help/);
	const old = { attribute: "use", label: "Use", kind: "Text", has_box: true, value: "B", shown: "B", said_by: "" };
	const read = page.productHtml(view({ can_edit: false, details: [detail, old] }));
	assert.match(read, new RegExp("<dt>Grade</dt><dd>A" + words.source + "</dd>"));
	assert.match(read, /<dt>Use<\/dt><dd>B<\/dd>/);
});

test("a missing choice says who can add it", () => {
	const detail = { attribute: "colour", label: "Colour", kind: "Select", has_box: true, options: [], value: null };
	assert.match(page.detailHtml(detail, { can_add_choices: true }), /data-act="add-choice" data-attribute="colour"/);
	// Whoever may not add one asks for it from the same place, instead of being told to ask somebody.
	const asks = page.detailHtml(detail, { can_add_choices: false });
	assert.ok(!asks.includes("add-choice"));
	assert.match(asks, /data-act="ask-manager" data-attribute="colour"/);
	assert.match(page.detailHtml(detail, { can_add_choices: false }), /Ask a PIM Manager/);
});

test("sending says who checks it, and what is easier done before", () => {
	const product = {
		can_edit: true, can_send: true, left: [], later: [], details: [], differs_by: [], places: [], versions: [], documents: [], pictures: [], text: {},
		worth: [{ part: "basics", text: "Choose Google's category" }], checkers: ["Ama", "Kofi"], stage: { key: "draft" },
	};
	const html = page.nextHtml({ product });
	assert.match(html, /Choose Google&#39;s category/);
	assert.match(html, /Somebody else checks it: Ama or Kofi/);
	assert.match(html, /primary" data-act="send"/);
});

test("goods that need a batch number say why first, then what to do, and other goods say nothing", () => {
	assert.equal(page.batchesHtml({}), "");
	assert.equal(page.batchesHtml({ batches: [] }), "");
	const html = page.batchesHtml({ batches: ["They need a batch.", "Tick it on <b>A-1</b>."] });
	assert.match(html, /<strong>They need a batch\.<\/strong><p>Tick it on &lt;b&gt;A-1&lt;\/b&gt;\.<\/p>/);
});
