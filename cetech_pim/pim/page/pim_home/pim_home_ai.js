// What staff add to the AI's work (D72): "How should it be done?" beside each button that starts
// it, and the product's source text: what the pack and papers say, put together, corrected and checked.
// Included in pim_home.js, which holds the names used here and says how the page is put together.

var LONGEST_WISH = 1000;

// ---- How should it be done? ---------------------------------------------------------------

// What is sent with the start of a run. Nothing chosen and nothing typed sends nothing, so the
// run is started exactly as it always was.
function wishes(now) {
	var sent = {};
	var more = String((now && now.more) || "").trim();
	if (now && now.prompt) sent.prompt = now.prompt;
	if (more) sent.extra_instructions = more;
	return sent;
}

function howNote(prompts, name) {
	var row = (prompts || []).filter(function (prompt) {
		return prompt.name === name;
	})[0];
	return row ? row.note || "" : "";
}

// Closed until somebody opens it. `key` says which button it belongs to. The open page holds what
// was chosen for each key (`view.how`), so a choice is still there when the page is drawn again.
function howHtml(prompts, key, view) {
	var now = ((view && view.how) || {})[key] || {};
	var id = "pim-how-" + key;
	var open = ((view && view.opened) || {})["how-" + key];
	var html = '<details class="pim-more pim-how" data-keep-open="how-' + esc(key) + '"' + (open ? " open" : "") + "><summary>" + esc(t("How should it be done?")) + "</summary>";
	if ((prompts || []).length) {
		var options = '<option value="">' + esc(t("As usual")) + "</option>";
		prompts.forEach(function (prompt) {
			options += '<option value="' + esc(prompt.name) + '"' + (prompt.name === now.prompt ? " selected" : "") + ">" + esc(prompt.title) + "</option>";
		});
		html +=
			'<div class="pim-field"><label for="' + id + '">' + esc(t("How should it be done?")) + "</label>" +
			'<select id="' + id + '" data-how="' + esc(key) + '" data-how-part="prompt">' + options + "</select>" +
			'<p class="pim-help" data-how-note>' + esc(howNote(prompts, now.prompt)) + "</p></div>";
	}
	html +=
		'<div class="pim-field"><label for="' + id + '-more">' + esc(t("Anything to add?")) + "</label>" +
		'<textarea id="' + id + '-more" rows="2" maxlength="' + LONGEST_WISH + '" data-how="' + esc(key) + '" data-how-part="more">' + esc(now.more || "") + "</textarea>" +
		'<p class="pim-help">' + esc(t("For this one time. The AI keeps its own rules, and a person still checks what it gives. Prices are left out.")) + "</p></div>";
	return html + "</details>";
}

// ---- What the pack and papers say ---------------------------------------------------------

function sourceShown(view) {
	var s = view.source;
	if (!s) return false;
	var files = view.product ? view.product.pictures.length + view.product.documents.length : 0;
	return Boolean(s.name || s.notes || (s.can_change && s.reads && (files || s.sources.length)));
}

function sourceStateHtml(s) {
	if (!s.name) {
		return '<p class="pim-muted">' + esc(s.notes ? t("{0} of what was read on the pack and papers. Put them together to have one text to check.", [count(s.notes, "note", "notes")]) : t("Nothing has been read from the pack or the papers yet.")) + "</p>";
	}
	var html = '<div class="pim-formatted pim-source-text">' + s.html + "</div>";
	if (!s.checked) return html + '<p class="pim-source-state">' + esc(t("Nobody has checked this text yet, so the AI is not given it.")) + "</p>";
	html += '<p class="pim-source-state">' + esc(t("Checked by {0} on {1}.", [s.checked_by, s.checked_day])) + (s.sent ? "" : " " + esc(t("It is unticked under Use in Write-ups, so the AI is not given it."))) + "</p>";
	return html;
}

function sourceButtons(s) {
	if (!s.can_change) return "";
	var html = '<div class="pim-actions">';
	if (!s.name) {
		if (s.notes) html += '<button class="pim-btn primary" data-act="source-together">' + esc(t("Put together what was read")) + "</button>";
		return html + '<button class="pim-btn" data-act="source-edit">' + esc(t("Write it yourself")) + "</button></div>";
	}
	if (!s.checked) html += '<button class="pim-btn primary" data-act="source-check">' + esc(t("I have checked this text")) + "</button>";
	html += '<button class="pim-btn" data-act="source-edit">' + esc(t("Change the text")) + "</button>";
	if (s.new_notes) html += '<button class="pim-btn" data-act="source-together">' + esc(t("Add what was read later")) + "</button>";
	if (s.notes) html += '<button class="pim-btn link" data-act="source-again">' + esc(t("Start again from what was read")) + "</button>";
	html += "</div>";
	if (s.new_notes) html += '<p class="pim-help">' + esc(t("{0} read since this text was put together.", [count(s.new_notes, "more note was", "more notes were")])) + "</p>";
	return html;
}

// The pictures and papers to read: a list with ticks, once somebody asks for it.
function sourceReadHtml(view) {
	var s = view.source;
	if (!s.can_change || !s.reads) return "";
	if (s.reading.state === "reading") {
		return '<div class="pim-ai" role="status">' + esc(s.reading.message || t("The AI is reading the pictures and papers. You can go on meanwhile.")) + "</div>";
	}
	var html = s.reading.state === "failed" && s.reading.message ? '<div class="pim-note">' + esc(s.reading.message) + "</div>" : "";
	if (!view.source_choosing) {
		return html + '<button class="pim-btn" data-act="source-choose">' + esc(t("Read these pictures and papers")) + "</button>";
	}
	if (!s.sources.length) {
		return html + '<p class="pim-muted">' + esc(t("This product has no pictures and no PDF documents to read yet. Add them under Pictures first.")) + "</p>";
	}
	var ticked = view.source_ticked || {};
	html += '<fieldset class="pim-source-list"><legend>' + esc(t("Read these pictures and papers")) + "</legend>";
	s.sources.forEach(function (row, index) {
		var id = "pim-source-" + index;
		html +=
			'<label class="pim-source-row" for="' + id + '"><input type="checkbox" id="' + id + '" data-act="source-tick" data-evidence="' + esc(row.evidence) + '"' + (ticked[row.evidence] ? " checked" : "") + ">" +
			(row.picture ? thumb(row.picture) : "") +
			"<span>" + esc(row.label) + (row.read ? ' <span class="pim-muted">' + esc(t("read already")) + "</span>" : "") + "</span></label>";
	});
	html += '</fieldset><p class="pim-help">' + esc(t("The AI copies the words on each one into a note of its own. Nothing is filled in on the product. At most {0} at a time.", [s.most_sources])) + "</p>";
	html += howHtml(s.prompts, "source", view);
	return html + '<div class="pim-actions"><button class="pim-btn primary" data-act="source-read">' + esc(t("Read what is ticked")) + "</button></div>";
}

function sourceTextHtml(view) {
	if (!sourceShown(view)) return "";
	var s = view.source;
	var state = !s.name ? "" : s.checked ? pill({ tone: "green", label: t("Checked") }) : pill({ tone: "orange", label: t("Not checked yet") });
	return (
		'<details class="pim-card pim-source" data-keep-open="source"' + ((view.opened || {}).source ? " open" : "") + ">" +
		"<summary><span>" + esc(t("What the pack and papers say")) + "</span>" + state + "</summary>" +
		'<p class="pim-help pim-top-help">' + esc(t("One text of everything read from the pack, the photos and the papers. Once a person has checked it, the AI works from it.")) + "</p>" +
		sourceStateHtml(s) +
		sourceButtons(s) +
		sourceReadHtml(view) +
		"</details>"
	);
}
