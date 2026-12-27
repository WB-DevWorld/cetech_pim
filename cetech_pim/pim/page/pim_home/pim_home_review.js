// Checking a product: the next step, the page as a customer reads it, the shops, and stopping a sale.
// Included in pim_home.js, which holds the names used here and says how the page is put together.

// ---- Is it in the shop? ------------------------------------------------------------------

// What the store apps say (services/in_shops.py). A draft that no shop has yet needs no such line.
function inShopsHtml(p) {
	var rows = p.in_shops || [];
	var reached = rows.some(function (row) {
		return row.tone !== "gray" && row.key !== "not_listed" && row.key !== "not_sent";
	});
	var stopped = p.selling && (p.selling.stopped || p.selling.retired);
	if (!rows.length || (p.can_edit && !reached && !stopped)) return "";
	return (
		'<section class="pim-part pim-read" data-key="in-shops"><h2>' +
		esc(t("Is it in the shop?")) +
		'</h2><ul class="pim-lines pim-in-shops">' +
		rows
			.map(function (row) {
				return (
					"<li><strong>" + esc(row.title) + "</strong> " + pill(row) +
					(row.note ? '<p class="pim-muted">' + esc(row.note) + "</p>" : "") + "</li>"
				);
			})
			.join("") +
		"</ul></section>"
	);
}

// ---- Stop selling this (D64) --------------------------------------------------------------

function stoppedHtml(p) {
	var selling = p.selling || {};
	if (!selling.stopped && !selling.retired) return "";
	var html = '<div class="pim-note" data-key="stopped"><strong>';
	if (selling.stopped) {
		html += esc(selling.by ? t("Not sold online. {0} stopped it on {1}.", [selling.by, selling.on]) : t("Not sold online.")) + "</strong>";
		if (selling.reason) html += "<p>" + esc(selling.reason).replace(/\n/g, "<br>") + "</p>";
	} else html += esc(t("Not sold online.")) + "</strong>";
	if (selling.retired) {
		html +=
			"<p>" +
			esc(t("Its Lifecycle Status is {0}. To sell it online again, a PIM Manager opens it for changes and sets Lifecycle Status to Active on the full form.", [t(selling.retired)])) +
			"</p>";
	}
	html += '<p class="pim-muted">' + esc(t("The shop till can still sell it.")) + "</p>";
	if (selling.can_sell_again) html += '<button class="pim-btn" data-act="sell-again">' + esc(t("Sell it again")) + "</button>";
	return html + "</div>";
}

function stopHtml(p) {
	return p.selling && p.selling.can_stop ? '<button class="pim-btn wide" data-act="stop-selling">' + esc(t("Stop selling this")) + "</button>" : "";
}

// The one thing to do next, on the side on a wide screen and at the foot on a phone.
function nextHtml(view) {
	return stepHtml(view) + afterHtml(view) + stopHtml(view.product);
}

// What waits next: after a check a product, or the words of one for a shop or a place. After sending,
// the next product of the list the person works through.
function afterWords(after) {
	if (after.list) return t("Next: {0}", [after.product_name]);
	return after.words_for ? t("Next to check: {0}, the words for {1}", [after.product_name, after.label]) : t("Next to check: {0}", [after.product_name]);
}

function afterGo(after) {
	return 'data-go="product" data-name="' + esc(after.name) + '"' + (after.words_for || after.step ? ' data-route="' + esc(JSON.stringify(rowRoute(Object.assign({ step: true }, after)))) + '"' : "");
}

// After a check, or after sending: straight on to the next one waiting.
function afterHtml(view, plain) {
	if (view.after === undefined) return "";
	return view.after
		? '<button class="pim-btn' +
				(plain ? "" : " primary") +
				' wide" ' +
				afterGo(view.after) +
				">" +
				esc(afterWords(view.after)) +
				"</button>" +
				(view.after.list ? '<p class="pim-help">' + esc(t("Still open in “{0}”: {1}", [view.after.list, view.after.count])) + "</p>" : "")
		: '<button class="pim-btn wide" data-go="home">' + esc(plain ? t("Back to your work") : t("Nothing else is waiting. Back to your work")) + "</button>";
}

function stepHtml(view) {
	var p = view.product;
	var html = "";
	if (p.can_edit || p.can_send) {
		if (p.left.length) {
			html += "<h2>" + esc(p.left.length === 1 ? t("1 thing left") : t("{0} things left", [p.left.length])) + "</h2>" + needList(inOrder(p, p.left));
		} else if (p.later.length) {
			html += "<h2>" + esc(t("Nearly done")) + '</h2><p class="pim-muted">' + esc(t("It cannot be sold until this is done too:")) + "</p>" + needList(inOrder(p, p.later));
		} else html += "<h2>" + esc(t("Everything is filled in")) + "</h2>";
		if ((p.worth || []).length && !p.left.length) {
			html += '<p class="pim-muted">' + esc(t("Easier now than after the check. It holds nothing up:")) + "</p>" + needList(p.worth);
		}
		if (p.can_send) {
			var todo = inOrder(p, p.left)[0] || inOrder(p, p.later)[0];
			if (todo) html += '<button class="pim-btn primary big wide" data-act="next">' + esc(t("Next: {0}", [todo.text])) + "</button>";
			if (!p.left.length) {
				html +=
					'<button class="pim-btn big wide' +
					(todo ? "" : " primary") +
					'" data-act="send">' +
					esc(todo ? t("Send for checking now") : t("Send for checking")) +
					'</button><p class="pim-help">' +
					esc(t("Somebody else checks it: {0}.", [whoChecks(p, "check")])) +
					"</p>";
			}
		} else html += '<p class="pim-muted">' + esc(t("A PIM Editor sends it for checking.")) + "</p>";
	} else if (p.can_pass) {
		html +=
			"<h2>" +
			esc(p.passes_to === "Approved" ? t("Is it right?") : t("Would you buy from this page?")) +
			'</h2><p class="pim-muted">' +
			esc(t("Look at the pictures, the words, the details and the versions.")) +
			"</p>" +
			worthHtml(p) +
			'<div class="pim-pair"><button class="pim-btn primary big" data-act="pass">' +
			esc(p.passes_to === "Approved" ? t("Approve") : t("Looks right")) +
			"</button>" +
			(p.can_send_back ? '<button class="pim-btn big" data-act="back">' + esc(t("Send back")) + "</button>" : "") +
			"</div>" +
			(p.passes_to === "Approved" && p.approving_readies
				? '<p class="pim-help">' + esc(t("Approving also makes it ready for the shops.")) + "</p>"
				: "");
	} else if (p.own_submission) {
		html += "<h2>" + esc(p.stage.label) + '</h2><p class="pim-muted">' + esc(t("You sent this one yourself, so someone else checks it: {0}.", [whoChecks(p, p.stage.key)])) + "</p>";
		if (p.can_send_back) html += '<button class="pim-btn wide" data-act="back">' + esc(t("Take it back")) + "</button>";
	} else if (p.stage.key === "check" || p.stage.key === "approve") {
		html +=
			"<h2>" +
			esc(p.stage.label) +
			'</h2><p class="pim-muted">' +
			esc(p.stage.key === "check" ? t("It is with {0}. Nothing for you to do.", [whoChecks(p, "check")]) : t("It is with {0} for approval. Nothing for you to do.", [whoChecks(p, "approve")])) +
			"</p>";
		if (p.can_send_back) html += '<button class="pim-btn wide" data-act="back">' + esc(t("Send back")) + "</button>";
	} else {
		html += "<h2>" + esc(p.stage.label) + "</h2>";
		if (p.shop_copies && p.shop_copies.approved > p.shop_copies.ready) {
			html +=
				'<p class="pim-muted">' +
				esc(t("The shops have not got this approved version yet.")) +
				"</p>" +
				whyHtml(p.shop_copies.why) +
				'<button class="pim-btn primary big wide" data-act="shops">' +
				esc(t("Make it ready for the shops")) +
				"</button>";
		} else if (p.shop_copies && p.shop_copies.approved) {
			html += '<p class="pim-muted">' + esc(t("It is ready for the shops to take.")) + "</p>";
		} else if (p.shop_copies) {
			html += '<p class="pim-muted">' + esc(t("It is not offered in any place yet.")) + "</p>";
		}
		if (p.can_reopen) html += '<button class="pim-btn wide" data-act="reopen">' + esc(t("Make changes")) + "</button>";
		else if (p.stage.key === "sent_back" || p.stage.key === "draft") {
			html += '<p class="pim-muted">' + esc(t("A PIM Editor finishes it and sends it for checking.")) + "</p>";
		} else if (!p.shop_copies) html += '<p class="pim-muted">' + esc(t("To change it, ask a PIM Manager to open it again.")) + "</p>";
	}
	return html;
}

// For the person who checks: what is empty but stops nothing. The product is closed, so these are words, not links.
function worthHtml(p) {
	if (!(p.worth || []).length) return "";
	return '<p class="pim-muted">' + esc(t("Not filled in. It stops nothing; send it back if it should be there:")) + "</p>" + wordList(p.worth.map((row) => row.text));
}

// Why an approved product could not be made ready for the shops.
function whyHtml(reasons) {
	return (reasons || []).length ? "<p>" + esc(t("What stands in the way:")) + "</p>" + wordList(reasons) : "";
}

function whoChecks(p, stage) {
	var names = p.checkers || [];
	return names.length ? names.join(t(" or ")) : stage === "approve" ? t("a PIM Manager") : t("a PIM Reviewer");
}

// Who approves after whoever checks has passed it on. `checkers` are the people it is with now, so
// they are never the answer to this; without names it is the role.
function whoApproves(p) {
	var names = p.approvers || [];
	return names.length ? names.join(t(" or ")) : t("a PIM Manager");
}

function needList(rows) {
	return (
		'<ul class="pim-needs">' +
		rows
			.map(function (row) {
				return '<li><button class="pim-btn link" data-act="open" data-part="' + esc(row.part) + '">' + esc(row.text) + "</button></li>";
			})
			.join("") +
		"</ul>"
	);
}

// For whoever checks, approves or only looks: the product as a customer reads it, all at once.
// Each piece is also shown on its own, in the stage of the page it belongs to (pim_home_path.js).
function readHtml(view) {
	return readPageHtml(view) + readWordsHtml(view) + readFactsHtml(view) + readVersionsHtml(view) + readPlacesHtml(view) + readShopsHtml(view) + readGoesHtml(view) + readPacksHtml(view) + readPricesHtml(view);
}

// The pictures and the words as a customer reads them; `wordsOnly` leaves the pictures out.
function readPageHtml(view, wordsOnly) {
	var p = view.product;
	var html = '<section class="pim-part pim-read">' + (wordsOnly ? "" : p.pictures.length ? pictureStrip(p) : '<p class="pim-muted">' + esc(t("No pictures.")) + "</p>");
	html += "<h2>" + esc(p.text.title || p.product_name) + '</h2><div class="pim-lead">' + (p.text.short_html || "<p>" + esc(p.text.short_description) + "</p>") + "</div>";
	if ((p.text.features || []).length) {
		html += '<ul class="pim-features">';
		p.text.features.forEach(function (feature) {
			html += "<li>" + esc(feature) + "</li>";
		});
		html += "</ul>";
	}
	return html + '<div class="pim-formatted">' + p.text.long_html + "</div></section>";
}

function readWordsHtml(view) {
	return '<section class="pim-part pim-read" data-key="words"><h2>' + esc(t("Words for other languages and places")) + "</h2>" + wordsForHtml(view) + (view.local ? localHtml(view) : "") + "</section>";
}

function readFactsHtml(view) {
	var p = view.product;
	var facts = [
		[t("Category"), p.category_name],
		[t("Brand"), p.brand],
		[t("Kind of product"), p.family_name],
		[t("Maker's model number"), p.manufacturer_model],
	].concat(
		p.details.map(function (detail) {
			return [detail.label, detail.shown, detail.said_by];
		})
	);
	var html = '<section class="pim-part pim-read"><h2>' + esc(t("Details")) + '</h2><dl class="pim-facts">';
	facts.forEach(function (fact) {
		if (fact[1]) html += "<div><dt>" + esc(fact[0]) + "</dt><dd>" + esc(fact[1]) + saidBy(fact[2]) + "</dd></div>";
	});
	if (p.google && (p.google.path || p.google.note)) html += "<div><dt>" + esc(t("Google's category")) + "</dt><dd>" + googleHtml(p) + "</dd></div>";
	return html + "</dl></section>";
}

function readVersionsHtml(view) {
	return '<section class="pim-part pim-read"><h2>' + esc(view.product.differs_by.length ? t("Sizes, colours and stock") : t("Stock item")) + "</h2>" + versionsHtml(view) + "</section>";
}

// How it is stocked, packed and priced, for the stage of the general details.
function readStockHtml(view) {
	return readVersionsHtml(view) + readPacksHtml(view) + readPricesHtml(view);
}

function readPlacesHtml(view) {
	var on = view.product.places.filter(function (place) {
		return place.on;
	});
	var html = '<section class="pim-part pim-read"><h2>' + esc(t("Where it is sold")) + "</h2><p>";
	html += on.length
		? on
				.map(function (place) {
					return '<span class="pim-tag">' + esc(place.label) + "</span>";
				})
				.join("")
		: '<span class="pim-muted">' + esc(t("Nowhere yet")) + "</span>";
	return html + "</p></section>";
}

function readShopsHtml(view) {
	var p = view.product;
	if (!(p.shops && p.shops.rows.length && p.shops.files.length)) return "";
	var mine = pathOn(view) && view.step === "pictures" ? picturesShop(view) : null;
	return '<section class="pim-part pim-read" data-key="shops"><h2>' + esc(t("Pictures in each shop")) + "</h2>" + shopsHtml(p, mine ? mine.shop : "", (view.kept || {})["other-shops"]) + "</section>";
}

function readGoesHtml(view) {
	var p = view.product;
	if (!(p.goes_with && (p.goes_with.rows.length || p.goes_with.can_choose))) return "";
	return '<section class="pim-part pim-read" data-key="goes_with"><h2>' + esc(t("Goes well with")) + "</h2>" + goesWithHtml(p) + "</section>";
}

function readPacksHtml(view) {
	if (!(view.packs && view.packs.rows.length)) return "";
	return '<section class="pim-part pim-read"><h2>' + esc(t("Packed size and weight")) + "</h2>" + packsHtml(view) + "</section>";
}

function readPricesHtml(view) {
	if (!(view.prices && view.prices.rows.length)) return "";
	return '<section class="pim-part pim-read"><h2>' + esc(t("Selling price")) + "</h2>" + pricesHtml(view) + "</section>";
}
