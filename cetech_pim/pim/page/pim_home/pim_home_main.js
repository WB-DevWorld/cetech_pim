// The one dark button of a step (D81 point 15). Included in pim_home.js, which holds the names used
// here and says how the page is put together.
//
// A step shows many buttons and one of them is the next thing to do. Which one is decided here and
// nowhere else, from the step's own to-do list: first what the step still needs, then the way on.
// Every other button of the page is drawn plain, whatever the part it stands in says of itself, so
// two dark buttons can never stand on one page, and a new button does not become a second one.
//
// It decides what is dark and nothing else: every button does what it did, and may be pressed.

// The way on, at the foot of the step (pim_home_path.js). A step without a task of its own button
// has it there: "Next: …" while something is open, and the next step's name after that.
var MAIN_ON = "pim-stage-on";

// The first thing the step still needs. What is only advised, and the press that ends Step 2, are
// not needs: the press is the way on.
function mainNeeds(view) {
	return pathToDo(view, view.step).filter(function (row) {
		return !row.done && !row.maybe && !row.ends;
	});
}

// The words that single out the dark button in the page, or "" where nothing is to be pressed now:
// something is being read, or the AI is at work.
function mainButton(view) {
	var p = view.product;
	var writes = p.can_edit || (view.step === "words" && shopMayWrite(view));
	if (view.step === "publish") return null;
	// Whoever checks or approves has their question on "Review and publish", and only there.
	if (!writes) return p.can_pass || view.step === "pictures" ? MAIN_ON : "";
	return { source: mainOfSource, general: mainOfGeneral, words: mainOfWords, pictures: mainOfPictures }[view.step](view);
}

function mainOfSource(view) {
	var s = view.source;
	// Customers wait for goods that nobody has bought yet: there is nothing to photograph.
	if (askedNotHere(view)) return MAIN_ON;
	if (!view.product.pictures.length) return view.open === "photos" ? 'data-main="files"' : MAIN_ON;
	if (!s) return "";
	if (s.reading.state === "reading") return "";
	if (view.source_choosing && s.sources.length) return 'data-act="source-read"';
	if (s.checked || !s.can_change) return MAIN_ON;
	if (s.name) return 'data-act="source-check"';
	if (s.notes) return 'data-act="source-together"';
	return s.reads && !view.source_choosing ? 'data-act="source-choose"' : 'data-act="source-edit"';
}

function mainOfGeneral(view) {
	var p = view.product;
	if (view.open === "basics" && p.category_idea && !p.primary_category) return 'data-act="use-category"';
	if (view.open === "basics" && p.google && (p.google.can_decide || p.google.can_confirm)) return 'data-act="google-confirm"';
	if (view.open === "versions") {
		if (view.packing) return 'data-main="pack"';
		// The press at the foot saves what is put in here as well, so this part's own button is the
		// dark one only while another version is being added, or something else is still open.
		var filled = pendingVersions(view).length && !versionsLack(view).length;
		if (filled && (view.adding || p.versions.length || mainNeeds(view).length)) return 'data-act="save-versions"';
	}
	return MAIN_ON;
}

// The shop to begin with: one that was sent back, one that sells the product and has no words of its
// own, one whose words are begun, and else the first the product can be sold in.
function mainShop(view) {
	var rows = ((view.shops || {}).shops || []).filter(function (row) {
		return !row.not_here;
	});
	function first(is) {
		return rows.filter(is)[0];
	}
	function at(stage) {
		return function (row) {
			return row.texts.some(function (text) {
				return text.stage.key === stage;
			});
		};
	}
	return (
		first(at("sent_back")) ||
		first(function (row) {
			return row.on && !row.texts.length;
		}) ||
		first(at("draft")) ||
		rows[0] ||
		null
	);
}

// The market to begin with, by its place in the answer: the one the shop starts in, else the first.
function mainMarket(view) {
	if (!view.market || !view.dest) return null;
	var rows = wordsRowsFor(view.market, { shop: view.dest.shop, all: view.market_all }).rows;
	var hinted = rows.filter(function (item) {
		return item.row.hint;
	});
	return hinted[0] || rows[0] || null;
}

function mainOfWords(view) {
	if (view.local && view.local.can_approve && !view.market_open) return 'data-act="local-approve"';
	if (view.local && view.local.can_confirm && !view.market_open) return 'data-act="local-still-right"';
	var at = shopAt(view);
	if (!view.shops && !at) return view.shops_failed ? 'data-act="shops-again"' : "";
	if (!at) {
		var shop = pathDone(view, "words") ? null : mainShop(view);
		return shop ? 'data-act="shop-pick" data-shop="' + esc(shop.value) + '"' : MAIN_ON;
	}
	if (!at.known || view.market_open) {
		var market = mainMarket(view);
		return market ? 'data-act="market-pick" data-index="' + market.index + '"' : view.market ? MAIN_ON : "";
	}
	var need = mainNeeds(view)[0];
	return need && need.part === "dest" ? 'data-act="shop-sell"' : MAIN_ON;
}

function mainOfPictures(view) {
	var p = view.product;
	if (view.open === "pictures") {
		if (!p.pictures.length) return 'data-main="files"';
		if (view.refine_choosing) return 'data-act="refine-start"';
		if (((p.white_backgrounds || {}).copies || []).length) return 'data-act="white-choose"';
		if (((p.refine || {}).results || []).length) return view.refine_again ? 'data-act="refine-again"' : 'data-act="refine-decide"';
	}
	return MAIN_ON;
}

// The page with exactly that button dark, and every other one plain.
function oneDark(html, main) {
	if (main === null) return html;
	var given = false;
	return html.replace(/<(?:button|label|a)\b[^>]*\bclass="pim-btn[^>]*>/g, function (tag) {
		var plain = tag.replace(/(class="[^"]*?) primary\b/, "$1");
		if (given || !main || plain.indexOf(main) === -1) return plain;
		given = true;
		return plain.replace(/class="pim-btn\b/, 'class="pim-btn primary');
	});
}
