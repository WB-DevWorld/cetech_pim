const test = require("node:test");
const assert = require("node:assert");
const editor = require("../../public/js/pim_text_editor.js");
const page = require("../../pim/page/pim_home/pim_home.js");

test("the counter counts what a customer reads, as the server does", () => {
	assert.equal(editor.count("  A steel \n\n hammer\u200b "), 14);
	assert.equal(editor.count(""), 0);
});

test("the counter says too long, short and good", () => {
	assert.deepEqual(editor.counter(240, 50, 220), { tone: "over", text: "240 of 220 characters. 20 too many" });
	assert.equal(editor.counter(20, 50, 220).tone, "low");
	assert.equal(editor.counter(120, 50, 220).tone, "good");
	assert.equal(editor.counter(0, 50, 220).text, "0 of 220 characters");
});

test("header cells and page titles become what the editor can hold", () => {
	assert.equal(editor.toEditor('<h1>A</h1><h5>b</h5><th scope="col">Size</th>'), '<h2>A</h2><h3>b</h3><td scope="col"><strong>Size</strong></td>');
	assert.equal(editor.toEditor("<thead><tr><td>x</td></tr></thead>"), "<thead><tr><td>x</td></tr></thead>");
});

test("a text the editor would spoil is known before it is opened", () => {
	assert.deepEqual(editor.wouldLose('<td colspan="2">x</td><img src="https://a.b/c.jpg">'), ["joined table cells", "a picture"]);
	assert.deepEqual(editor.wouldLose('<td colspan="1">x</td><p>y</p>'), []);
});

test("a pasted picture is refused, words with a picture in them are not", () => {
	const data = (html) => ({ files: [{ type: "image/png" }], getData: () => html });
	assert.equal(editor.picturesIn(data('<meta charset="utf-8"><img src="x">')), true);
	assert.equal(editor.picturesIn(data("<p>Words</p><img>")), false);
	assert.equal(editor.picturesIn({ files: [], getData: () => "" }), false);
});

test("the words part has both editors, key features and the Google result, and writes text as text", () => {
	const bad = '<img src=x onerror="1">';
	const html = page.partBody(
		{
			product: {
				product_name: "Hammer",
				text: {
					title: "Hammer",
					short_description: bad,
					long_html: "<p>x</p>",
					features: [bad],
					seo_title: "",
					meta_description: "",
					limits: { short: 220, long: 5000 },
					advice: [{ box: "short_description", text: bad }],
				},
			},
		},
		"words"
	);
	assert.match(html, /data-box-html="text.short_html"/);
	assert.match(html, /data-box-html="text.long_html"/);
	assert.match(html, /data-box="text.features"/);
	assert.match(html, /pim-google/);
	assert.doesNotMatch(html, /<img src=x/);
});
