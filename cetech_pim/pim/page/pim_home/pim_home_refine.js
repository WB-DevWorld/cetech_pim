// Pictures refined by AI (D78): tick pictures, say how it should be done, start; then each result
// beside its photo, to keep or not, or to have done again. Nothing is drawn while it is switched off.
// Included in pim_home.js, which holds the names used here and says how the page is put together.

// The product's pictures that can be ticked, each with why it cannot be just now.
function refineChoices(p) {
	var known = {};
	p.pictures.forEach(function (picture) {
		known[picture.product_media] = picture;
	});
	return p.refine.pictures
		.filter(function (row) {
			return known[row.product_media];
		})
		.map(function (row) {
			var picture = known[row.product_media];
			return { id: row.product_media, label: picture.alt_text || picture.label, url: picture.url, state: row.state };
		});
}

function refineWhyNot(state) {
	if (state === "busy") return t("being refined now");
	if (state === "result") return t("its refined picture waits above");
	if (state === "web") return t("kept at a web address, so it cannot be sent");
	return "";
}

// What is sent when Refine what is ticked is pressed: the ticked ones that can still be sent.
function refineTicked(view) {
	var ticked = view.refine_ticked || {};
	return refineChoices(view.product)
		.filter(function (row) {
			return ticked[row.id] && !row.state;
		})
		.map(function (row) {
			return row.id;
		});
}

// One result beside its photo. Nothing of it is on the product until somebody keeps it.
function refineResultHtml(result, view) {
	var r = view.product.refine;
	var html =
		'<div class="pim-sub pim-refined" data-result="' + esc(result.name) + '"><div class="pim-two">' +
		'<figure><img alt="' + esc(t("The photo as it is: {0}", [result.label])) + '" src="' + esc(result.original_url) + '"><figcaption>' + esc(t("The photo")) + "</figcaption></figure>" +
		'<figure><img alt="' + esc(t("The picture refined by AI: {0}", [result.label])) + '" src="' + esc(result.copy_url) + '"><figcaption>' + esc(t("Refined by AI")) + "</figcaption></figure></div>";
	html += "<p>" + esc(t("Compare the two. Are the goods the same: their shape, their colour, every label and word on them, and how many there are?")) + "</p>";
	html += '<p class="pim-muted">' + esc(t("Asked for: {0}.", [result.how || t("As usual")])) + (result.added ? " " + esc(t("Added: {0}", [result.added])) : "") + "</p>";
	html +=
		'<div class="pim-actions"><button class="pim-btn primary" data-act="refine-decide" data-copy="' + esc(result.name) + '" data-decision="keep" data-shops="every">' + esc(t("Keep it for every shop")) + "</button>" +
		'<button class="pim-btn" data-act="refine-decide" data-copy="' + esc(result.name) + '" data-decision="keep" data-shops="chosen">' + esc(t("Keep it for the shops I choose")) + "</button>" +
		'<button class="pim-btn" data-act="refine-decide" data-copy="' + esc(result.name) + '" data-decision="reject">' + esc(t("Do not keep it")) + "</button>";
	if (r.may_start && view.refine_again !== result.name) {
		html += '<button class="pim-btn link" data-act="refine-again-open" data-copy="' + esc(result.name) + '">' + esc(t("Do this one again")) + "</button>";
	}
	html += "</div>";
	if (r.may_start && view.refine_again === result.name) {
		html +=
			'<div class="pim-refine-again"><p class="pim-help">' + esc(t("The photo is sent again, with what you choose or add here. The picture above is then not kept.")) + "</p>" +
			howHtml(r.prompts, "refine-again", view) +
			'<div class="pim-actions"><button class="pim-btn primary" data-act="refine-again" data-copy="' + esc(result.name) + '">' + esc(t("Do it again")) + "</button>" +
			'<button class="pim-btn" data-act="refine-again-close">' + esc(t("Leave it")) + "</button></div></div>";
	}
	return html + '<div class="pim-error" role="alert" hidden></div></div>';
}

// The pictures to refine: a list with ticks, once somebody asks for it.
function refineStartHtml(view) {
	var p = view.product;
	var r = p.refine;
	if (!r.may_start) return "";
	var choices = refineChoices(p);
	if (!choices.length) return "";
	if (!view.refine_choosing) return '<div class="pim-sub"><button class="pim-btn" data-act="refine-choose">' + esc(t("Refine pictures with AI")) + "</button></div>";
	var ticked = view.refine_ticked || {};
	var html = '<div class="pim-sub pim-refine-start"><fieldset class="pim-source-list"><legend>' + esc(t("Refine these pictures")) + "</legend>";
	choices.forEach(function (row, index) {
		var id = "pim-refine-" + index;
		var why = refineWhyNot(row.state);
		html +=
			'<label class="pim-source-row" for="' + id + '"><input type="checkbox" id="' + id + '" data-act="refine-tick" data-picture="' + esc(row.id) + '"' + (ticked[row.id] && !why ? " checked" : "") + (why ? " disabled" : "") + ">" +
			thumb(row.url) +
			"<span>" + esc(row.label) + (why ? ' <span class="pim-muted">' + esc(why) + "</span>" : "") + "</span></label>";
	});
	html += '</fieldset><p class="pim-help">' + esc(t("The AI may change the background, the light and the crop, never the goods. Each photo is kept, and you compare every result with it before it is used. At most {0} at a time.", [r.most])) + "</p>";
	html += howHtml(r.prompts, "refine", view);
	html += '<p class="pim-help">' + esc(t("As usual is a plain white background, a soft shadow and even light.")) + "</p>";
	return (
		html +
		'<div class="pim-actions"><button class="pim-btn primary" data-act="refine-start">' + esc(t("Refine what is ticked")) + "</button>" +
		'<button class="pim-btn" data-act="refine-close">' + esc(t("Not now")) + '</button></div><div class="pim-error" role="alert" hidden></div></div>'
	);
}

function refineHtml(view) {
	var p = view.product;
	var r = p.refine;
	if (!r || !p.can_edit) return "";
	var html = r.results
		.map(function (result) {
			return refineResultHtml(result, view);
		})
		.join("");
	if (r.working) {
		var words = r.working === 1 ? t("The AI is refining 1 picture. You can go on meanwhile.") : t("The AI is refining {0} pictures. You can go on meanwhile.", [r.working]);
		html += '<div class="pim-sub pim-ai" role="status">' + esc(r.waits || words) + "</div>";
	} else if (r.message) {
		html += '<div class="pim-sub pim-note">' + esc(r.message) + "</div>";
	}
	return html + refineStartHtml(view);
}
