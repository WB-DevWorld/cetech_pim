// The simple page is one script in several files (tests/js/support/pim_home_page.js). In one script a name
// used twice, or a file nobody puts in, goes wrong without a word, so both are looked for here.

const test = require("node:test");
const assert = require("node:assert");
const fs = require("fs");
const path = require("path");

const { folder, main, INCLUDE, source } = require("./support/pim_home_page.js").files;

const script = fs.readFileSync(main, "utf8");
const included = [...script.matchAll(INCLUDE)].map((match) => path.basename(match[1]));
const beside = fs.readdirSync(folder).filter((file) => file.endsWith(".js") && file !== path.basename(main));
const read = (file) => fs.readFileSync(path.join(folder, file), "utf8");
const twice = (names) => names.filter((name, at) => names.indexOf(name) !== at);

test("every file beside the page is put in once, and nothing is left to put in", () => {
	assert.deepStrictEqual([...included].sort(), beside.sort());
	assert.ok(!source().includes("{% include"));
});

test("the files that need the open page are put in inside start()", () => {
	const inside = script.indexOf("function start(wrapper, scope)");
	assert.ok(inside > 0);
	for (const match of script.matchAll(INCLUDE)) {
		assert.strictEqual(match.index > inside, match[1].endsWith("_acts.js"), match[1]);
	}
});

test("no name is used twice across the files", () => {
	const names = (text, tabs) => [...text.matchAll(new RegExp(`^\\t{${tabs}}(?:async )?(?:function|var|let|const) (\\w+)`, "gm"))].map((match) => match[1]);
	const at = script.indexOf("function start(wrapper, scope)");
	const pure = included.filter((file) => !file.endsWith("_acts.js"));
	const acting = included.filter((file) => file.endsWith("_acts.js"));
	const page = names(script.slice(0, at), 1).concat("start", ...pure.map((file) => names(read(file), 0)));
	const open = names(script.slice(at), 2).concat(...acting.map((file) => names(read(file), 0)));
	assert.ok(page.length > 100 && open.length > 50);
	assert.deepStrictEqual(twice(page), []);
	assert.deepStrictEqual(twice(open), []);
	// A name of start() would hide the page's own one from every file inside it.
	assert.deepStrictEqual(open.filter((name) => page.includes(name)), []);
});

test("no button and no form is answered in two files", () => {
	for (const kind of ["acts", "forms"]) {
		const own = script.match(new RegExp(`\\n\\t\\tvar ${kind} = {([\\s\\S]*?)};`))[1].replace(/^\t\t/gm, "");
		const added = beside.flatMap((file) => [...read(file).matchAll(new RegExp(`^Object\\.assign\\(${kind}, {\\n([\\s\\S]*?)^}\\);`, "gm"))].map((match) => match[1]));
		const keys = [own, ...added].flatMap((text) => [...text.matchAll(/^\t(?:"([\w-]+)"|(\w+)): /gm)].map((match) => match[1] || match[2]));
		assert.ok(keys.length > 5, kind);
		assert.deepStrictEqual(twice(keys), []);
	}
});
