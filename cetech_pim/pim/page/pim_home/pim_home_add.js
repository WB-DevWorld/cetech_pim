// Starting a product: by its name, from ERPNext's stock items, or from photos.
// Included in pim_home.js, which holds the names used here and says how the page is put together.

// The two ways to start a product that is not typed in: from the goods, and from a stock item.
function addWaysHtml() {
	return (
		'<button class="pim-btn wide pim-from-photos" data-go="photos">' +
		icon("picture") +
		esc(t("The goods: start from photos")) +
		'</button><button class="pim-btn wide pim-from-photos" data-go="items">' +
		icon("search") +
		esc(t("A stock item in ERPNext: bring in stock items")) +
		"</button>"
	);
}

function addHtml(view) {
	var few = view.families.length <= 12;
	// Customers asked for it (pim_home_asked.js): its name is asked for at once, in their words.
	var asked = view.asked;
	var html =
		'<div class="pim-narrow"><button class="pim-btn link back" data-go="home">' +
		esc(t("Return to My Work")) +
		"</button><h1>" +
		esc(t("Add a product")) +
		"</h1>" +
		(asked !== undefined ? askedHeadHtml(view) : "") +
		(asked ? askedHaveItHtml() : "") +
		(asked
			? ""
			: '<p class="pim-muted">' +
				esc(t("What do you have in front of you?")) +
				"</p>" +
				addWaysHtml() +
				'<button class="pim-btn wide pim-from-photos" data-act="by-name" aria-controls="pim-by-name" aria-expanded="' +
				!!view.by_name +
				'">' +
				icon("plus") +
				esc(t("Only its name: type it in")) +
				"</button>") +
		'<form data-form="add" class="pim-card" id="pim-by-name"' +
		(asked || view.by_name ? "" : " hidden") +
		'><p class="pim-muted">' +
		esc(asked ? t("Not there? Two answers start it: its name and its kind. The photos are added when the goods come.") : t("Two answers start it. You can add the rest now or come back later.")) +
		"</p>";
	html +=
		'<div class="pim-field"><label for="pim-new-name">' +
		esc(t("What is it called?")) +
		'</label><input id="pim-new-name" name="product_name" autocomplete="off" maxlength="140" placeholder="' +
		esc(t("For example Claw Hammer 16oz")) +
		'"' +
		(asked ? ' value="' + esc(asked.words.slice(0, 140)) + '"' : "") +
		">" +
		(asked ? '<p class="pim-help">' + esc(t("These are the customers' words. Write the name staff know it by.")) + "</p>" : "") +
		"</div>";
	html += '<div class="pim-field"><span class="pim-label" id="pim-kind-label">' + esc(t("What kind of product is it?")) + "</span>";
	if (!view.families.length) {
		html += '<p class="pim-muted">' + esc(t("No kinds of product are set up yet.")) + "</p>";
	} else if (few) {
		html += '<div class="pim-chips" role="group" aria-labelledby="pim-kind-label">';
		view.families.forEach(function (family) {
			html +=
				'<button type="button" class="pim-chip" data-act="family" data-value="' +
				esc(family.value) +
				'" aria-pressed="' +
				(view.family === family.value) +
				'">' +
				esc(family.label) +
				"</button>";
		});
		html += "</div>";
	} else html += pickHtml("family", view.family, view.family_label, t("Choose the kind of product"));
	html +=
		kindHelp() +
		'</div><div class="pim-field"><span class="pim-label">' +
		esc(t("Pictures")) +
		' <span class="pim-muted">' +
		esc(t("you can add them later")) +
		'</span></span><div class="pim-pictures">' +
		view.files
			.map(function (file) {
				return '<span class="pim-picture"><img alt="" src="' + esc(file.preview) + '"></span>';
			})
			.join("") +
		addPictureHtml() +
		"</div></div>";
	return (
		html +
		"<div data-twins>" +
		twinsHtml(view.twins, asked) +
		'</div><div class="pim-error" role="alert" hidden></div><button class="pim-btn primary big wide" type="submit">' +
		esc(t("Save and continue")) +
		"</button></form>" +
		(asked ? askedOtherWaysHtml() : "") +
		"</div>"
	);
}

// The same product twice (D73): what the PIM already has that looks like what was typed. The new
// product is made only after the person has said that theirs is a different one.
function twinsHtml(rows, asked) {
	if (!(rows || []).length) return "";
	var html = '<div class="pim-note" role="alert"><strong>' + esc(t("The PIM may have this product already.")) + '</strong><ul class="pim-lines">';
	rows.forEach(function (row) {
		var words = !row.product
			? t("This looks like the stock item {0}, {1}, which ERPNext has.", [row.item, row.label])
			: row.code
				? t("This looks like {0}, {1}.", [row.code, row.label])
				: t("This looks like {0}.", [row.label]);
		html +=
			"<li><span><strong>" +
			esc(words) +
			'</strong><span class="pim-muted">' +
			esc([row.why, row.kind].filter(Boolean).join(" · ")) +
			"</span></span>" +
			(row.product
				? (asked ? '<button type="button" class="pim-btn small" data-act="asked-same" data-product="' + esc(row.product) + '">' + esc(t("This is the one they asked for")) + "</button>" : "") +
					'<button type="button" class="pim-btn small" data-go="product" data-name="' +
					esc(row.product) +
					'">' +
					esc(t("Open it")) +
					"</button>"
				: '<button type="button" class="pim-btn small" data-go="items">' + esc(t("Bring it in")) + "</button>") +
			"</li>";
	});
	return (
		html +
		"</ul><p>" +
		esc(asked ? t("Say that it is the one they asked for, or that yours is a different product.") : t("Open it, or say that yours is a different product.")) +
		'</p><button type="button" class="pim-btn" data-act="different">' +
		esc(t("Mine is a different product")) +
		"</button></div>"
	);
}

// Under every box that asks the kind: what to do when none fits.
function kindHelp() {
	return (
		'<p class="pim-help">' +
		esc(t("The kind decides which details are asked for.")) +
		" " +
		(manages()
			? esc(t("None fits?")) + ' <a href="/desk/pim-product-family">' + esc(t("Add a kind, or take a ready-made one")) + "</a>"
			: esc(t("None fits? Do not take a wrong one.")) + ' <button type="button" class="pim-btn link small" data-act="ask-manager">' + esc(t("Ask a PIM Manager for it")) + "</button>") +
		"</p>"
	);
}

// Two names with no word in common are probably not the same goods.
function alike(product, item) {
	function words(text) {
		return plainLetters(text)
			.split(/[^a-z0-9]+/)
			.filter(function (word) {
				return word.length > 2 && /[a-z]/.test(word);
			});
	}
	var mine = words(product);
	var theirs = words(item);
	return !mine.length || !theirs.length || mine.some(function (word) {
		return theirs.some(function (other) {
			return other.indexOf(word) === 0 || word.indexOf(other) === 0;
		});
	});
}

// The one kind that every ticked item points to, or null.
function kindOf(chosen) {
	var kinds = Object.keys(chosen).map(function (code) {
		return chosen[code];
	});
	return kinds.length && kinds[0].value && kinds.every(function (kind) {
		return kind.value === kinds[0].value;
	}) ? kinds[0] : null;
}

// ---- Bringing in ERPNext's stock items ----------------------------------------------------

// Somebody who looks for goods that ERPNext has reads why they are not in the list, and adds them nowhere a second time.
function otherCompaniesHtml(others) {
	return (
		'<p class="pim-muted">' +
		esc(
			others === 1
				? t("Not in this list: 1 that belongs to a company your login does not cover. Do not add it as a new product. Ask somebody whose login covers that company to bring it in.")
				: t("Not in this list: {0} that belong to companies your login does not cover. Do not add them as new products. Ask somebody whose login covers that company to bring them in.", [others])
		) +
		"</p>"
	);
}

// The rows alone: they are drawn again while a person types, and the box keeps the focus.
function itemRowsHtml(view) {
	var html = '<section class="pim-card" aria-label="' + esc(t("Stock items")) + '">';
	if (!view.rows.length && !view.others) html += '<p class="pim-muted">' + esc(t("Nothing found. Try another word or another group.")) + "</p>";
	view.rows.forEach(function (row) {
		html +=
			'<label class="pim-row pim-tick"><input type="checkbox" data-act="tick" data-code="' +
			esc(row.code) +
			'"' +
			(view.chosen[row.code] ? " checked" : "") +
			">" +
			thumb(row.picture) +
			'<span class="pim-row-main"><span class="pim-row-name">' +
			esc(row.name) +
			'</span><span class="pim-muted">' +
			esc([row.name === row.code ? "" : row.code, row.brand, view.group ? "" : row.item_group, row.versions ? count(row.versions, "version", "versions") : ""].filter(Boolean).join(" · ")) +
			"</span></span></label>";
	});
	if (view.others) html += otherCompaniesHtml(view.others);
	html += "</section>";
	if (view.more) html += '<button class="pim-btn wide" data-act="more-items">' + esc(t("Show more")) + "</button>";
	return '<div class="pim-item-rows">' + html + "</div>";
}

function itemsHtml(view) {
	var chosen = Object.keys(view.chosen).length;
	var html =
		'<button class="pim-btn link back" data-go="add">' +
		esc(t("Back to Add a product")) +
		"</button><h1>" +
		esc(t("Bring in stock items")) +
		'</h1><p class="pim-muted">' +
		esc(t("ERPNext has these and the PIM does not yet. Choose some that are the same kind of product. Each becomes a draft, with its name, brand and picture from ERPNext. Nothing goes to a shop.")) +
		"</p>";
	if (view.result) html += broughtInHtml(view.result);
	// What was asked is done: the next step is the product, not an empty form.
	if (view.result && view.result.made.length && !view.result.failed.length && !view.again_items) {
		return html + '<button class="pim-btn wide" data-act="more-goods">' + esc(t("Bring in more stock items")) + "</button>";
	}
	if (!view.groups.length) {
		return (
			html +
			'<div class="pim-card">' +
			(view.others ? otherCompaniesHtml(view.others) : esc(t("Every stock item is in the PIM already."))) +
			"</div>"
		);
	}
	html += searchHtml(view.search, t("Find a stock item by name or code"));
	html += '<div class="pim-field"><label for="pim-item-group">' + esc(t("Item group in ERPNext")) + '</label><select id="pim-item-group" data-act="item-group"><option value="">' + esc(t("All of them")) + "</option>";
	view.groups.forEach(function (group) {
		html += '<option value="' + esc(group.name) + '"' + (group.name === view.group ? " selected" : "") + ">" + esc(group.name + " (" + group.items + ")") + "</option>";
	});
	html += "</select></div>" + itemRowsHtml(view);
	return (
		html +
		'<div class="pim-card pim-bring"><div class="pim-field"><span class="pim-label">' +
		esc(t("What kind of product are they?")) +
		"</span><div data-kind-box>" +
		itemsKindHtml(view) +
		'</div></div><div class="pim-error" role="alert" hidden></div><button class="pim-btn primary big wide" data-act="bring"' +
		(chosen ? "" : " disabled") +
		">" +
		esc(bringWords(chosen)) +
		"</button></div>"
	);
}

function itemsKindHtml(view) {
	return (
		pickHtml("family", view.family, view.family_label, t("Choose the kind of product")) +
		(view.family && view.family_offered ? '<p class="pim-help"><strong>' + esc(t("Suggested from the item group in ERPNext. Change it if it is wrong.")) + "</strong></p>" : "") +
		kindHelp()
	);
}

function bringWords(chosen) {
	if (!chosen) return t("Tick the stock items first");
	return chosen === 1 ? t("Start 1 product") : t("Start {0} products", [chosen]);
}

function broughtInHtml(result) {
	var html = '<section class="pim-card pim-brought" role="status">';
	if (result.made.length === 1) {
		var one = result.made[0];
		html +=
			"<h2>" + esc(t("1 draft product started")) + "</h2><p>" + esc(one.product_name) + (one.picture ? "" : ' <span class="pim-muted">' + esc(t("needs a picture")) + "</span>") +
			'</p><button class="pim-btn primary big wide" data-go="product" data-name="' + esc(one.name) + '">' + esc(t("Open it and fill in the rest")) + "</button>";
	} else if (result.made.length) {
		html += "<h2>" + esc(t("{0} draft products started", [result.made.length])) + '</h2><p class="pim-muted">' + esc(t("Open each one and fill in the rest.")) + '</p><ul class="pim-lines">';
		result.made.forEach(function (row) {
			html +=
				'<li><a href="/desk/pim-home/product/' +
				encodeURIComponent(row.name) +
				'" data-go="product" data-name="' +
				esc(row.name) +
				'">' +
				esc(row.product_name) +
				"</a>" +
				(row.picture ? "" : '<span class="pim-muted">' + esc(t("needs a picture")) + "</span>") +
				"</li>";
		});
		html += "</ul>";
	}
	if (result.failed.length) {
		html += "<h2>" + esc(result.failed.length === 1 ? t("1 was not started") : t("{0} were not started", [result.failed.length])) + '</h2><ul class="pim-lines">';
		result.failed.forEach(function (row) {
			html += "<li><span><strong>" + esc(row.label) + '</strong><span class="pim-muted">' + esc(row.message) + "</span></span>" + (row.set_up ? '<button class="pim-btn small" data-act="set-up" data-code="' + esc(row.code) + '">' + esc(t("Set up this kind for it")) + "</button>" : "") + "</li>";
		});
		html += "</ul>";
	}
	return html + "</section>";
}

// ---- Starting from photos (D37) -----------------------------------------------------------

function photosHtml(view) {
	var page = view.page;
	var html =
		'<div class="pim-narrow pim-check-in"><div class="pim-bar-top"><button class="pim-btn link back" data-go="add">' +
		esc(t("Back to Add a product")) +
		'</button><span class="pim-saved" role="status" aria-live="polite"></span></div><h1>' +
		esc(t("Start from photos")) +
		'</h1><p class="pim-muted">' +
		esc(page.taken_by ? t("{0} took these photos.", [page.taken_by]) : t("Take the ones that apply. Good light, no flash on shiny labels, one product at a time.")) +
		"</p>" +
		(page.many_at_once ? '<a class="pim-btn wide" href="/desk/pim-many-photos">' + esc(t("Photos of many products at once")) + "</a>" : "");
	var photos = barcodeHtml(view);
	[
		["pack", t("1. In its pack, still closed")],
		["item", t("2. The product, out of its pack")],
	].forEach(function (group) {
		photos += '<section class="pim-card"><h2>' + esc(group[1]) + '</h2><div class="pim-pictures">';
		page.slots.forEach(function (slot) {
			if (slot.group !== group[0]) return;
			var taken = page.photos.filter(function (photo) {
				return photo.slot === slot.slot;
			});
			taken.forEach(function (photo) {
				photos += photoHtml(photo);
			});
			if (!taken.length || page.many.indexOf(slot.slot) !== -1) photos += slotHtml(slot);
		});
		photos += "</div></section>";
	});
	photos += measuresHtml(view) + voiceHtml(view);
	var step = '<div class="pim-photo-step">' + photoStepHtml(view) + "</div>";
	// Once there is something to answer, it comes first and the photos follow.
	return html + (asksWhat(view) ? step + photos : photos + step) + "</div>";
}

// D57, while a PIM Manager has switched it on: the barcode, read by the phone or typed. It comes
// before the photos, because goods that are here already need none.
function barcodeHtml(view) {
	var measures = view.page.measures;
	if (!measures) return "";
	var html = '<section class="pim-card pim-barcode"><h2>' + esc(t("Barcode")) + '</h2><form data-form="barcode">';
	html += field(t("The digits under the barcode"), barcodeBox("pim-pack-barcode", measures.barcode, ' name="barcode"'), {
		id: "pim-pack-barcode",
		help: t("Leave it empty if the pack has none."),
	});
	html += '<div class="pim-error" role="alert" hidden></div></form>';
	// With photos, the same list stands beside the name (makeHtml).
	if (!view.page.photos.length && measures.barcode && view.known) {
		html += view.known.length ? sameHtml(view.known, true) : '<p class="pim-help" role="status">' + esc(t("No goods here have this barcode yet. Take the photos.")) + "</p>";
	}
	return html + "</section>";
}

function barcodeBox(id, value, extra) {
	return (
		'<span class="pim-typed"><input id="' + id + '" inputmode="numeric" autocomplete="off" maxlength="20" value="' + esc(value || "") + '"' + (extra || "") + ">" +
		(canScan() ? '<button type="button" class="pim-btn" data-act="scan" data-into="' + id + '">' + esc(t("Scan")) + "</button>" : "") +
		"</span>"
	);
}

function canScan() {
	return Boolean(root.frappe && root.frappe.ui && root.frappe.ui.Scanner && root.navigator && root.navigator.mediaDevices);
}

// A scanner gives a short UPC-E code as its 8 digits; the number the maker was given has 12.
function wholeBarcode(text, format) {
	var code = String(text || "").trim();
	if (format !== "UPC_E" || !/^[01]\d{7}$/.test(code)) return code;
	var d = code.slice(1, 7);
	var last = d.charAt(5);
	var body = last <= "2" ? d.slice(0, 2) + last + "0000" + d.slice(2, 5) : last === "3" ? d.slice(0, 3) + "00000" + d.slice(3, 5) : last === "4" ? d.slice(0, 4) + "00000" + d.charAt(4) : d.slice(0, 5) + "0000" + last;
	return code.charAt(0) + body + code.charAt(7);
}

// D57: the size and weight, measured while the pack is in hand.
function measuresHtml(view) {
	var measures = view.page.measures;
	if (!measures || !view.page.photos.length) return "";
	return (
		'<section class="pim-card pim-measures"><h2>' + esc(t("Size and weight of the pack")) + '</h2><p class="pim-help">' +
		esc(t("Measure it closed, and weigh it, if you have a tape and a scale here. Whoever finishes the product finds it filled in.")) +
		'</p><form data-form="measures">' + measureBoxes(measures, measures, "pim-m") +
		(measures.measured ? '<p class="pim-help">' + esc(measures.measured) + "</p>" : "") +
		'<div class="pim-error" role="alert" hidden></div><button class="pim-btn wide" type="submit">' + esc(t("Save size and weight")) + "</button></form></section>"
	);
}

// D47, while a PIM Manager has switched it on: say what the photos do not show.
function voiceHtml(view) {
	var voice = view.page.voice;
	if (!voice || !view.page.photos.length) return "";
	var html = '<section class="pim-card pim-voice"><h2>' + esc(t("Voice note")) + "</h2>";
	if (view.recording) {
		html += '<p role="status">' + esc(t("Recording. Say what it is, how many came, and what is in the box.")) + '</p><button class="pim-btn primary big wide" data-act="voice-stop">' + esc(t("Stop")) + ' <span class="pim-voice-time" aria-hidden="true">' + clock(view.recording.seconds) + "</span></button>";
	} else if (view.sending_voice) {
		html += '<p role="status">' + esc(t("Keeping the recording…")) + "</p>";
	} else if (!voice.url && !voice.words) {
		html += '<p class="pim-help">' + esc(t("Say what the photos do not show, in up to {0} minutes. Leave out names and phone numbers of people.", [Math.round(voice.most_seconds / 60)]) + (voice.writes ? " " + t("OpenAI writes it down.") : "")) + "</p>";
		html += canRecord()
			? '<button class="pim-btn wide" data-act="voice-start">' + esc(t("Record a voice note")) + "</button>"
			: '<label class="pim-btn wide">' + esc(t("Add a recording")) + '<input class="pim-file" type="file" accept="audio/*" data-act="voice-file"></label>';
	} else {
		if (voice.url) html += '<audio controls preload="metadata" src="' + esc(voice.url) + '" aria-label="' + esc(t("The voice note")) + '"></audio>';
		if (voice.state === "Writing") html += '<p role="status">' + esc(voice.message || t("Writing it down… You need not wait for it.")) + "</p>";
		if (voice.state === "Could not write") html += '<div class="pim-note"><strong>' + esc(t("It could not be written down.")) + "</strong><p>" + esc(voice.message) + "</p></div>";
		html += field(t("What was said"), '<textarea id="pim-voice-words" rows="4" maxlength="4000" data-act="voice-words">' + esc(voice.words) + "</textarea>", {
			id: "pim-voice-words",
			help: voice.state === "Written" ? t("Correct what was heard wrong. It is kept with the product, and the recording is then removed.") : t("Listen and write it here. It is kept with the product, and the recording is then removed."),
		});
		if (voice.url && voice.writes && voice.state !== "Writing" && voice.state !== "Written") html += '<button class="pim-btn" data-act="voice-write">' + esc(t("Write it down for me")) + "</button> ";
		html += '<button class="pim-btn link" data-act="voice-remove">' + esc(t("Remove the voice note")) + "</button>";
	}
	return html + "</section>";
}

function clock(seconds) {
	return Math.floor(seconds / 60) + ":" + ("0" + (seconds % 60)).slice(-2);
}

function canRecord() {
	return Boolean(root.MediaRecorder && root.navigator && root.navigator.mediaDevices);
}

function slotHtml(slot) {
	return (
		'<label class="pim-picture add">' +
		icon("plus") +
		"<span>" +
		esc(slot.label) +
		'</span><input type="file" accept="image/jpeg,image/png,image/webp,image/gif" data-act="photo" data-slot="' +
		esc(slot.slot) +
		'"></label>'
	);
}

function photoHtml(photo) {
	return (
		'<span class="pim-picture' +
		(photo.take_again ? " again" : "") +
		'"><img alt="' +
		esc(photo.label) +
		'" src="' +
		esc(photo.url) +
		'"><span class="pim-photo-label">' +
		esc(photo.label) +
		'</span><button class="pim-btn small" data-act="remove-photo" data-photo="' +
		esc(photo.photo) +
		'">' +
		esc(photo.take_again ? t("Take again") : t("Remove")) +
		"</button>" +
		(photo.take_again ? '<span class="pim-help">' + esc(photo.take_again) + "</span>" : "") +
		"</span>"
	);
}

function asksWhat(view) {
	var page = view.page;
	if (!page.photos.length || page.read_state === "Reading") return false;
	return !page.reads || page.read_state !== "Not read" || !!view.typing;
}

// The step after the photos: read them, or say what it is. The next product can be photographed at any time.
function photoStepHtml(view) {
	var page = view.page;
	if (!page.photos.length) return '<p class="pim-muted">' + esc(t("The first photo starts it.")) + "</p>";
	var next = '<button class="pim-btn wide" data-act="next-photos">' + esc(t("Photograph the next product")) + '</button><p class="pim-help">' + esc(t("These photos stay under My Work until someone finishes them.")) + "</p>";
	if (page.read_state === "Reading") {
		return '<div class="pim-card" role="status"><h2>' + esc(t("Reading the photos…")) + "</h2><p>" + esc(page.read_message || t("This takes about a minute. You need not wait for it.")) + "</p>" + next + '<button class="pim-btn link" data-act="type-it">' + esc(t("Type it yourself instead")) + "</button></div>";
	}
	if (!asksWhat(view)) {
		return '<div class="pim-card"><button class="pim-btn primary big wide" data-act="read-photos">' + esc(t("Read the photos")) + '</button><p class="pim-help">' + esc(t("The AI reads the name, brand and details from them. You check what it read.")) + "</p>" + howHtml(page.prompts, "photos", view) + next + '<button class="pim-btn link" data-act="type-it">' + esc(t("Type it yourself instead")) + "</button></div>";
	}
	return makeHtml(view) + '<div class="pim-check-in-end">' + next + '<button class="pim-btn link" data-act="throw-away">' + esc(t("Remove these photos")) + "</button></div>";
}

// Goods that look the same. Before there are photos there is nothing to put with them, so it opens them.
function sameHtml(rows, open, chosen) {
	var html = '<div class="pim-note"><strong>' + esc(t("It may be here already:")) + '</strong><ul class="pim-lines">';
	rows.forEach(function (row) {
		var why = row.product ? row.why : open ? t("{0}. ERPNext has it, the PIM does not yet. Take the photos, then choose it here.", [row.why]) : t("{0}. ERPNext has it, the PIM does not yet.", [row.why]);
		html += "<li><span><strong>" + esc(row.label) + '</strong><span class="pim-muted">' + esc(why) + "</span></span>";
		if (row.product) {
			html += open
				? '<button type="button" class="pim-btn small" data-go="product" data-name="' + esc(row.product) + '">' + esc(t("Open it")) + "</button>"
				: '<button type="button" class="pim-btn small" data-act="same-goods" data-product="' + esc(row.product) + '">' + esc(t("It is this one")) + "</button>";
		}
		else if (!open) {
			html += '<button type="button" class="pim-btn small" data-act="same-item" data-item="' + esc(row.item) + '" aria-pressed="' + (chosen === row.item) + '">' + esc(chosen === row.item ? t("Chosen. Undo") : t("Bring in this item")) + "</button>";
		}
		html += "</li>";
	});
	return html + "</ul>" + (chosen ? "<p>" + esc(t("The photos and this stock item become one product when you save.")) + "</p>" : "") + "</div>";
}

function makeHtml(view) {
	var page = view.page;
	var form = view.form;
	var read = page.read_state === "Read";
	var html = '<form data-form="make" class="pim-card"><h2>' + esc(read ? t("Is this right?") : t("What is it?")) + "</h2>";
	if (page.read_state === "Could not read") {
		html += '<div class="pim-note"><strong>' + esc(t("The photos could not be read.")) + "</strong><p>" + esc(page.read_message) + "</p></div>";
	}
	if (page.same.length) {
		html += sameHtml(page.same, false, form.erp_item);
	}
	html += field(t("What is it called?"), '<input id="pim-new-name" name="product_name" autocomplete="off" maxlength="140" value="' + esc(form.product_name) + '">', {
		id: "pim-new-name",
		needed: true,
		help: t("Size first if it has one, then the brand and what it is, such as 20mm Total Drill Bit. No quantity."),
	});
	html += field(t("What kind of product is it?"), pickHtml("family", form.family, form.family_label, t("Choose the kind of product")) + kindHelp(), { needed: true });
	html += field(t("Brand"), pickHtml("brand", form.brand, form.brand, t("Choose a brand, or leave empty")), {
		help: page.read.brand_as_printed ? t("The pack says “{0}”, which is not in the list. Check the spelling, or ask a PIM Manager to add it.", [page.read.brand_as_printed]) : "",
	});
	html += field(t("Maker's model number"), '<input id="pim-new-model" name="manufacturer_model" value="' + esc(form.manufacturer_model) + '">', { id: "pim-new-model" });
	if (page.read.quantity) html += '<p class="pim-help">' + esc(t("One pack holds {0}. This is kept with the product.", [page.read.quantity])) + "</p>";
	if (page.read.versions.length) html += '<p class="pim-help">' + esc(t("Seen in the photos: {0}. You add these versions on the next page.", [page.read.versions.join(", ")])) + "</p>";
	var printed = page.photos.filter(function (photo) {
		return photo.text;
	});
	if (printed.length) {
		html += '<details class="pim-more"><summary>' + esc(t("See every word that was read")) + "</summary>";
		printed.forEach(function (photo) {
			html += "<p><strong>" + esc(photo.label) + "</strong><br>" + esc(photo.text).replace(/\n/g, "<br>") + "</p>";
		});
		html += "</details>";
	}
	return html + '<div class="pim-error" role="alert" hidden></div><button class="pim-btn primary big wide" type="submit">' + esc(t("Save and continue")) + "</button></form>";
}
