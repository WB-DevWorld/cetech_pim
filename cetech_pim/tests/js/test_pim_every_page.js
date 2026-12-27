const test = require("node:test");
const assert = require("node:assert/strict");
const page = require("../../public/js/pim_every_page.js");

const HELP =
	"Every hour, give each product its normal price from the price list below. A product with no price there keeps the store's price. Only while sending is allowed.";

test("long help is cut after its first sentence, and nothing of it is lost", () => {
	const [first, rest] = page.split(HELP);
	assert.equal(first, "Every hour, give each product its normal price from the price list below.");
	assert.equal(first + " " + rest, HELP);
});

test("short help, and help of one sentence, stay whole", () => {
	assert.deepEqual(page.split("Off until ticked. Then it runs."), ["Off until ticked. Then it runs.", ""]);
	const one = "a".repeat(200) + ".";
	assert.deepEqual(page.split(one), [one, ""]);
	assert.deepEqual(page.split(undefined), ["", ""]);
});

test("a few words alone do not stand for the help", () => {
	const text = "Off by default. When ticked, a draft is made for each order that was paid at the shop. " + "X".repeat(60);
	assert.match(page.split(text)[0], /was paid at the shop\.$/);
});

test("a number or an address with a full stop in it does not end a sentence", () => {
	const text = "Made for Woo 11.3 and later at shop.example.com, as the shop's own page says it is. Then more follows here.";
	assert.match(page.split(text + " " + "y".repeat(20))[0], /says it is\.$/);
});

test("an empty list says so in staff words, once", () => {
	const html = "<h4>No PIM Place created</h4><p>Where it &amp; that is.</p>";
	const words = { about: "Where we sell.", empty: "No place yet", none: "No place found" };
	assert.equal(page.retitle(html, "PIM Place", words, "Where it & that is."), "<h4>No place yet</h4><p></p>");
	assert.equal(page.retitle("<h4>No PIM Place found</h4>", "PIM Place", words), "<h4>No place found</h4>");
	assert.equal(page.retitle(html, "PIM Place", {}), html);
});

test("the buttons an app names come first, and only ones the form has", () => {
	const frm = { custom_buttons: { Delete: {}, Gone: undefined, Test: {}, Copy: {} } };
	assert.deepEqual(page.buttonLabels(frm, { first: ["Test", "Send"] }), ["Test", "Delete", "Copy"]);
	assert.deepEqual(page.buttonLabels({}, {}), []);
});

test("a page nobody described is left as Frappe draws it", () => {
	const frm = { doctype: "Item", wrapper: {} };
	page.dressForm(frm);
	assert.deepEqual(Object.keys(frm), ["doctype", "wrapper"]);
});

test("two apps may each add their own words", () => {
	page.describe("A Place", { title: "Places" });
	page.describe("A Place", { add: "Add a place" });
	assert.deepEqual(page.pages["A Place"], { title: "Places", add: "Add a place" });
});

test("a photo that says it was made with AI is recognised, so that it is not made smaller", async () => {
	const photo = (text) => new Blob(["\u00ff\u00d8", text, "x".repeat(400000)]);
	const mark = "http://cv.iptc.org/newscodes/digitalsourcetype/trainedAlgorithmicMedia";
	assert.equal(await page.saysAI(photo(`<x Iptc4xmpExt:DigitalSourceType="${mark}"/>`)), true);
	assert.equal(await page.saysAI(photo(`<Iptc4xmpExt:DigitalSourceType>${mark}</x>`)), true);
	assert.equal(await page.saysAI(photo('<x DigitalSourceType="digitalCapture"/>')), false);
	assert.equal(await page.saysAI(photo("")), false);
	assert.equal(await page.saysAI(null), false);
});

test("the menu's space is kept only on the PIM's own pages, and only where the menu opens whole", () => {
	const body = () => {
		const names = new Set();
		return { names, classList: { add: (name) => names.add(name) } };
	};
	for (const path of ["/desk/pim-home", "/desk/pim-home/product/PIM-PM-1", "/desk/pim-many-photos", "/desk/pim/pim-home"]) {
		const own = body();
		assert.equal(page.keepMenuSpace(path, false, own), true, path);
		assert.ok(own.names.has("pim-menu-comes"));
	}
	for (const path of ["/desk", "/desk/pim-homes", "/desk/item", "/desk/pim-product-model"]) {
		const other = body();
		assert.equal(page.keepMenuSpace(path, false, other), false, path);
		assert.equal(other.names.size, 0);
	}
	assert.equal(page.keepMenuSpace("/desk/pim-home", true, body()), false);
});

test("a phone may zoom in, and the rest of the page's view stays", () => {
	const frappes = "width=device-width, initial-scale=1.0,\n\t\tmaximum-scale=1.0, minimum-scale=1.0, user-scalable=no, viewport-fit=cover";
	const now = page.zoomable(frappes);
	assert.equal(now, "width=device-width, initial-scale=1.0, minimum-scale=1.0, viewport-fit=cover");
	assert.equal(page.zoomable(now), now);
});

test("an arrow of the side menu is named after its part of the menu", () => {
	const arrow = (text) => {
		const set = {};
		return {
			set,
			setAttribute: (key, value) => (set[key] = value),
			closest: () => (text === null ? null : { querySelector: () => ({ textContent: text }) }),
		};
	};
	const [named, alone] = [arrow(" Setup "), arrow(null)];
	page.nameArrows([named, alone]);
	assert.equal(named.set["aria-label"], "Open or close Setup");
	assert.equal(alone.set["aria-label"], "Open or close this part of the menu");
});

test("whoever may not open a page reads whose it is, with the way to a page of their own", () => {
	const shown = [];
	const asked = [];
	const pageview = { show: (name) => asked.push(name) };
	let route = [];
	globalThis.frappe = { boot: { page_info: { "a-store-home": {} } }, get_route: () => route, show_message_page: (told) => shown.push(told) };
	try {
		page.describe("a-pim-home", { title: "Products", home: "My Work", who: "whoever prepares <products>" });
		page.describe("a-store-home", { title: "Orders", home: "Orders and Shops", who: "sales staff" });
		page.explainRefusals(pageview);
		pageview.show("a-store-home");
		pageview.show("some-page-of-frappe");
		assert.deepEqual(asked, ["a-store-home", "some-page-of-frappe"]);
		pageview.show("a-pim-home");
		assert.equal(asked.length, 2, "Frappe is not asked, so its own refusal does not show");
		assert.equal(shown[0].page_name, "a-pim-home");
		assert.match(shown[0].message, /Products does not open for your login/);
		assert.match(shown[0].message, /It is for whoever prepares &lt;products&gt;\. If that is your work too, ask a System Manager/);
		assert.match(shown[0].message, /href="\/desk\/a-store-home">Go to Orders and Shops</);
		// With the menu's name in front of the address Frappe asks for a page of that name.
		route = ["a-menu", "a-pim-home", "product", "PIM-1"];
		pageview.show("a-menu");
		assert.deepEqual([asked.length, shown[1].page_name], [2, "a-pim-home"]);
		route = ["a-menu", "a-store-home"];
		pageview.show("a-menu");
		assert.deepEqual(asked.slice(2), ["a-menu"]);
		route = [];
		frappe.boot.page_info = {};
		pageview.show("a-pim-home");
		assert.doesNotMatch(shown[2].message, /href=/, "nowhere to lead: Frappe's own Home stays");
	} finally {
		delete globalThis.frappe;
	}
});
