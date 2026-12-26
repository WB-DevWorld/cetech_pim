// My Work, the list of products, and the PIM Manager's list of Google categories.
// Included in pim_home.js, which holds the names used here and says how the page is put together.

function rowHtml(row) {
	var hint = [row.brand, row.kind].filter(Boolean).join(" · ");
	return (
		'<a class="pim-row" href="/desk/pim-home/product/' +
		encodeURIComponent(row.name) +
		(row.part ? "/" + encodeURIComponent(row.part) : "") +
		'" data-go="product" data-name="' +
		esc(row.name) +
		'"' +
		(row.part ? ' data-part="' + esc(row.part) + '"' : "") +
		(row.words_for ? ' data-words="' + esc(JSON.stringify(row.words_for)) + '"' : "") +
		">" +
		thumb(row.picture) +
		'<span class="pim-row-main"><span class="pim-row-name">' +
		esc(row.product_name) +
		'</span><span class="pim-muted">' +
		esc(hint) +
		'</span></span><span class="pim-row-end">' +
		pill(row.stage) +
		(row.left ? '<span class="pim-muted">' + esc(t("{0} left to do", [row.left])) + "</span>" : "") +
		"</span></a>"
	);
}

// What to do on a page with nothing on it, for somebody's first day.
function firstStep(data) {
	if (data.can_add) return t("To start, press Add a product, or find a product below to go on with it.");
	if (data.checks) return t("When somebody sends a product for checking, it stands here and you get a note under the bell.");
	return t("Find a product below to read it.");
}

function homeHtml(data) {
	var html = '<div class="pim-top"><div><h1>' + esc(data.first_name ? t("Hello {0}", [data.first_name]) : t("Hello")) + "</h1>";
	html +=
		'<p class="pim-muted">' +
		esc(data.groups.length || (data.photos || []).length ? t("Here is what needs you, first things first.") : t("Nothing is waiting for you.") + " " + firstStep(data)) +
		"</p></div>";
	if (data.can_add) {
		html +=
			'<button class="pim-btn primary big" data-go="add">' + icon("plus") + esc(t("Add a product")) + "</button>";
	}
	html += "</div>" + searchHtml("", t("Find a product by name, brand or code"));
	data.groups.forEach(function (group) {
		html += '<section class="pim-card"><h2>' + esc(group.title) + ' <span class="pim-count">' + group.count + "</span></h2>";
		html += group.rows.map(rowHtml).join("");
		if (group.opens) {
			html += '<button class="pim-btn" data-go="' + esc(group.opens) + '">' + esc(t("Read the reasons and decide")) + "</button>";
		} else if (group.count > group.rows.length) {
			html += '<button class="pim-btn link" data-go="products">' + esc(t("See all products")) + "</button>";
		}
		html += "</section>";
	});
	if ((data.photos || []).length) {
		html += '<section class="pim-card"><h2>' + esc(t("Photos waiting to become products")) + ' <span class="pim-count">' + data.photos.length + "</span></h2>";
		data.photos.slice(0, 6).forEach(function (row) {
			html +=
				'<a class="pim-row" href="/desk/pim-home/photos/' +
				encodeURIComponent(row.name) +
				'" data-go="photos" data-name="' +
				esc(row.name) +
				'">' +
				thumb(row.picture) +
				'<span class="pim-row-main"><span class="pim-row-name">' +
				esc(row.title) +
				'</span><span class="pim-muted">' +
				esc(count(row.count, "photo", "photos") + " · " + row.by) +
				"</span></span></a>";
		});
		html += "</section>";
	}
	var stages = [
		["draft", t("Drafts"), data.counts.drafts],
		["waiting", t("Being checked"), data.counts.waiting],
		["approved", t("Approved"), data.counts.approved],
	];
	html += '<section class="pim-stages" aria-label="' + esc(t("All products by stage")) + '">';
	stages.forEach(function (stage) {
		html +=
			'<button data-go="products" data-stage="' + stage[0] + '"><strong>' + stage[2] + "</strong>" + esc(stage[1]) + "</button>";
	});
	return html + "</section>";
}

// The PIM Manager's list: broad categories to decide on, then what is worth a look.
function googleListHtml(data) {
	var html = '<div class="pim-bar-top"><button class="pim-btn link back" data-go="home">' + esc(t("Back")) + '</button></div><div class="pim-top"><h1>' + esc(t("Google categories to decide on")) + "</h1></div>";
	html += '<p class="pim-muted">' + esc(t("Each of these has a category with more exact ones below it, and a reason. A broad category is not sent to Google. The product can be checked and sold meanwhile.")) + "</p>";
	if (!data.waiting.length) html += '<section class="pim-card"><p>' + esc(t("Nothing is waiting for you.")) + "</p></section>";
	data.waiting.forEach(function (row) {
		var data_name = ' data-name="' + esc(row.name) + '"';
		html += '<section class="pim-card" data-google="' + esc(row.name) + '">' + googleRowHtml(row);
		html += '<div class="pim-actions"><button type="button" class="pim-btn primary" data-act="google-confirm"' + data_name + ">" + esc(t("Confirm")) + "</button>";
		html += '<button type="button" class="pim-btn" data-act="google-choose"' + data_name + ">" + esc(t("Choose a better one")) + "</button>";
		html += '<button type="button" class="pim-btn" data-act="google-back"' + data_name + ">" + esc(t("Send back")) + "</button></div></section>";
	});
	data.look.forEach(function (group) {
		html += '<details class="pim-look"><summary>' + esc(group.title) + " (" + group.rows.length + ")</summary>";
		html += group.rows.map(function (row) {
			return '<div class="pim-google-row">' + googleRowHtml(row) + "</div>";
		}).join("") + "</details>";
	});
	return html;
}

function googleRowHtml(row) {
	var html = '<h2><a href="/desk/pim-home/product/' + encodeURIComponent(row.name) + '" data-go="product" data-name="' + esc(row.name) + '">' + esc(row.product_name) + "</a></h2>";
	if (row.path) html += "<p>" + esc(row.path) + "</p>";
	var why = [row.reason, row.note].filter(Boolean).join(": ");
	if (why) html += '<p class="pim-muted">' + esc(why) + "</p>";
	if (row.alone) html += '<p class="pim-help">' + esc(t("Chosen and confirmed by {0}. Nobody else has looked.", [row.by])) + "</p>";
	else {
		if (row.by) html += '<p class="pim-help">' + esc(t("Asked for by {0}", [row.by])) + "</p>";
		if (row.confirmed_by) html += '<p class="pim-help">' + esc(t("Confirmed by {0}", [row.confirmed_by])) + "</p>";
	}
	return html;
}

function searchHtml(value, label) {
	return (
		'<form class="pim-search" data-form="search" role="search">' +
		icon("search") +
		'<input type="search" name="search" aria-label="' +
		esc(label) +
		'" placeholder="' +
		esc(label) +
		'" value="' +
		esc(value) +
		'"></form>'
	);
}

function productsHtml(view) {
	var chips = [
		["", t("All")],
		["draft", t("Drafts")],
		["waiting", t("Being checked")],
		["approved", t("Approved")],
	];
	var html = '<div class="pim-top"><h1>' + esc(t("Products")) + "</h1>";
	if (view.can_add) {
		html += '<button class="pim-btn primary" data-go="add">' + icon("plus") + esc(t("Add a product")) + "</button>";
	}
	html += "</div>" + searchHtml(view.search, t("Find a product by name, brand or code"));
	html += '<div class="pim-chips">';
	chips.forEach(function (chip) {
		html +=
			'<button class="pim-chip" aria-pressed="' +
			(view.stage === chip[0]) +
			'" data-act="stage" data-stage="' +
			chip[0] +
			'">' +
			esc(chip[1]) +
			"</button>";
	});
	html += '</div><section class="pim-card pim-list">';
	if (view.rows.length) html += view.rows.map(rowHtml).join("");
	else {
		html += '<div class="pim-empty"><p>' + esc(view.search ? t("No product matches “{0}”.", [view.search]) : t("No products here yet.")) + "</p></div>";
	}
	html += "</section>";
	if (view.more) html += '<button class="pim-btn wide" data-act="more">' + esc(t("Show more")) + "</button>";
	return (
		html +
		'<p class="pim-foot"><a href="/desk/pim-product-model">' +
		esc(t("Change many at once, import or download a sheet")) +
		"</a></p>"
	);
}
