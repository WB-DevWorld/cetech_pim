// The descriptions with their editors, what Google shows, and words for a language, place or shop.
// Included in pim_home.js, which holds the names used here and says how the page is put together.

// ---- The text editors, their counters and the Google result (D59) ---------------------------

function editors() {
	return root.pimTextEditor;
}

// The place of a text editor. It is put there once the page is drawn (`putEditors`).
function editorHtml(id, kind, attribute, box) {
	return '<div class="pim-editor pim-editor-' + kind + '" data-editor="' + esc(id) + '" data-kind="' + kind + '" data-' + attribute + '-html="' + esc(box) + '"></div>';
}

// A long text with something the editor cannot hold is shown as it is, and changed only on purpose.
function longHtml(view, words, id, attribute, box) {
	var lost = editors() && !view.edit_anyway ? editors().wouldLose(words.long_html) : [];
	if (!lost.length) return editorHtml(id, "long", attribute, box);
	return (
		'<div class="pim-formatted">' +
		words.long_html +
		'</div><p class="pim-help">' +
		esc(t("This text holds {0}. Changing it here takes that out and keeps the words.", [lost.join(", ")])) +
		'</p><button class="pim-btn" data-act="edit-anyway">' +
		esc(t("Change the description")) +
		"</button>"
	);
}

function adviceHtml(words, box) {
	return (
		'<div class="pim-advice" data-advice="' +
		esc(box) +
		'">' +
		((words && words.advice) || [])
			.filter(function (row) {
				return row.box === box;
			})
			.map(function (row) {
				return "<p>" + esc(row.text) + "</p>";
			})
			.join("") +
		"</div>"
	);
}

function lengthHtml(value, most) {
	if (!editors() || !most) return "";
	var now = editors().counter(editors().count(value), 0, most);
	return '<p class="pim-length ' + now.tone + '" data-most="' + most + '">' + esc(now.text) + "</p>";
}

function googlePreviewHtml(text, name) {
	return (
		'<span class="pim-muted">' +
		esc(t("In Google")) +
		"</span><strong>" +
		esc(text.seo_title || text.title || name) +
		"</strong><span>" +
		esc(text.meta_description || text.short_description) +
		"</span>"
	);
}

function inGoogleHtml(view) {
	var p = view.product;
	var most = p.text.limits || {};
	var tips = tipFor(view, "text.seo_title") + tipFor(view, "text.meta_description");
	return (
		'<details class="pim-more"' +
		(p.text.seo_title || p.text.meta_description || tips || view.searchOpen ? " open" : "") +
		"><summary>" +
		esc(t("How Google shows it")) +
		'</summary><div class="pim-google">' +
		googlePreviewHtml(p.text, p.product_name) +
		"</div>" +
		field(t("Title in Google"), input("pim-seo-title", "text.seo_title", p.text.seo_title, "text", 'maxlength="140"') + lengthHtml(p.text.seo_title, most.search_title), {
			id: "pim-seo-title",
			help: t("Leave it empty to use the title customers see."),
		}) +
		tipFor(view, "text.seo_title") +
		field(
			t("Description in Google"),
			'<textarea id="pim-seo-words" rows="2" data-box="text.meta_description">' + esc(p.text.meta_description) + "</textarea>" + lengthHtml(p.text.meta_description, most.search_description),
			{ id: "pim-seo-words", help: t("One or two sentences that make somebody open the page. Google may choose other words.") }
		) +
		tipFor(view, "text.meta_description") +
		"</details>"
	);
}

// ---- Words for one language, place or shop (D37) ------------------------------------------

function wordsForHtml(view) {
	var words = view.local;
	return (
		'<div class="pim-field pim-words-for"><span class="pim-label">' +
		esc(t("Words for")) +
		'</span><button type="button" class="pim-pick" data-act="words-for"><span>' +
		esc(words ? words.label : t("Everywhere, main text")) +
		"</span>" +
		icon("down") +
		"</button></div>" +
		sharedWordsHtml(view.product) +
		(!words && view.product && (view.product.words || {}).can_copy ? copyButtonHtml() : "")
	);
}

// The shops that show words not written for them, while PIM Settings asks for this advice (D74).
function sharedWordsHtml(p) {
	var shops = ((p || {}).words || {}).shared || [];
	if (!shops.length) return "";
	var names = shops.map(function (row) {
		return row.label;
	});
	return (
		'<div class="pim-note"><strong>' +
		esc(t(shops.length === 1 ? "{0} has no words of its own for this product." : "These shops have no words of their own for this product: {0}.", [names.join(", ")])) +
		"</strong><p>" +
		esc(t("Each shop does better with its own words. Write them, or copy and change them.")) +
		"</p>" +
		shops
			.map(function (row) {
				return '<button type="button" class="pim-btn small" data-act="words-shop" data-shop="' + esc(row.value) + '" data-label="' + esc(row.label) + '">' + esc(t("Write words for {0}", [row.label])) + "</button>";
			})
			.join(" ") +
		"</div>"
	);
}

// Words for another shop, country or language start from the ones on the page (D74).
function copyButtonHtml() {
	return '<p class="pim-copy-words"><button type="button" class="pim-btn" data-act="local-copy">' + esc(t("Copy these words to another shop, country or language")) + "</button></p>";
}

// ---- The picker: the shop first, then the country, the place and the language (D74) ---------

// The rows of the chosen shop. Where the shop says which country and language its words start in,
// those come alone, and the rest waits behind a button. A shop that says nothing shows every row.
function wordsRowsFor(answer, to) {
	var rows = answer.rows.map(function (row, index) {
		return { row: row, index: index };
	});
	// The main text of another language is no text for a shop, and nothing is copied onto it.
	if (to.copy || (to.shop === "" && answer.shops.length)) {
		rows = rows.filter(function (item) {
			return item.row.place || to.shop;
		});
	}
	var start = answer.start || {};
	var near = rows;
	["country", "locale"].forEach(function (key) {
		var fit = near.filter(function (item) {
			return start[key] && item.row[key] === start[key];
		});
		if (fit.length) near = fit;
	});
	var narrowed = !to.all && near.length < rows.length;
	return { rows: narrowed ? near : rows, narrowed: narrowed };
}

function wordsRowHtml(item) {
	var row = item.row;
	return (
		'<button data-index="' +
		item.index +
		'"><strong>' +
		esc(row.label) +
		"</strong>" +
		(row.hint ? '<span class="pim-muted">' + esc(row.hint) + " · </span>" : "") +
		(row.stage.key === "none" ? '<span class="pim-muted">' + esc(row.stage.label) + "</span>" : pill(row.stage)) +
		"</button>"
	);
}

// What the picker lists. `to.shop` is not there until a shop is chosen; it is "" for every shop.
// `to.copy` is true while it asks where a copy goes, and `find` is what was typed to search.
function wordsOptionsHtml(answer, to, find) {
	find = plainLetters(find);
	function matches(label) {
		return plainLetters(label).indexOf(find) !== -1;
	}
	var html = "";
	var asksShop = to.shop === undefined && answer.shops.length > 0;
	if (!to.copy && to.shop === undefined && matches(answer.main_label)) html += "<button data-main><strong>" + esc(answer.main_label) + "</strong></button>";
	if (asksShop) {
		if (!to.copy) {
			answer.rows.forEach(function (row, index) {
				if (!row.place && matches(row.label)) html += wordsRowHtml({ row: row, index: index });
			});
		}
		var shops = answer.shops.filter(function (row) {
			return matches(row.label + " " + (row.hint || ""));
		});
		if (shops.length) html += '<p class="pim-options-head">' + esc(to.copy ? t("Which shop are the words copied to?") : t("Which shop are these words for?")) + "</p>";
		shops.forEach(function (row) {
			html +=
				'<button data-shop="' +
				esc(row.value) +
				'" data-label="' +
				esc(row.label) +
				'"><strong>' +
				esc(row.label) +
				"</strong>" +
				'<span class="pim-muted">' +
				esc([row.hint, row.written ? count(row.written, "text", "texts") : ""].filter(Boolean).join(" · ")) +
				"</span></button>";
		});
		if (matches(t("Every shop"))) {
			html +=
				'<p class="pim-options-head">' +
				esc(t("Second choice: the same words in every shop")) +
				'</p><button data-shop="" data-label=""><strong>' +
				esc(t("Every shop")) +
				'</strong><span class="pim-muted">' +
				esc([t("Each shop does better with its own words."), answer.every_shop ? count(answer.every_shop, "text", "texts") : ""].filter(Boolean).join(" · ")) +
				"</span></button>";
		}
		return html;
	}
	var mine = wordsRowsFor(answer, to);
	mine.rows.forEach(function (item) {
		if (matches(item.row.label)) html += wordsRowHtml(item);
	});
	if (mine.narrowed) html += '<button data-all><strong>' + esc(t("Another country or language")) + "</strong></button>";
	if (to.shop !== undefined) html += '<button data-back><strong>' + esc(t("Choose another shop")) + "</strong></button>";
	return html;
}

function wordsSheetTitle(to) {
	if (to.shop === undefined) return to.copy ? t("Copy these words to") : t("Words for");
	if (!to.shop) return to.copy ? t("Copy to every shop") : t("Words for every shop");
	return to.copy ? t("Copy to {0}", [to.shopName]) : t("Words for {0}", [to.shopName]);
}

// A copy says what is still its source's, until every description differs.
function copiedHtml(words) {
	return words.copy_note ? '<div class="pim-note">' + esc(words.copy_note) + "</div>" : "";
}

// The boxes of a text by the names they have on the page.
function boxName(box) {
	return { search_words: t("Search phrases"), title: t("Title customers see"), short_description: t("Short description"), long_description: t("Full description") }[box] || "";
}

function boxNames(boxes) {
	return boxes.map(boxName).join(", ");
}

// Whether the words on the page came back and are for the reader to put right. Whoever sent them
// back is done with them, also where they may write words themselves.
function wordsCameBack(words) {
	return Boolean(words && words.sent_back_reason && words.can_edit && !(words.back && words.back.mine));
}

// Why these words came back (D81 point 18). The reason stands right above the box it is about, or
// above all of them where none was named. Its place is kept while it is empty, so that a save can
// draw it again without touching a box.
function backHtml(words, box) {
	return '<div class="pim-local-back" data-back-for="' + esc(box) + '">' + backNoteHtml(words, box) + "</div>";
}

function backNoteHtml(words, box) {
	var back = words.back || (words.sent_back_reason ? { reason: words.sent_back_reason, box: "", by: "", changed: [] } : null);
	if (!back) return "";
	var reason = "<p>" + esc(back.reason).replace(/\n/g, "<br>") + "</p>";
	if (words.sent_back_reason) {
		if ((back.box || "") !== box) return "";
		var html = '<div class="pim-note pim-back" tabindex="-1"><strong>' + esc(back.mine ? t("You sent these words back to {0}:", [back.with]) : back.by ? t("{0} sent these words back:", [back.by]) : t("Sent back:")) + "</strong>" + reason;
		if (!back.mine && back.right && (back.changed || []).length) html += "<p>" + esc(t("Changed since then: {0}. Send these words for checking again when they are right.", [boxNames(back.changed)])) + "</p>";
		return html + "</div>";
	}
	// Sent again: whoever checks it starts from what was asked the last time.
	if (box) return "";
	return (
		'<div class="pim-note pim-back"><strong>' +
		esc(back.mine ? t("You sent these words back before:") : t("{0} sent these words back before:", [back.by || t("A PIM Manager")])) +
		"</strong>" +
		reason +
		// Not known for words that came back before the PIM kept it: then nothing is said.
		(back.changed ? "<p>" + esc(!back.changed.length ? t("Nothing was changed since then.") : t("Changed since then: {0}.", [boxNames(back.changed)]) + (back.box && !back.right ? " " + t("Not changed: {0}.", [boxName(back.box)]) : "")) + "</p>" : "") +
		"</div>"
	);
}

// A box that was changed since the words came back, marked for whoever checks them again.
function changedHtml(words, box) {
	var back = words.back;
	return back && !words.sent_back_reason && (back.changed || []).indexOf(box) !== -1 ? ' <span class="pim-need">' + esc(t("changed since it came back")) + "</span>" : "";
}

// These words say what another shop's words say (D81). A warning that stays while it is so: it
// stops nothing, and says so.
function sameAsHtml(words) {
	var same = words.same_as;
	if (!same) return "";
	return '<div class="pim-note pim-same-words"><strong>' + esc(t("These words say the same as the words for {0}", [same.shop])) + "</strong><p>" + esc(sameAsWords(same)) + "</p></div>";
}

// The sentence of that warning, on the page and in the question before sending.
function sameAsWords(same) {
	return t("The same: {0}. Customers of {1} should read words written for them, and a search engine usually shows only one of two pages that say the same. Change what is different for {1}. You can still send them as they are.", [same.boxes, same.for]);
}

// The search phrases: how many the shop would get, and advice that stops nothing.
function phrasesHtml(words) {
	var p = words.phrases;
	if (!p) return "";
	return (
		'<p class="pim-length' +
		(p.count ? (p.count < p.fewest ? " low" : " good") : "") +
		'">' +
		esc(t("{0} of at least {1} search phrases", [p.count, p.fewest])) +
		'</p><div class="pim-advice">' +
		// Whoever checks them reads the same advice and is not the one who follows it.
		(p.advice.length && !words.can_edit ? '<p class="pim-advice-for">' + esc(t("The advice to whoever writes them:")) + "</p>" : "") +
		p.advice
			.map(function (line) {
				return "<p>" + esc(line) + "</p>";
			})
			.join("") +
		"</div>"
	);
}

// What an empty box shows, so nobody copies the same words into every place.
function insteadHtml(words, box) {
	var row = words.instead[box];
	if (!row || words.boxes[box]) return "";
	if (!row.value) return words.place || words.shop ? t("Nothing is written in this language yet.") : "";
	var short = row.value.length > 160 ? row.value.slice(0, 157) + "…" : row.value;
	return t("Empty, so customers see {0}: “{1}”", [row.source, short]);
}

// What the words are written from: open for whoever checks them or reads them again.
function mainWordsNowHtml(words) {
	var main = words.main_words;
	if (!main) return "";
	return (
		'<details class="pim-more pim-main-now"' +
		(words.look_again || words.can_approve ? " open" : "") +
		"><summary>" +
		esc(t("The product's main words now, in {0}", [main.language])) +
		"</summary>" +
		main.boxes
			.map(function (row) {
				return '<p class="pim-main-now-text"><strong>' + esc(boxName(row.box)) + "</strong> " + esc(row.text) + "</p>";
			})
			.join("") +
		"</details>"
	);
}

function localHtml(view) {
	var words = view.local;
	var html = "";
	html += backHtml(words, "");
	if (words.look_again) {
		html += '<div class="pim-note">' + esc(t("The main text has changed since this was approved. Read it again and check that it is still right.")) + "</div>";
	}
	html += mainWordsNowHtml(words);
	html += '<div class="pim-local-copied">' + copiedHtml(words) + "</div>";
	html += '<div class="pim-local-same">' + sameAsHtml(words) + "</div>";
	if (words.can_edit && words.place) {
		html += '<p class="pim-help pim-top-help">' + esc(t("Write only what is different for customers in {0}. Leave the rest empty.", [words.place_name])) + "</p>";
		if (words.areas.length || words.local_words.length) {
			html += '<details class="pim-more"><summary>' + esc(t("What to know about {0}", [words.place_name])) + "</summary>";
			if (words.areas.length) html += "<p><strong>" + esc(t("Popular areas")) + "</strong> " + esc(words.areas.join(", ")) + "</p>";
			if (words.local_words.length) html += "<p><strong>" + esc(t("What customers say")) + "</strong> " + esc(words.local_words.join(", ")) + "</p>";
			html += "</details>";
		}
	}
	if (words.can_edit) html += localAskHtml(words, view);
	html += words.can_edit ? localBoxes(view, words) : localRead(words);
	return html + '<div class="pim-local-step">' + localStepHtml(words) + "</div>";
}

function localAskHtml(words, view) {
	if (!words.suggest_state) return "";
	if (words.suggest_state === "writing") return '<div class="pim-ai" role="status">' + esc(words.suggest_note || t("The AI is writing suggestions. You can go on meanwhile.")) + "</div>";
	return (
		'<div class="pim-ai">' +
		(words.suggest_note ? "<p>" + esc(words.suggest_note) + "</p>" : "") +
		'<button class="pim-btn small" data-act="local-suggest">' +
		esc(words.suggest_state === "ask" ? t("Suggest words for {0}", [words.place_name]) : t("Suggest again")) +
		"</button>" +
		howHtml(((view && view.ai) || {}).prompts, "local", view) +
		"</div>"
	);
}

function localTip(words, box) {
	if (!words.suggested || !words.suggested[box]) return "";
	return tipHtml({ head: t("Suggested"), value: words.suggested[box], may_use: true, data: 'data-act="local-answer" data-for="' + box + '"' });
}

function localBoxes(view, words) {
	return localCopyBoxes(view, words) + localPhrasesBox(words);
}

function localArea(words, id, box, rows) {
	return '<textarea id="' + id + '" rows="' + rows + '" data-local="' + box + '">' + esc(words.boxes[box]) + "</textarea>";
}

// The title and the two descriptions of the words for a shop, a place or a language.
function localCopyBoxes(view, words) {
	return (
		backHtml(words, "title") +
		field(t("Title customers see"), '<input id="pim-l-title" type="text" maxlength="140" data-local="title" value="' + esc(words.boxes.title) + '">', {
			id: "pim-l-title",
			help: insteadHtml(words, "title"),
			instead: "title",
		}) +
		localTip(words, "title") +
		backHtml(words, "short_description") +
		field(
			t("Short description"),
			words.short_formatted
				? editorHtml("pim-l-short", "short", "local", "short_html")
				: localArea(words, "pim-l-short", "short_description", 2) + lengthHtml(words.boxes.short_description, words.limits && words.limits.short),
			{ id: "pim-l-short", help: insteadHtml(words, "short_description"), instead: "short_description" }
		) +
		localTip(words, "short_description") +
		backHtml(words, "long_description") +
		field(
			t("Full description"),
			longHtml(view, words, "pim-l-long", "local", "long_html"),
			{ id: "pim-l-long", help: insteadHtml(words, "long_description"), instead: "long_description" }
		) +
		localTip(words, "long_description")
	);
}

// The search phrases of a shop or a place. The main text has none: they belong to who reads it.
function localPhrasesBox(words) {
	if (!(words.place || words.shop)) return "";
	return backHtml(words, "search_words") + field(t("Search phrases customers type"), localArea(words, "pim-l-search", "search_words", 4) + '<div class="pim-local-phrases">' + phrasesHtml(words) + "</div>", {
		id: "pim-l-search",
		help: t("The keywords people there type, one on each line or with commas between them, from Ahrefs or heard in the shop. They are checked with the text and sent to the shop as tags or search words. Never list them inside the description."),
	});
}

// `apart`: the search phrases stand on a card of their own, so they are not said twice.
function localRead(words, apart) {
	var html = "";
	[
		["title", t("Title customers see")],
		["short_description", t("Short description")],
		["long_description", t("Full description")],
	].forEach(function (row) {
		var own = row[0] === "long_description" ? words.long_html : (row[0] === "short_description" && words.short_html) || esc(words.boxes[row[0]]);
		html += '<div class="pim-field"><span class="pim-label">' + esc(row[1]) + "</span>" + changedHtml(words, row[0]);
		html += own ? '<div class="pim-formatted">' + own + "</div>" : '<p class="pim-help">' + esc(insteadHtml(words, row[0]) || t("Nothing written")) + "</p>";
		html += "</div>";
	});
	if (words.phrases && !apart) {
		// They are checked and approved with the text, so whoever checks reads them as the shop gets them.
		html += '<div class="pim-field"><span class="pim-label">' + esc(t("Search phrases customers type")) + "</span>" + changedHtml(words, "search_words");
		html += words.phrases.sent.length ? wordList(words.phrases.sent) : '<p class="pim-help">' + esc(t("Nothing written")) + "</p>";
		html += phrasesHtml(words) + "</div>";
	}
	return html;
}

function localValues(words) {
	return Object.assign({ long_html: words.long_html, short_html: words.short_html }, words.boxes);
}

// Where this text stands and the one step to take with it.
// `plain`: in the steps of a product's page the way on is the one dark button, so this one is not.
// `below`: the way on at the foot of the step is the sending itself, so it is not offered twice.
function localStepHtml(words, plain, below) {
	if (!words.place && !words.shop) return '<p class="pim-help">' + esc(t("Checked together with the product.")) + "</p>" + (words.can_copy ? copyButtonHtml() : "");
	var html = pill(words.stage);
	if (plain && words.stage.key === "none") html += ' <span class="pim-muted">' + esc(t("Nothing is written for it yet, so there is nothing to check.")) + "</span>";
	if (words.live) html += ' <span class="pim-muted">' + esc(t("The shops keep the approved words until these are approved.")) + "</span>";
	if (plain && words.can_send) html += '<p class="pim-help">' + esc(t("These words are checked on their own, by a PIM Manager. Send them when the search phrases and the words above are as you want them.")) + "</p>";
	if (words.can_send && !below) html += '<button class="pim-btn ' + (plain ? "" : "primary ") + 'wide" data-act="local-send">' + esc(t("Send these words for checking")) + "</button>";
	if (words.can_approve) {
		html +=
			'<p class="pim-help">' +
			esc(t("Sent by {0}. Is every word true for customers there?", [words.sent_by])) +
			'</p><div class="pim-pair"><button class="pim-btn primary" data-act="local-approve">' +
			esc(t("Approve these words")) +
			'</button><button class="pim-btn" data-act="local-back">' +
			esc(t("Send back")) +
			"</button></div>";
	} else if (words.can_confirm) {
		html +=
			'<p class="pim-help">' +
			esc(t("The main text has changed since they were approved. Is every word here still true?")) +
			'</p><div class="pim-pair"><button class="pim-btn primary" data-act="local-still-right">' +
			esc(t("These words are still right")) +
			'</button><button class="pim-btn" data-act="local-back">' +
			esc(t("Send back")) +
			"</button></div>";
	} else if (words.own) {
		html += '<p class="pim-help">' + esc(t("A PIM Manager reads it next.")) + '</p><button class="pim-btn" data-act="local-back">' + esc(t("Take it back")) + "</button>";
	}
	if (words.can_copy) html += copyButtonHtml();
	return html;
}
