// My Work, the list of products, and the PIM Manager's list of Google categories.
// Included in pim_home.js, which holds the names used here and says how the page is put together.

// Where a press on a row leads. In steps (D81) that is the step the product has reached, the step
// of what the row is about, or Step 3 with the words of the shop the row names. The address says
// all of it, so a refresh and a kept link open the same view.
function rowRoute(row) {
	var route = ["product", row.name];
	if (!row.step) return row.part ? route.concat([row.part]) : route;
	var words = row.words_for;
	if (words) {
		route.push("step-3", words.shop || "-", words.locale);
		if (words.place) route.push(words.place);
		return route;
	}
	if (row.part === "pictures") return route.concat(["step-4"]);
	if (row.part === "words") return route.concat(["step-3"]);
	return route.concat([row.step.number ? "step-" + row.step.number : "review"]);
}

// Where the product stands, in the words its own page uses.
function rowStepWords(row) {
	var step = row.step;
	if (!step) return "";
	return step.number ? t("Step {0} of {1} · {2}", [step.number, step.of, step.title]) : step.title;
}

// What needs doing, in a few words. `group` is the heading of My Work the row stands under: the
// same product waits for a different thing from whoever checks it than from whoever wrote it.
function rowNext(row, group) {
	if (!row.step) return "";
	var stage = (row.stage || {}).key;
	if (row.words_for) {
		if (group === "local_phrases") return t("Add search phrases for this shop");
		if (stage === "sent_back") return t("Put these words right and send them again");
		if (stage === "check") return t("Check these words");
		if (stage === "approved") return t("The main text has changed: read these words again");
		if (stage === "suggested") return t("Read the suggested words, then keep or change them");
		return t("Finish these words and send them for checking");
	}
	if (group === "refined") return t("Look at the refined pictures, and keep or drop each one");
	if (group === "local_shared") return t("Write words of its own for each shop, or leave the main ones");
	if (row.not_taken) {
		return row.not_taken.shops.length
			? t("Read why {0} did not take it, and send it again", [row.not_taken.shops.join(", ")])
			: t("Look whether {0} has it, and say so", [row.not_taken.unsure.join(", ")]);
	}
	if (group === "google") return t("Decide on its Google category");
	if (group === "google_back") return t("Choose another Google category");
	if (stage === "sent_back") return t("Read why it came back and put it right");
	if (stage === "check") return group === "check" ? t("Check it, then pass it on or request changes") : t("A second person is checking it");
	if (stage === "approve") return group === "approve" ? t("Approve it or request changes") : t("It waits for a PIM Manager to approve it");
	if (stage === "changed") return t("Look at what changed since it was approved");
	if (stage !== "draft") return "";
	if (row.reopened) return t("It was opened for changes: change it and send it for review");
	return (
		{
			source: t("Add its photos and check what the pack says"),
			general: t("Fill in the general details and finish them"),
			words: t("Choose a shop and write its words"),
			pictures: t("Choose and check the pictures"),
			publish: t("Look at what is open and send it for review"),
		}[row.step.key] || ""
	);
}

function rowHtml(row, group) {
	var hint = [row.brand, row.kind].filter(Boolean).join(" · ");
	var route = rowRoute(row);
	var step = rowStepWords(row);
	var next = rowNext(row, typeof group === "string" ? group : "");
	return (
		'<a class="pim-row" href="/desk/pim-home/' +
		route.map(encodeURIComponent).join("/") +
		'" data-go="product" data-name="' +
		esc(row.name) +
		'"' +
		(row.step ? " data-route=\"" + esc(JSON.stringify(route)) + '"' : "") +
		(row.part ? ' data-part="' + esc(row.part) + '"' : "") +
		(row.words_for ? ' data-words="' + esc(JSON.stringify(row.words_for)) + '"' : "") +
		">" +
		thumb(row.picture) +
		'<span class="pim-row-main"><span class="pim-row-name">' +
		esc(row.product_name) +
		'</span><span class="pim-muted">' +
		esc(hint) +
		"</span>" +
		(step ? '<span class="pim-row-step">' + esc(step) + "</span>" : "") +
		(next ? '<span class="pim-row-next">' + esc(next) + "</span>" : "") +
		'</span><span class="pim-row-end">' +
		pill(row.stage) +
		(row.left ? '<span class="pim-muted">' + esc(t("{0} left to do", [row.left])) + "</span>" : "") +
		"</span></a>"
	);
}

// A link to a product that is not there: said on the page, with the ways on. Nothing is changed.
function missingHtml(id) {
	return (
		'<div class="pim-empty pim-missing"><h1 tabindex="-1">' +
		esc(t("This product is not here")) +
		"</h1><p>" +
		esc(t("Nothing is kept under “{0}”. It was removed, or the link is not complete. Nothing was changed.", [id])) +
		'</p><div class="pim-pair"><button type="button" class="pim-btn primary" data-go="home">' +
		esc(t("Return to My Work")) +
		'</button><button type="button" class="pim-btn" data-go="products">' +
		esc(t("Look for it in All products")) +
		"</button></div></div>"
	);
}

// The way back from a product names the list the person came from.
function leaveWords(view) {
	if (view && view.from === "products") return t("Return to All products");
	return view && view.from === "waiting" && view.from_title ? t("Return to “{0}”", [view.from_title]) : t("Return to My Work");
}

// What to do on a page with nothing on it, for somebody's first day.
function firstStep(data) {
	if (data.can_add) return t("To start, press Add a product, or find a product below to go on with it.");
	if (data.checks) return t("When somebody sends a product for checking, it stands here and you get a note under the bell.");
	return t("Find a product below to read it.");
}

// The mark of a script: its length and two sums of its characters, as services/page_script.py
// works them out on the server. Two scripts that differ have different marks.
function scriptMark(script) {
	var sum = 0;
	var mix = 0;
	for (var at = 0; at < script.length; at++) {
		var code = script.charCodeAt(at);
		sum = (sum + code) >>> 0;
		mix = (mix + code * ((at % 251) + 1)) >>> 0;
	}
	return script.length + "." + sum + "." + mix;
}

// The browser still runs an older script of this page after it was loaded again (see the top of
// pim_home.js). Said on the page, with the reload as a button. Nothing typed is lost on My Work.
function updatedHtml() {
	return (
		'<div class="pim-note pim-updated" role="status"><strong>' +
		esc(t("The PIM was updated and this browser still shows the page from before.")) +
		"</strong> " +
		esc(t("Reload to work with the new pages.")) +
		' <button type="button" class="pim-btn small" data-act="reload-page">' +
		esc(t("Reload now")) +
		"</button></div>"
	);
}

// The photos come after the groups of products, and are read like one of them.
function photoGroup(data) {
	var rows = data.photos || [];
	return rows.length ? [{ key: "photos", title: t("Photos waiting to become products"), count: data.photos_count || rows.length, rows: rows }] : [];
}

function photoRowHtml(row) {
	return (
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
		"</span></span></a>"
	);
}

function groupRowsHtml(group) {
	var one = { asked_for: askedRowHtml, photos: photoRowHtml }[group.key];
	return group.rows
		.map(function (row) {
			return one ? one(row) : rowHtml(row, group.key);
		})
		.join("");
}

// One group of My Work with all its rows, at an address of its own (pim-home/waiting/<group>).
function waitingHtml(group) {
	var html = '<div class="pim-bar-top"><button class="pim-btn link back" data-go="home">' + esc(t("Return to My Work")) + "</button></div>";
	if (!group.rows.length) {
		return html + '<div class="pim-empty"><h1 tabindex="-1">' + esc(group.title || t("Nothing is waiting here")) + "</h1><p>" + esc(t("Nothing in this list waits for you now.")) + "</p></div>";
	}
	html += '<div class="pim-top"><h1>' + esc(group.title) + ' <span class="pim-count">' + group.count + '</span></h1></div><section class="pim-card pim-list">' + groupRowsHtml(group) + "</section>";
	if (group.count > group.rows.length) html += '<button class="pim-btn wide" data-act="more-waiting">' + esc(t("Show more")) + "</button>";
	return html;
}

function homeHtml(data) {
	var html = (data.updated ? updatedHtml() : "") + '<div class="pim-top"><div><h1>' + esc(data.first_name ? t("Hello {0}", [data.first_name]) : t("Hello")) + "</h1>";
	html +=
		'<p class="pim-muted">' +
		esc(data.groups.length || (data.photos || []).length ? t("Here is what needs you, first things first.") : t("Nothing is waiting for you.") + " " + firstStep(data)) +
		"</p></div>";
	if (data.can_add) {
		html +=
			'<button class="pim-btn primary big" data-go="add">' + icon("plus") + esc(t("Add a product")) + "</button>";
	}
	html += "</div>" + searchHtml("", t("Find a product by name, brand or code"));
	data.groups.concat(photoGroup(data)).forEach(function (group) {
		html += '<section class="pim-card" data-group="' + esc(group.key) + '"><h2>' + esc(group.title) + ' <span class="pim-count">' + group.count + "</span></h2>" + groupRowsHtml(group);
		if (group.opens) {
			html += '<button class="pim-btn" data-go="' + esc(group.opens) + '">' + esc(t("Read the reasons and decide")) + "</button>";
		} else if (group.count > group.rows.length) {
			html += '<button class="pim-btn link" data-go="waiting" data-name="' + esc(group.key) + '">' + esc(t("See all {0}", [group.count])) + "</button>";
		}
		html += "</section>";
	});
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
	var html = '<div class="pim-bar-top"><button class="pim-btn link back" data-go="home">' + esc(t("Return to My Work")) + '</button></div><div class="pim-top"><h1>' + esc(t("Google categories to decide on")) + "</h1></div>";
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

// The rows of the product list, and the way to more of them. Drawn on their own while a person
// types in the search box, so that the box keeps what is being typed.
function listRowsHtml(view) {
	var html = '<div class="pim-list-rows"><section class="pim-card pim-list" aria-live="polite">';
	if (view.rows.length) {
		html += view.rows
			.map(function (row) {
				return rowHtml(row);
			})
			.join("");
	} else {
		html += '<div class="pim-empty"><p>' + esc(view.search ? t("No product matches “{0}”.", [view.search]) : t("No products here yet.")) + "</p></div>";
	}
	html += "</section>";
	if (view.more) html += '<button class="pim-btn wide" data-act="more">' + esc(t("Show more")) + "</button>";
	return html + "</div>";
}

// What the search box of My Work finds, shown under it without leaving My Work.
function foundHtml(search, answer) {
	var html = '<section class="pim-card pim-list pim-found" aria-live="polite"><h2>' + esc(t("Products that match “{0}”", [search])) + "</h2>";
	if (answer.rows.length) {
		html += answer.rows
			.map(function (row) {
				return rowHtml(row);
			})
			.join("");
	} else html += '<div class="pim-empty"><p>' + esc(t("No product matches “{0}”.", [search])) + "</p></div>";
	if (answer.more) html += '<button type="button" class="pim-btn link" data-act="found-all">' + esc(t("See all that match")) + "</button>";
	return html + "</section>";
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
	html += "</div>" + listRowsHtml(view);
	return (
		html +
		'<p class="pim-foot"><a href="/desk/pim-product-model">' +
		esc(t("Change many at once, import or download a sheet")) +
		"</a></p>"
	);
}
