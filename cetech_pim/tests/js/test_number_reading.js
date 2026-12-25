// One reader for typed numbers, and two people at one box (D63).

const test = require("node:test");
const assert = require("node:assert/strict");

const page = require("../../pim/page/pim_home/pim_home.js");
const { ways } = require("../number_ways.json");

test("the page reads every way of writing a number as the server does", () => {
	assert.ok(ways.length > 20);
	ways.forEach(([typed, means]) => {
		const read = page.readNumber(typed);
		if (Array.isArray(means)) {
			assert.equal(read.number, null, typed);
			means.forEach((reading) => assert.ok(read.problem.includes(String(reading)), `${typed}: ${read.problem}`));
		} else if (means === null) {
			assert.equal(read.number, null, typed);
			assert.match(read.problem, /not a number|too large/, typed);
		} else {
			assert.deepEqual([read.number, read.problem], [means, ""], typed);
		}
	});
});

test("a number that is one already stays what it is, and nothing is not nought", () => {
	assert.equal(page.readNumber(1250.5).number, 1250.5);
	assert.equal(page.readNumber(0).number, 0);
	assert.ok(page.readNumber("").problem);
	assert.ok(page.readNumber(null).problem);
});

test("what the page was given goes back in the form in which it is saved", () => {
	const values = page.boxValues({
		product_name: "Drill",
		text: { title: "A drill", features: ["Light"] },
		details: [
			{ attribute: "volts", kind: "Decimal", value: null },
			{ attribute: "litres", kind: "Measurement", value: 2.5, unit: "Litre" },
			{ attribute: "size", kind: "Measurement", value: null, unit: "" },
			{ attribute: "safe", kind: "Boolean", value: 0 },
		],
	});
	assert.equal(values.product.product_name, "Drill");
	assert.deepEqual(values.text, { title: "A drill", features: ["Light"] });
	assert.deepEqual(values.details, { volts: "", litres: { value: 2.5, uom: "Litre" }, size: "", safe: 0 });
});

test("both values are shown with who and when, as text and never as a tag", () => {
	const html = page.clashesHtml([{ key: "text.title", label: "Title", by: "Ama", when: "25 Dec, 10:05", mine: "Mine", theirs: "<b>Theirs</b>" }]);
	assert.match(html, /Ama changed this on 25 Dec, 10:05/);
	assert.match(html, /Mine/);
	assert.match(html, /&lt;b&gt;Theirs/);
	assert.equal((html.match(/data-act="clash"/g) || []).length, 2);
	assert.match(page.clashesHtml([{ key: "a", label: "A", by: "", when: "", mine: "", theirs: "" }]), /This was changed after you opened the page/);
	assert.equal(page.clashesHtml([]), "");
});

test("a refused box is given up alone, and the others are sent one by one", () => {
	const waiting = { product: { product_family: "f", brand: "B" }, lose_details: { yes: 1 }, details: { volts: "1,250" } };
	const seen = { product: { brand: "" }, details: { volts: "" } };
	assert.deepEqual(page.takeBoxes(waiting, seen, false), { sending: waiting, seen, waiting: {}, waiting_seen: {}, count: 3 });
	const first = page.takeBoxes(waiting, seen, true);
	assert.deepEqual(first.sending, { product: { product_family: "f" }, lose_details: { yes: 1 } });
	assert.deepEqual(first.waiting, { product: { brand: "B" }, details: { volts: "1,250" } });
	const second = page.takeBoxes(first.waiting, first.waiting_seen, true);
	assert.deepEqual([second.sending, second.seen], [{ product: { brand: "B" } }, { product: { brand: "" } }]);
	assert.deepEqual(second.waiting, { details: { volts: "1,250" } });
	assert.equal(page.takeBoxes(second.waiting, second.waiting_seen, true).count, 1);
});

test("a refusal is told apart from a lost connection", () => {
	assert.equal(page.refused({ exc_type: "ValidationError" }), true);
	assert.equal(page.refused({ status: 403 }), true);
	assert.equal(page.refused({ status: 0 }), false);
	assert.equal(page.refused({ status: 502 }), false);
	assert.equal(page.refused(undefined), false);
});
