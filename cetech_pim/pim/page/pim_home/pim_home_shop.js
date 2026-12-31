// Step 3 of a product's page (D81): one shop and market at a time.
//
// The step asks first which shop is being prepared, then which market and language, and only then
// shows what belongs to that one destination: the search phrases its customers type, what they
// read, how the shop delivers the product, and the check of those words. What was answered stays
// in sight as one line with a way to change it. Nothing here refuses anything: the shop, the
// market and the words are checked by the server when they are saved (services/local_text.py).
//
// `view.shops` is the list of shops with their texts (product_path.destinations), `view.dest` the
// shop that was chosen while its market is not known yet, `view.market` what that shop's words can
// be for (local_text.choices), `view.local` the text of the destination, and `view.delivery` what
// the store app says about delivery there. What the buttons do is in pim_home_shop_acts.js.

// Where the page is preparing for, or null while no shop is chosen.
function shopAt(view) {
	var words = view.local;
	if (words && (words.shop || words.place || words.locale)) {
		return {
			shop: words.shop || "",
			shopName: words.shop_name || "",
			place: words.place || "",
			locale: words.locale,
			where: words.where || "",
			language: words.language || words.locale,
			known: true,
		};
	}
	return view.dest ? { shop: view.dest.shop, shopName: view.dest.shopName, place: "", locale: "", where: "", language: "", known: false } : null;
}

// Whether the words on the page are the product's main ones: for no shop and no place, in the main
// language. They are changed on their own once a product is prepared, for a shop with words of its
// own shows those and not these.
function shopIsMain(view) {
	var words = view.local;
	return Boolean(words && !words.shop && !words.place && words.locale === (view.product.words || {}).main_locale);
}

function shopMainWritten(p) {
	return Boolean(pathText(p, "title") && pathText(p, "short") && pathText(p, "long"));
}

// Whoever may write words for a shop works in this step, also on a product that is approved:
// a second shop or market is started without opening the product again.
function shopMayWrite(view) {
	var p = view.product;
	return Boolean(p.can_edit || (p.words || {}).can_copy);
}

// Whether the product can be put on a shop's list: it needs a version with its stock item.
function shopCanList(p) {
	return (p.versions || []).some(function (version) {
		return version.item_code || version.item;
	});
}

function shopRow(view, value) {
	return ((view.shops || {}).shops || []).filter(function (row) {
		return row.value === value;
	})[0];
}

// A market in a few words: "Ghana · English (Ghana)", and every country where no place is named.
function shopMarketWords(at) {
	return (at.where || t("Every country it sells in")) + " · " + at.language;
}

// How many search phrases there are: against the fewest worth having, until there are that many.
function shopPhraseCount(count, fewest) {
	return count < fewest ? t("{0} of {1} search phrases", [count, fewest]) : t("{0} search phrases", [count]);
}

function shopTextWords(text, fewest) {
	return t("{0}: {1}, {2}", [text.label, text.stage.label, shopPhraseCount(text.phrases, fewest)]);
}

// Whether the boxes shown are the product's main words. They are while nothing is written for
// this shop alone, the language is the main one, and the main words are not complete (the first
// shop a product is prepared for gives it its first words) or were sent back. A person can say otherwise.
function shopUsesMain(view) {
	var p = view.product;
	var words = view.local;
	if (!words || !p.can_edit) return false;
	if (shopIsMain(view)) return true;
	if (view.words_own !== undefined && view.words_own !== null) return !view.words_own;
	if (words.boxes.title || words.boxes.short_description || words.boxes.long_description) return false;
	if (words.locale !== (p.words || {}).main_locale) return false;
	// What was sent back is what the reviewer read: the main words. They stand in their boxes, ready
	// to be put right; empty boxes with that text in grey under them made the repair go elsewhere.
	if (p.sent_back && (!p.sent_back.step || p.sent_back.step === "words")) return true;
	return !shopMainWritten(p);
}

// Whether customers of this destination have a title and both descriptions to read.
function shopCopyDone(view) {
	var p = view.product;
	var words = view.local;
	var main = shopMainWritten(p);
	if (!words) return main;
	var own = words.boxes.title && words.boxes.short_description && words.boxes.long_description;
	return Boolean(own || (main && words.locale === (p.words || {}).main_locale));
}

// ---- Which shop, which market ---------------------------------------------------------------

// The companies that sell in one shop, as the store app names them; nothing where it says nothing.
function shopSellers(view, surface) {
	var names = [];
	(view.product.in_shops || []).forEach(function (row) {
		((row.sellers || {})[surface] || []).forEach(function (name) {
			if (names.indexOf(name) === -1) names.push(name);
		});
	});
	return names;
}

function shopRowHtml(view, row) {
	var fewest = view.shops.fewest;
	var may = shopMayWrite(view);
	var lines = [];
	if (row.not_here) lines.push(row.not_here);
	else if (row.texts.length) {
		row.texts.forEach(function (text) {
			lines.push(shopTextWords(text, fewest));
		});
	} else lines.push(row.on ? t("Sold here. It shows the product's main words: nothing is written for this shop yet.") : t("Not prepared yet."));
	var html = '<li class="pim-shop-row"><div class="pim-shop-what"><strong>' + esc(row.label) + "</strong>";
	var sellers = shopSellers(view, row.value);
	if (sellers.length) html += '<span class="pim-muted">' + esc(t("Sold by {0}", [sellers.join(", ")])) + "</span>";
	if (row.start) html += '<span class="pim-muted">' + esc(t("Starts in {0}", [row.start])) + "</span>";
	html += lines
		.map(function (line) {
			return '<span class="pim-shop-line">' + esc(line) + "</span>";
		})
		.join("");
	html += "</div>";
	if (!row.not_here && (may || row.texts.length)) {
		html +=
			'<button type="button" class="pim-btn" data-act="shop-pick" data-shop="' +
			esc(row.value) +
			'" data-label="' +
			esc(row.label) +
			'">' +
			esc(!may ? t("Look at {0}", [row.label]) : row.texts.length ? t("Carry on with {0}", [row.label]) : t("Prepare {0}", [row.label])) +
			"</button>";
	}
	return html + "</li>";
}

// After the shops: the product's main words, once they are written. Until then the first shop that is
// prepared gives them, and a row of their own would ask for the same words twice.
function shopMainRowHtml(view) {
	var p = view.product;
	if (!p.can_edit || !shopMainWritten(p)) return "";
	return (
		'<li class="pim-shop-row"><div class="pim-shop-what"><strong>' +
		esc(t("The product's main words")) +
		'</strong><span class="pim-shop-line">' +
		esc(t("Every shop without words of its own shows them.")) +
		'</span></div><button type="button" class="pim-btn" data-act="shop-main">' +
		esc(t("Change the main words")) +
		"</button></li>"
	);
}

// Where customers go on reading other words than the main ones: approved words of a shop in the same
// language, each with its market.
function shopsWithOwnWords(view) {
	var language = String((view.product.words || {}).main_locale || "").split("-")[0];
	var found = [];
	((view.shops || {}).shops || []).forEach(function (shop) {
		shop.texts.forEach(function (text) {
			if (text.live && text.own_words && text.locale.split("-")[0] === language) found.push(shop.label + " (" + text.label + ")");
		});
	});
	return found;
}

function shopMarketRowsHtml(view) {
	var answer = view.market;
	if (!answer) return '<p class="pim-muted" role="status">' + esc(t("Reading what this shop's words can be for…")) + "</p>";
	var to = { shop: view.dest.shop, all: view.market_all };
	var mine = wordsRowsFor(answer, to);
	var html = '<ul class="pim-shop-rows pim-market-rows">';
	mine.rows.forEach(function (item) {
		var row = item.row;
		var name = row.place ? row.label : t("Every country it sells in, {0}", [row.label.split(", ").slice(1).join(", ")]);
		var none = row.stage.key === "none";
		html +=
			'<li class="pim-shop-row"><div class="pim-shop-what"><strong>' +
			esc(name) +
			"</strong><span>" +
			(row.hint ? '<span class="pim-muted">' + esc(row.hint) + " · </span>" : "") +
			(none ? '<span class="pim-muted">' + esc(row.stage.label) + "</span>" : pill(row.stage)) +
			'</span></div><button type="button" class="pim-btn" data-act="market-pick" data-index="' +
			item.index +
			'" aria-label="' +
			esc(none ? t("Write for {0}", [name]) : t("Open {0}", [name])) +
			'">' +
			esc(none ? t("Write for this market") : t("Open these words")) +
			"</button></li>";
	});
	html += "</ul>";
	if (mine.narrowed) html += '<button type="button" class="pim-btn" data-act="market-all">' + esc(t("Another country or language")) + "</button>";
	return html;
}

// Words were saved: the list of this product's shops says at once how far they are. Without it the
// shop just left stood there with the number of search phrases it had before. False where the list
// has no such text yet, and is read again.
function shopTextSaved(view, words) {
	var shop = ((view.shops || {}).shops || []).filter(function (one) {
		return one.value === (words.shop || "");
	})[0];
	var text = ((shop || {}).texts || []).filter(function (one) {
		return one.place === (words.place || "") && one.locale === words.locale;
	})[0];
	if (!text) return false;
	if (words.phrases) text.phrases = words.phrases.count;
	if (words.stage) text.stage = words.stage;
	return true;
}

// The other texts of this product: each is prepared on its own, and one press opens it.
function shopOthersHtml(view, at) {
	var fewest = view.shops.fewest;
	var rows = [];
	view.shops.shops.forEach(function (shop) {
		shop.texts.forEach(function (text) {
			if (shop.value === at.shop && text.place === at.place && text.locale === at.locale) return;
			rows.push(
				'<li><button type="button" class="pim-btn link" data-act="dest-go" data-shop="' +
					esc(shop.value) +
					'" data-label="' +
					esc(shop.label) +
					'" data-place="' +
					esc(text.place) +
					'" data-locale="' +
					esc(text.locale) +
					'">' +
					esc(shop.label) +
					"</button> " +
					'<span class="pim-muted">' +
					esc(shopTextWords(text, fewest)) +
					"</span></li>"
			);
		});
	});
	if (!rows.length) return "";
	return '<div class="pim-shop-others"><span class="pim-label">' + esc(t("Also prepared for this product")) + '</span><ul>' + rows.join("") + "</ul></div>";
}

function shopChoiceHtml(view) {
	var data = view.shops;
	var at = shopAt(view);
	// It stands inside the card of the step, right under what the step is for: the question is the
	// first thing on the page, and once answered it stays there as two lines that can be changed.
	var html = '<div class="pim-shop-choice" id="pim-s3-dest">';
	if (!data) {
		html += '<h3 class="pim-shop-ask" tabindex="-1">' + esc(t("Which shop are you preparing?")) + "</h3>";
		html += view.shops_failed
			? '<p class="pim-muted">' + esc(t("The shops could not be read.")) + ' <button type="button" class="pim-btn small" data-act="shops-again">' + esc(t("Try again")) + "</button></p>"
			: '<p class="pim-muted" role="status">' + esc(t("Reading the shops…")) + "</p>";
		return html + "</div>";
	}
	if (!at) {
		html += '<h3 class="pim-shop-ask" tabindex="-1">' + esc(t("Which shop are you preparing?")) + "</h3>";
		if (!data.shops.length) return html + '<p class="pim-muted">' + esc(t("No online shop is set up. A PIM Manager adds one under Shops.")) + "</p></div>";
		html += '<p class="pim-help">' + esc(t("One shop at a time. Each shop has its own words and search phrases. Choosing one changes nothing in the others.")) + "</p>";
		html += '<ul class="pim-shop-rows">' + data.shops.map(shopRowHtml.bind(null, view)).join("") + shopMainRowHtml(view) + "</ul>";
		return html + "</div>";
	}
	if (shopIsMain(view)) {
		return (
			html +
			'<dl class="pim-shop-answers"><div><dt>' +
			esc(t("Words")) +
			"</dt><dd><strong>" +
			esc(t("The product's main words")) +
			'</strong> <span class="pim-muted">' +
			esc(at.language) +
			'</span> <button type="button" class="pim-btn link" data-act="shop-other">' +
			esc(t("Choose a shop instead")) +
			"</button></dd></div></dl>" +
			shopOthersHtml(view, at) +
			"</div>"
		);
	}
	var row = shopRow(view, at.shop);
	html += '<dl class="pim-shop-answers"><div><dt>' + esc(t("Shop")) + "</dt><dd><strong>" + esc(at.shop ? at.shopName : t("Every shop, the same words")) + "</strong>";
	if (row) {
		html += ' <span class="pim-muted">' + esc(row.added ? t("On this shop's list since just now. It reaches the shop only after review and approval.") : row.on ? t("Sold here") : t("Not sold here yet")) + "</span>";
		if (!row.on && !row.not_here && view.product.can_edit) {
			html += shopCanList(view.product)
				? ' <button type="button" class="pim-btn small" data-act="shop-sell" data-shop="' + esc(row.value) + '">' + esc(t("Sell it at {0}", [row.label])) + "</button>"
				: ' <span class="pim-muted">' + esc(t("It goes on this shop's list once it has its stock item, in Step 2. Its words can be written now.")) + "</span>";
		}
	}
	html += ' <button type="button" class="pim-btn link" data-act="shop-other">' + esc(t("Choose another shop")) + "</button></dd></div>";
	if (at.known && !view.market_open) {
		html += "<div><dt>" + esc(t("Market and language")) + "</dt><dd><strong>" + esc(shopMarketWords(at)) + "</strong>";
		if (at.shop) html += ' <button type="button" class="pim-btn link" data-act="market-change">' + esc(t("Change the market or language")) + "</button>";
		html += "</dd></div></dl>";
		return html + shopOthersHtml(view, at) + "</div>";
	}
	html += "</dl>";
	html += '<h3 class="pim-shop-ask" tabindex="-1">' + esc(t("Which market and language is this for?")) + "</h3>";
	html += '<p class="pim-help">' + esc(t("Choose the country, or a place inside it only where the words should differ there, and the language its customers read. A country means the whole country.")) + "</p>";
	return html + shopMarketRowsHtml(view) + "</div>";
}

// ---- The destination's own work -------------------------------------------------------------

function shopPhrasesHtml(view) {
	var words = view.local;
	var at = shopAt(view);
	if (!words.phrases) return "";
	var title = t("Search phrases customers type");
	var html = '<section class="pim-card pim-shop-card" id="pim-s3-phrases"><h3 tabindex="-1">' + esc(title) + "</h3>";
	// Whoever only reads them is not told how to write them.
	if (!words.can_edit) {
		if (changedHtml(words, "search_words")) html += '<p class="pim-help">' + changedHtml(words, "search_words") + "</p>";
		html += words.phrases.sent.length ? wordList(words.phrases.sent) : '<p class="pim-help">' + esc(t("Nothing written")) + "</p>";
		return html + phrasesHtml(words) + "</section>";
	}
	html +=
		'<p class="pim-help">' +
		esc(
			t("What people in {0} type when they look for this, in their own words, from Ahrefs or heard in the shop. One on each line, or with commas between them. Aim for at least {1}: that is advice, and you can go on with fewer.", [
				at.where || at.shopName,
				words.phrases.fewest,
			])
		) +
		"</p>";
	html += backHtml(words, "search_words");
	html += '<div class="pim-field"><textarea id="pim-l-search" rows="6" aria-label="' + esc(title) + '" data-local="search_words">' + esc(words.boxes.search_words) + "</textarea>";
	html += '<div class="pim-local-phrases">' + phrasesHtml(words) + "</div>";
	html += '<p class="pim-help">' + esc(t("They are checked with the words below and sent to the shop as tags or search words. Never list them inside the description.")) + "</p></div>";
	return html + "</section>";
}

function shopCopyNotesHtml(view) {
	var words = view.local;
	var html = "";
	html += backHtml(words, "");
	if (words.look_again) html += '<div class="pim-note">' + esc(t("The main text has changed since this was approved. Read it again and check that it is still right.")) + "</div>";
	html += mainWordsNowHtml(words);
	html += '<div class="pim-local-copied">' + copiedHtml(words) + "</div>";
	html += '<div class="pim-local-same">' + sameAsHtml(words) + "</div>";
	if (words.can_edit && words.place && (words.areas.length || words.local_words.length)) {
		html += '<details class="pim-more"><summary>' + esc(t("What to know about {0}", [words.where || words.place_name])) + "</summary>";
		if (words.areas.length) html += "<p><strong>" + esc(t("Popular areas")) + "</strong> " + esc(words.areas.join(", ")) + "</p>";
		if (words.local_words.length) html += "<p><strong>" + esc(t("What customers say")) + "</strong> " + esc(words.local_words.join(", ")) + "</p>";
		html += "</details>";
	}
	return html;
}

function shopCopyHtml(view) {
	var p = view.product;
	var words = view.local;
	var at = shopAt(view);
	var name = at.shopName || t("every shop");
	var html = '<section class="pim-card pim-shop-card" id="pim-s3-copy" data-key="words"><h3 tabindex="-1">' + esc(shopIsMain(view) ? t("The product's main words") : t("What customers of {0} read", [name])) + "</h3>";
	html += shopCopyNotesHtml(view);
	if (shopIsMain(view) && p.can_edit) {
		var others = shopsWithOwnWords(view);
		html += '<p class="pim-help">' + esc(t("Every shop without words of its own shows them. They are checked together with the product.") + (others.length ? " " + t("These have words of their own and go on showing those: {0}.", [others.join(", ")]) : "")) + "</p>";
		return html + mainWordsBoxes(view) + "</section>";
	}
	if (shopUsesMain(view)) {
		html +=
			'<p class="pim-help">' +
			esc(t("These are the product's first words. Every shop shows them until it has words of its own.")) +
			' <button type="button" class="pim-btn link" data-act="words-own" data-own="1">' +
			esc(t("Write words only for {0} instead", [name])) +
			"</button></p>";
		return html + mainWordsBoxes(view) + "</section>";
	}
	if (!words.can_edit) return html + localRead(words, true) + "</section>";
	var shares = ((p.words || {}).shared || []).some(function (row) {
		return row.value === at.shop;
	});
	var empty = !(words.boxes.title || words.boxes.short_description || words.boxes.long_description);
	if (empty) {
		html +=
			'<div class="' +
			(shares ? "pim-note" : "pim-help") +
			'">' +
			(shares ? "<strong>" + esc(t("{0} has no words of its own for this product.", [name])) + "</strong> " : "") +
			esc(t("It shows the product's main words today. Each shop does better with its own: write what should read differently for its customers. A box you leave empty keeps the main words.")) +
			(p.can_edit && words.locale === (p.words || {}).main_locale
				? ' <button type="button" class="pim-btn link" data-act="words-own" data-own="0">' + esc(t("Change the main words")) + "</button>"
				: "") +
			"</div>";
	}
	return html + localAskHtml(words, view) + localCopyBoxes(view, words) + "</section>";
}

// What was asked about delivery for the shop and market in view, or null: the answer of another
// shop, or of another market of the same shop, is never shown as this one's.
function shopDeliveryAsked(view, at) {
	var asked = view.delivery;
	return asked && at && asked.shop === at.shop && (asked.place || "") === (at.place || "") ? asked : null;
}

// Which destination the delivery card answers for, in one sentence. The store app says with its
// own key `country` that it answered for the country it was asked about; one that takes no
// country, or does not know it, answered for the shop as a whole, and the card says so.
function shopDeliveryFor(answer, at) {
	var market = answer.market;
	if (market && market.answered) {
		// No place is named where the words are for every country the shop sells in: the country is the shop's own.
		if (!market.where) return t("This is for {0}, the country {1} sells in.", [market.country, at.shopName]);
		return market.where !== market.country
			? t("This is for {0}, the country of the market you are preparing ({1}).", [market.country, market.where])
			: t("This is for {0}, the market you are preparing.", [market.country]);
	}
	if (market && market.country) {
		return t("This is for {0} as a whole, not for {1}: delivery for one country is not known here.", [at.shopName, market.country]);
	}
	return t("This is for {0} as a whole: these words are for every country it sells in.", [at.shopName]);
}

// How the shop delivers this product, as the store app says it. The PIM only shows it.
function shopDeliveryHtml(view) {
	var at = shopAt(view);
	if (!at.shop) return "";
	var asked = shopDeliveryAsked(view, at);
	var answer = asked && asked.answer;
	var country = answer && answer.market && answer.market.answered ? answer.market.country : "";
	var heading = country ? t("How {0} delivers it in {1}", [at.shopName, country]) : t("How {0} delivers it", [at.shopName]);
	var html = '<section class="pim-card pim-shop-card" id="pim-s3-delivery"><h3 tabindex="-1">' + esc(heading) + "</h3>";
	if (!answer) {
		return html + '<p class="pim-muted" role="status">' + esc(asked && asked.failed ? t("Delivery could not be read just now. Reload the page to ask again.") : t("Asking how this shop delivers…")) + "</p></section>";
	}
	var tone = { ready: "green", missing: "orange", held: "orange", not_checked: "orange", off: "gray", unknown: "gray" }[answer.state] || "gray";
	if (answer.state !== "unknown") html += '<p class="pim-help pim-shop-delivery-for">' + esc(shopDeliveryFor(answer, at)) + "</p>";
	html += "<p>" + pill({ label: answer.title, tone: tone }) + "</p>";
	if ((answer.lines || []).length) {
		html +=
			'<ul class="pim-shop-delivery">' +
			answer.lines
				.map(function (line) {
					return "<li>" + esc(line) + "</li>";
				})
				.join("") +
			"</ul>";
	}
	if (answer.holds) html += '<div class="pim-note">' + esc(t("A new listing of this product waits at {0} until its delivery is put right. Shops that have it already are not touched.", [at.shopName])) + "</div>";
	// The store app names who, not a sentence ("A PIM Manager"): alone under the lines it read as a stray word.
	if (answer.who) html += '<p class="pim-help pim-shop-delivery-who">' + esc(t("Who can put it right: {0}.", [answer.who])) + "</p>";
	[answer.fix, answer.change_wish].forEach(function (link) {
		if (link && link.route) html += '<p><a class="pim-btn small" href="' + esc(link.route) + '">' + esc(link.label) + "</a></p>";
	});
	return html + "</section>";
}

// Whether sending the words on the page is what this step ends with: they came back, or the product
// itself is not open here and they are all there is to do.
function shopEnds(view) {
	var words = view.local;
	return Boolean(words && words.can_send && (wordsCameBack(words) || !view.product.can_edit) && !(words.back && words.back.mine));
}

// Whether that is the next thing to do now: nothing else is open, so the foot of the step sends them.
function shopSends(view) {
	return shopEnds(view) && !mainNeeds(view).length;
}

// Where these words stand in their own check, and copying them to another shop or market.
function shopCheckHtml(view) {
	var words = view.local;
	return (
		'<section class="pim-card pim-shop-card" id="pim-s3-check"><h3 tabindex="-1">' +
		esc(t("The check of these words")) +
		'</h3><div class="pim-local-step">' +
		localStepHtml(words, true, shopSends(view)) +
		"</div></section>"
	);
}

// What Step 3 shows under its card, once the shop and its market are known.
function shopStepHtml(view) {
	var at = shopAt(view);
	if (!(at && at.known) || view.market_open) return "";
	// The main words have no market, no search phrases and no check of their own.
	if (shopIsMain(view)) return shopCopyHtml(view);
	var copy = shopPhrasesHtml(view) + shopCopyHtml(view);
	// Whoever approves these words has the question right under what they read.
	return view.local.can_approve || view.local.can_confirm ? copy + shopCheckHtml(view) + shopDeliveryHtml(view) : copy + shopDeliveryHtml(view) + shopCheckHtml(view);
}

// What Step 3 asks, each line done or not. `add` is pathToDo's own.
function shopToDo(view, add, others) {
	var p = view.product;
	var at = shopAt(view);
	var words = at && at.known ? view.local : null;
	var fewest = (words && words.phrases && words.phrases.fewest) || (view.shops || {}).fewest || 10;
	var back = wordsCameBack(words) ? words.back : null;
	// What came back is the task, so it is said first. It is done once the box it is about reads
	// differently; whether it is right is for whoever checks it.
	if (back) add(back.box ? t("Put right what came back: {0}", [boxName(back.box)]) : t("Put right what came back"), back.right, "back");
	if (shopIsMain(view)) {
		add(t("Write the title, the short and the full description"), shopCopyDone(view), "copy");
		return others("words", /^Write (the shop title|a short description|the full description)$/);
	}
	add(t("Choose the shop you are preparing"), at, "dest");
	// Words can be written for a shop that does not sell the product yet. The list then says so:
	// without this line the step read as done while the product was sold nowhere.
	var row = at && at.shop ? shopRow(view, at.shop) : null;
	if (row && !row.on && !row.not_here) add(t("Put it on this shop's list, so that it is sold there"), false, "dest", !p.can_edit ? t("for a PIM Editor") : shopCanList(p) ? false : t("after Step 2"));
	add(t("Say which market and language it is for"), words, "dest");
	add(t("Give at least {0} search phrases its customers type", [fewest]), words && words.phrases && words.phrases.count >= fewest, "phrases", "advice");
	add(t("Write the title, the short and the full description"), shopCopyDone(view), "copy");
	others("words", /^Write (the shop title|a short description|the full description)$/);
	if (shopEnds(view)) add(back ? t("Send these words for checking again") : t("Send these words for checking"), false, "check").ends = true;
	else if (words && words.own) add(t("Send these words for checking"), true, "check");
	if (at && at.shop) {
		var delivery = (shopDeliveryAsked(view, at) || {}).answer;
		add(t("Read how this shop delivers it"), delivery && delivery.state === "ready", "delivery", true);
	}
	if (p.goes_with) add(t("Choose what goes well with it"), (p.goes_with.rows || []).length, "goes_with", true);
}
