// The pieces every simple page is built from: words, icons, boxes and buttons.
// Included in pim_home.js, which holds the names used here and says how the page is put together.

function t(text, values) {
	var out = typeof root.__ === "function" ? root.__(text) : text;
	(values || []).forEach(function (value, index) {
		out = out.split("{" + index + "}").join(value);
	});
	return out;
}

function esc(text) {
	return String(text === undefined || text === null ? "" : text)
		.replace(/&/g, "&amp;")
		.replace(/</g, "&lt;")
		.replace(/>/g, "&gt;")
		.replace(/"/g, "&quot;")
		.replace(/'/g, "&#39;");
}

// "Lome" finds "Lomé".
function plainLetters(text) {
	return String(text || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
}

function count(number, one, many) {
	return number + " " + t(number === 1 ? one : many);
}

function hasValue(detail) {
	var value = detail.value;
	if (Array.isArray(value)) return value.length > 0;
	return !(value === null || value === undefined || value === "");
}

// ---- Pieces of the page -------------------------------------------------------------------

function pill(stage) {
	return '<span class="pim-pill pim-' + esc(stage.tone) + '">' + esc(stage.label) + "</span>";
}

function thumb(url, big) {
	return url
		? '<img class="pim-thumb' + (big ? " big" : "") + '" loading="lazy" alt="" src="' + esc(url) + '">'
		: '<span class="pim-thumb empty' + (big ? " big" : "") + '" aria-hidden="true">' + icon("picture") + "</span>";
}

var ICONS = {
	picture: '<path d="M4 5h16v14H4z"/><path d="m4 16 5-5 4 4 3-3 4 4"/><circle cx="15.5" cy="9" r="1.2"/>',
	plus: '<path d="M12 5v14M5 12h14"/>',
	tick: '<path d="m5 12.5 4.5 4.5L19 7.5"/>',
	down: '<path d="m6 9 6 6 6-6"/>',
	up: '<path d="m6 15 6-6 6 6"/>',
	right: '<path d="m9 6 6 6-6 6"/>',
	search: '<circle cx="11" cy="11" r="6"/><path d="m20 20-4.5-4.5"/>',
	close: '<path d="M6 6l12 12M18 6 6 18"/>',
};

function icon(name) {
	return (
		'<svg class="pim-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' +
		ICONS[name] +
		"</svg>"
	);
}

// Whether the person may add kinds and choices themselves, or has to ask.
function manages() {
	var roles = (root.frappe && root.frappe.user_roles) || [];
	return roles.indexOf("PIM Manager") !== -1 || roles.indexOf("System Manager") !== -1;
}

function pickHtml(kind, value, label, empty, box, extra) {
	return (
		'<button type="button" class="pim-pick" data-act="pick" data-kind="' +
		esc(kind) +
		'" data-value="' +
		esc(value || "") +
		'"' +
		(box ? ' data-box="' + esc(box) + '"' : "") +
		(extra || "") +
		"><span" +
		(value ? "" : ' class="pim-muted"') +
		">" +
		esc(value ? label || value : empty) +
		"</span>" +
		icon("down") +
		"</button>"
	);
}

function field(label, control, options) {
	var o = options || {};
	return (
		'<div class="pim-field"><label' +
		(o.id ? ' for="' + esc(o.id) + '"' : "") +
		">" +
		esc(label) +
		(o.needed ? ' <span class="pim-need">' + esc(t("needed")) + "</span>" : "") +
		"</label>" +
		control +
		// A hint that depends on what is in the box stands there also while it is empty, so that it can be
		// drawn again when the box is saved (saveLocal in pim_home_words_acts.js).
		(o.instead
			? '<p class="pim-help" data-instead="' + esc(o.instead) + '"' + (o.help ? "" : " hidden") + ">" + esc(o.help || "") + "</p>"
			: o.help
				? '<p class="pim-help">' + esc(o.help) + "</p>"
				: "") +
		"</div>"
	);
}

function input(id, box, value, type, extra) {
	return (
		'<input id="' + esc(id) + '" data-box="' + esc(box) + '" type="' + (type || "text") + '" value="' + esc(value) + '" ' + (extra || "") + ">"
	);
}

// The rows of a window to choose from. Three are no plain choice: the one that says that there are more,
// one that is shown with the reason why it cannot be taken, and a ready-made kind that is not in use yet.
function pickRowsHtml(rows, value) {
	return rows
		.map(function (row, index) {
			if (row.more) return '<p class="pim-muted pim-none">' + esc(row.label) + "</p>";
			return (
				'<button role="option" data-index="' +
				index +
				'"' +
				(row.disabled && !row.ready ? " disabled" : "") +
				' aria-selected="' +
				(row.value === value) +
				'"><strong>' +
				esc(row.label) +
				"</strong>" +
				(row.hint ? '<span class="pim-muted">' + esc(row.hint) + "</span>" : "") +
				"</button>"
			);
		})
		.join("");
}

// At the foot of the window for a category: the way on when the right one is not there.
function missingCategoryHtml() {
	return (
		'<p class="pim-help pim-sheet-foot">' +
		(manages()
			? '<button type="button" class="pim-btn link small" data-missing>' + esc(t("Not here? Add a category")) + "</button>"
			: esc(t("Not here? Do not take a wrong one.")) + ' <button type="button" class="pim-btn link small" data-missing>' + esc(t("Ask a PIM Manager for it")) + "</button>") +
		"</p>"
	);
}

// Under choices: how one that is missing gets there.
function missingChoice(attribute, label, p) {
	if (!p) return "";
	return p.can_add_choices
		? '<button type="button" class="pim-btn link small" data-act="add-choice" data-attribute="' + esc(attribute) + '" data-label="' + esc(label) + '">' + esc(t("Not here? Add a choice")) + "</button>"
		: '<button type="button" class="pim-btn link small" data-act="ask-manager" data-attribute="' + esc(attribute) + '" data-label="' + esc(label) + '">' + esc(t("Not here? Ask a PIM Manager for it")) + "</button>";
}

function has(chosen, value) {
	return chosen.some(function (row) {
		return keyOf(row.value) === keyOf(value);
	});
}

function wordList(rows) {
	return "<ul>" + rows.map((row) => "<li>" + esc(row) + "</li>").join("") + "</ul>";
}
