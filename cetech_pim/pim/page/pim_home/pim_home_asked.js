// Products that customers asked for and the PIM does not have yet (D81 point 17). Included in
// pim_home.js, which holds the names used here and says how the page is put together.
//
// A store app says what customers wait for (services/asked_for.py). It shows as rows on My Work, as
// the words above the form that adds the product, and as one card on the page of a product that
// somebody waits for. Nothing here is ever the dark button of a step, and nothing stops a person.

// A row of My Work: the customers' words, who waits, and one press to the task.
function askedRowHtml(row) {
	return (
		'<a class="pim-row" href="/desk/pim-home/' +
		["add", "asked", row.key].map(encodeURIComponent).join("/") +
		'" data-go="asked" data-name="' +
		esc(row.key) +
		'">' +
		thumb("") +
		'<span class="pim-row-main"><span class="pim-row-name">' +
		esc(t("“{0}”", [row.words])) +
		'</span><span class="pim-muted">' +
		esc(row.line) +
		'</span><span class="pim-row-next">' +
		esc(t("Add the product, or say which one it is")) +
		'</span></span><span class="pim-row-end">' +
		(row.mark ? pill({ label: row.mark, tone: "orange" }) : "") +
		"</span></a>"
	);
}

function askedGroupHtml(group) {
	var more = group.count - group.rows.length;
	return group.rows.map(askedRowHtml).join("") + (more > 0 ? '<p class="pim-muted">' + esc(t("{0} more come up here as these are done.", [more])) + "</p>" : "");
}

// Above the form that adds it. `view.asked` is null where the address names something that waits no
// more, or that this login may not see: then the page says so, and adds a product as always.
function askedHeadHtml(view) {
	var asked = view.asked;
	if (!asked) {
		return (
			'<div class="pim-asked" role="status"><strong>' +
			esc(t("This is not on the list any more.")) +
			"</strong><p>" +
			esc(t("Somebody may have added the product already, or the customers do not wait for it now. Look for it under My Work before you add it.")) +
			"</p></div>"
		);
	}
	return (
		'<div class="pim-asked"><strong>' +
		esc(t("Customers asked for this: “{0}”", [asked.words])) +
		"</strong><p>" +
		esc([asked.line, asked.mark].filter(Boolean).join(" · ")) +
		"</p>" +
		(asked.go ? '<a class="pim-btn small" href="' + esc(asked.go) + '">' + esc(t("Look at the request")) + "</a>" : "") +
		"</div>"
	);
}

// Under the form: the PIM may have the product under another name, and the two other ways to start.
function askedOtherWaysHtml() {
	return (
		'<section class="pim-card"><h2>' +
		esc(t("Is it in the PIM already?")) +
		'</h2><p class="pim-muted">' +
		esc(t("Customers may call it something else. Choose it here, and the request goes on with it.")) +
		"</p>" +
		pickHtml("product", "", "", t("Choose the product they asked for"), "", " data-asked") +
		'</section><section class="pim-card"><h2>' +
		esc(t("Are the goods here, or is it a stock item?")) +
		'</h2><p class="pim-muted">' +
		esc(t("The request is not told of a product that is started in one of these ways. Come back to this page afterwards and choose it above.")) +
		"</p>" +
		addWaysHtml() +
		"</section>"
	);
}

// The card on the page of a product that customers wait for.
function askedCardHtml(p) {
	var asked = p.asked_for;
	if (!asked) return "";
	return (
		'<div class="pim-asked" role="status"><strong>' +
		esc(asked.line) +
		"</strong>" +
		(asked.why ? "<p>" + esc(asked.why) + "</p>" : "") +
		(asked.go && asked.label ? '<a class="pim-btn small" href="' + esc(asked.go) + '">' + esc(asked.label) + "</a>" : "") +
		"</div>"
	);
}

// Customers wait for a product that has no stock item, so nobody can have bought or received it, and
// it has no photo: the goods are not here, and Step 1 has nothing to ask. Once it has its stock item
// the goods may be here any day, and Step 1 asks for the photos as it does for every product.
function askedNotHere(view) {
	var asked = view.product.asked_for;
	return Boolean(asked && asked.state === "needs_item" && !view.product.pictures.length);
}
