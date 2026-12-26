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
		"</button></div>"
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

function localHtml(view) {
	var words = view.local;
	var html = "";
	if (words.sent_back_reason) {
		html += '<div class="pim-note"><strong>' + esc(t("Sent back:")) + "</strong><p>" + esc(words.sent_back_reason) + "</p></div>";
	}
	if (words.look_again) {
		html += '<div class="pim-note">' + esc(t("The main text has changed since this was approved. Read it again and check that it is still right.")) + "</div>";
	}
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
	function area(id, box, rows) {
		return '<textarea id="' + id + '" rows="' + rows + '" data-local="' + box + '">' + esc(words.boxes[box]) + "</textarea>";
	}
	return (
		field(t("Title customers see"), '<input id="pim-l-title" type="text" maxlength="140" data-local="title" value="' + esc(words.boxes.title) + '">', {
			id: "pim-l-title",
			help: insteadHtml(words, "title"),
		}) +
		localTip(words, "title") +
		field(
			t("Short description"),
			words.short_formatted
				? editorHtml("pim-l-short", "short", "local", "short_html")
				: area("pim-l-short", "short_description", 2) + lengthHtml(words.boxes.short_description, words.limits && words.limits.short),
			{ id: "pim-l-short", help: insteadHtml(words, "short_description") }
		) +
		localTip(words, "short_description") +
		field(
			t("Full description"),
			longHtml(view, words, "pim-l-long", "local", "long_html"),
			{ id: "pim-l-long", help: insteadHtml(words, "long_description") }
		) +
		localTip(words, "long_description") +
		(words.place || words.shop
			? field(t("Words customers search for"), area("pim-l-search", "search_words", 2), {
					id: "pim-l-search",
					help: t("One on each line, from Ahrefs or heard in the shop. They help whoever writes; customers do not see them."),
				})
			: "")
	);
}

function localRead(words) {
	var html = "";
	[
		["title", t("Title customers see")],
		["short_description", t("Short description")],
		["long_description", t("Full description")],
	].forEach(function (row) {
		var own = row[0] === "long_description" ? words.long_html : (row[0] === "short_description" && words.short_html) || esc(words.boxes[row[0]]);
		html += '<div class="pim-field"><span class="pim-label">' + esc(row[1]) + "</span>";
		html += own ? '<div class="pim-formatted">' + own + "</div>" : '<p class="pim-help">' + esc(insteadHtml(words, row[0]) || t("Nothing written")) + "</p>";
		html += "</div>";
	});
	return html;
}

function localValues(words) {
	return Object.assign({ long_html: words.long_html, short_html: words.short_html }, words.boxes);
}

// Where this text stands and the one step to take with it.
function localStepHtml(words) {
	if (!words.place && !words.shop) return '<p class="pim-help">' + esc(t("Checked together with the product.")) + "</p>";
	var html = pill(words.stage);
	if (words.live) html += ' <span class="pim-muted">' + esc(t("The shops keep the approved words until these are approved.")) + "</span>";
	if (words.can_send) html += '<button class="pim-btn primary wide" data-act="local-send">' + esc(t("Send these words for checking")) + "</button>";
	if (words.can_approve) {
		html +=
			'<p class="pim-help">' +
			esc(t("Sent by {0}. Is every word true for customers there?", [words.sent_by])) +
			'</p><div class="pim-pair"><button class="pim-btn primary" data-act="local-approve">' +
			esc(t("Approve these words")) +
			'</button><button class="pim-btn" data-act="local-back">' +
			esc(t("Send back")) +
			"</button></div>";
	} else if (words.own) {
		html += '<p class="pim-help">' + esc(t("A PIM Manager reads it next.")) + '</p><button class="pim-btn" data-act="local-back">' + esc(t("Take it back")) + "</button>";
	}
	return html;
}
