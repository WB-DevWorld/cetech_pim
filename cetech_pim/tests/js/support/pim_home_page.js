// The simple page as the browser gets it: pim_home.js with the files of each job put in where it
// names them, as Frappe does on the server (`frappe.model.utils.render_include`).

const fs = require("fs");
const Module = require("module");
const path = require("path");

const app = path.join(__dirname, "..", "..", "..", "..");
const folder = path.join(app, "cetech_pim", "pim", "page", "pim_home");
const main = path.join(folder, "pim_home.js");
const INCLUDE = /{% include\s['"](.*)['"]\s%}/g;

function source() {
	return fs.readFileSync(main, "utf8").replace(INCLUDE, (line, file) => fs.readFileSync(path.join(app, file), "utf8"));
}

function load() {
	const page = new Module(main, module);
	page.filename = main;
	page._compile(source(), main);
	return page.exports;
}

module.exports = load();
Object.defineProperty(module.exports, "files", { value: { folder, main, INCLUDE, source } });
