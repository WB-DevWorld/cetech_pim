// Walk helper: drives the local pilot site as one of the three pilot logins.
// Passwords come from the environment only.
const { chromium } = require("playwright-core");
const fs = require("fs");
const path = require("path");

const BASE = process.env.PILOT_BASE || "http://localhost:8090";
const OUT = process.env.WALK_OUT;
if (!OUT) throw new Error("Set WALK_OUT to the screenshot folder");
fs.mkdirSync(OUT, { recursive: true });

const USERS = {
	editor: ["pilot.editor@cetech-pilot.test", "PILOT_EDITOR_PASSWORD"],
	reviewer: ["pilot.reviewer@cetech-pilot.test", "PILOT_REVIEWER_PASSWORD"],
	manager: ["pilot.manager@cetech-pilot.test", "PILOT_MANAGER_PASSWORD"],
	admin: ["Administrator", "PILOT_ADMIN_PASSWORD"],
};

const notes = [];
function note(role, text) {
	const line = `[${role}] ${text}`;
	notes.push(line);
	console.log(line);
}

async function open(role) {
	const [user, key] = USERS[role];
	const pwd = process.env[key];
	if (!pwd) throw new Error(`Set ${key}`);
	const browser = await chromium.launch({ channel: "msedge", headless: true });
	const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, baseURL: BASE });
	const page = await context.newPage();
	page.role = role;
	page.on("console", (m) => {
		if (m.type() === "error" && !/socket\.io|WebSocket|favicon/.test(m.text())) note(role, "console error: " + m.text().slice(0, 300));
	});
	page.on("response", async (r) => {
		if (r.status() >= 400 && !/socket\.io|favicon/.test(r.url())) {
			let body = "";
			try {
				body = (await r.text()).slice(0, 400);
			} catch (e) {}
			note(role, `HTTP ${r.status()} ${r.request().method()} ${r.url().replace(BASE, "").slice(0, 140)} ${body.replace(/\s+/g, " ")}`);
		}
	});
	await page.goto("/login");
	await page.fill("#login_email", user);
	await page.fill("#login_password", pwd);
	await page.press("#login_password", "Enter");
	await page.waitForURL(/\/(desk|app)/, { timeout: 30000 });
	await settle(page);
	return { browser, page };
}

async function settle(page, ms = 600) {
	await page.waitForLoadState("networkidle", { timeout: 20000 }).catch(() => {});
	await page.waitForFunction(() => !window.frappe || !frappe.request || !frappe.request.ajax_count, null, { timeout: 20000 }).catch(() => {});
	await page.waitForTimeout(ms);
}

let counter = 0;
async function shot(page, name, opts = {}) {
	counter += 1;
	const prefix = process.env.WALK_PREFIX || "";
	const file = path.join(OUT, `${prefix}${String(counter).padStart(2, "0")}_${page.role}_${name}.png`);
	await page.screenshot({ path: file, fullPage: !!opts.full });
	console.log("shot " + path.basename(file));
	return file;
}

// Text of any open message dialog or red/orange toast, then close dialogs.
async function messages(page, close = true) {
	const texts = await page.evaluate(() => {
		const out = [];
		document.querySelectorAll(".modal.show .modal-content").forEach((m) => {
			const title = (m.querySelector(".modal-title") || {}).innerText || "";
			const body = (m.querySelector(".modal-body") || {}).innerText || "";
			out.push(`dialog "${title.trim()}": ${body.trim().replace(/\s+/g, " ").slice(0, 600)}`);
		});
		document.querySelectorAll("#alert-container .alert, .desk-alert").forEach((a) => out.push("toast: " + a.innerText.trim().replace(/\s+/g, " ").slice(0, 300)));
		return out;
	});
	texts.forEach((t) => note(page.role, t));
	if (close) {
		await page.evaluate(() => {
			document.querySelectorAll(".modal.show .btn-modal-close, .modal.show .modal-header .close").forEach((b) => b.click());
		});
		await page.waitForTimeout(300);
	}
	return texts;
}

async function go(page, route) {
	await page.goto(route);
	await settle(page, 900);
}

// What the open form allows: workflow actions, primary button, read-only state.
async function formState(page) {
	return page.evaluate(() => {
		const f = window.cur_frm;
		if (!f) return { form: false, title: document.title, text: (document.querySelector(".page-container:not([style*='display: none']) .layout-main") || document.body).innerText.slice(0, 300) };
		const actions = [...document.querySelectorAll(".page-container:not([style*='display: none']) .actions-btn-group .dropdown-item, .page-container:not([style*='display: none']) .actions-btn-group li a")].map((a) => a.innerText.trim()).filter(Boolean);
		const primary = [...document.querySelectorAll(".page-container:not([style*='display: none']) .page-actions .primary-action")].filter((b) => b.offsetParent).map((b) => b.innerText.trim());
		const custom = [...document.querySelectorAll(".page-container:not([style*='display: none']) .page-actions .custom-actions .btn, .page-container:not([style*='display: none']) .inner-group-button .btn")].filter((b) => b.offsetParent).map((b) => b.innerText.trim());
		return {
			form: true,
			doctype: f.doctype,
			name: f.docname,
			isNew: f.is_new(),
			dirty: f.is_dirty(),
			canWrite: f.perm && f.perm[0] ? !!f.perm[0].write : null,
			readOnly: f.read_only || false,
			state: f.doc.editorial_state || null,
			indicator: (document.querySelector(".page-container:not([style*='display: none']) .indicator-pill") || {}).innerText,
			workflowActions: [...new Set(actions)],
			primary,
			custom,
		};
	});
}

// Type into a field the way a person would. Falls back to the form's own set_value
// for field types that cannot sensibly be typed (tables, editors).
async function setField(page, fieldname, value, opts = {}) {
	const info = await page.evaluate((fn) => {
		const f = cur_frm.fields_dict[fn];
		if (!f) return null;
		return { type: f.df.fieldtype, ro: !!f.df.read_only || f.disp_status === "Read", hidden: f.disp_status === "None" };
	}, fieldname);
	if (!info) throw new Error("no field " + fieldname);
	if (info.hidden || info.ro) {
		note(page.role, `field ${fieldname} is ${info.hidden ? "hidden" : "read-only"} for this user; cannot enter "${value}"`);
		return false;
	}
	const sel = `.page-container:not([style*='display: none']) .frappe-control[data-fieldname="${fieldname}"]`;
	const t = info.type;
	if (t === "Link") {
		const input = page.locator(`${sel} input`).first();
		await input.scrollIntoViewIfNeeded();
		await input.click();
		await input.fill("");
		await input.pressSequentially(String(opts.search || value), { delay: 15 });
		await page.waitForTimeout(900);
		await settle(page, 300);
		const options = await page.evaluate((s) => {
			const ul = document.querySelector(`${s} ul[role="listbox"]`);
			return ul ? [...ul.querySelectorAll('[role="option"]')].map((li) => li.innerText.trim().replace(/\s+/g, " ")) : [];
		}, sel);
		const wanted = options.findIndex((o) => o.toLowerCase().includes(String(value).toLowerCase()) && !/create a new|advanced search|filters applied/i.test(o));
		if (wanted < 0) {
			note(page.role, `link ${fieldname}: "${value}" not offered. Offered: ${JSON.stringify(options.slice(0, 6))}`);
			await input.fill("");
			await input.press("Escape");
			await page.locator(".page-head .title-text, .page-title").first().click({ force: true }).catch(() => {});
			return false;
		}
		await page.locator(`${sel} ul[role="listbox"] [role="option"]`).nth(wanted).click();
		await settle(page, 400);
		return true;
	}
	if (t === "Select") {
		await page.locator(`${sel} select`).first().selectOption({ label: String(value) });
	} else if (t === "Check") {
		const cb = page.locator(`${sel} input[type=checkbox]`).first();
		if ((await cb.isChecked()) !== !!value) await cb.click({ force: true });
	} else if (["Data", "Int", "Float", "Small Text", "Text", "Long Text"].includes(t)) {
		const input = page.locator(`${sel} input, ${sel} textarea`).first();
		await input.scrollIntoViewIfNeeded();
		await input.fill(String(value));
		await input.evaluate((el) => { el.dispatchEvent(new Event("change", { bubbles: true })); el.blur(); });
	} else {
		await page.evaluate(([fn, v]) => cur_frm.set_value(fn, v), [fieldname, value]);
	}
	await settle(page, 250);
	return true;
}

async function save(page) {
	await page.keyboard.press("Control+s");
	await settle(page, 1200);
	const msgs = await messages(page, false);
	const st = await formState(page);
	return { msgs, st };
}

async function clickWorkflow(page, action) {
	const group = page.locator(".page-container:not([style*='display: none']) .actions-btn-group").first();
	if (!(await group.isVisible().catch(() => false))) {
		note(page.role, `no Actions menu on this form; wanted "${action}"`);
		return false;
	}
	await group.locator("> button").first().click();
	await page.waitForTimeout(600);
	let item = page.getByRole("menuitem", { name: action, exact: true }).first();
	if (!(await item.isVisible().catch(() => false))) item = page.getByText(action, { exact: true }).locator("visible=true").last();
	if (!(await item.isVisible().catch(() => false))) {
		const listed = await page.evaluate(() => [...document.querySelectorAll('[role="menuitem"]')].filter((e) => e.offsetParent).map((e) => e.innerText.trim()));
		note(page.role, `action "${action}" is not offered. Menu shows: ${JSON.stringify(listed)}`);
		await page.keyboard.press("Escape");
		return false;
	}
	await item.click();
	await settle(page, 1800);
	return true;
}

function finish() {
	const prefix = process.env.WALK_PREFIX || "";
	fs.writeFileSync(path.join(OUT, `${prefix}notes.txt`), notes.join("\n") + "\n");
}

module.exports = { open, settle, shot, messages, go, formState, setField, save, clickWorkflow, note, finish, BASE, OUT };
