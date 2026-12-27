// The pictures of a product, and which of them each shop shows.
// Included in pim_home.js, which holds the names used here and says how the page is put together.

// The first photos are asked for by a button; once there are some, more are added at the end of them.
function addPictureHtml(first) {
	if (first) {
		return (
			'<label class="pim-btn big" data-main="files">' +
			icon("plus") +
			esc(t("Add the photos")) +
			'<input class="pim-file" type="file" accept="image/jpeg,image/png,image/webp,image/gif" multiple data-act="files"></label>'
		);
	}
	return (
		'<label class="pim-picture add">' +
		icon("plus") +
		"<span>" +
		esc(t("Add pictures")) +
		'</span><input type="file" accept="image/jpeg,image/png,image/webp,image/gif" multiple data-act="files"></label>'
	);
}

// ---- What each shop shows (D42) -----------------------------------------------------------

var USUAL = "Shop's Usual";
var OWN = "Own Choice";
var KEPT = "Kept in the Shop";

function modeWords(mode) {
	return { Shared: t("The shared ones"), "Own Choice": t("Its own choice"), "Kept in the Shop": t("Left as the shop has them") }[mode] || mode;
}

function shopsSummary(shops) {
	var other = shops.rows.filter(function (row) {
		return row.now.pictures !== "Shared" || row.now.videos_and_documents !== "Shared";
	});
	if (!other.length) return t("The same in every shop");
	return t("Different in: {0}", [
		other
			.map(function (row) {
				return row.label;
			})
			.join(", "),
	]);
}

// One picture, video or document, with its tick. `at` is its place in the shop, from 0.
function shopFile(file, tick, at) {
	var name = file.label + (file.kind ? " (" + file.kind + ")" : "");
	var box = tick
		? '<input type="checkbox" data-act="' +
			tick.act +
			'" data-file="' +
			esc(file.id) +
			'"' +
			(tick.surface ? ' data-surface="' + esc(tick.surface) + '"' : "") +
			' aria-label="' +
			esc(name) +
			'"' +
			(tick.on ? " checked" : "") +
			(tick.locked ? " disabled" : "") +
			">"
		: "";
	var html = '<span class="pim-shop-file' + (tick && !tick.on ? " off" : "") + (file.group === "pictures" ? "" : " wide") + '"><label>';
	html += file.group === "pictures" ? '<img alt="' + esc(name) + '" src="' + esc(file.url) + '">' : '<span class="pim-shop-name">' + esc(name) + "</span>";
	html += box + "</label>";
	if (file.group === "pictures" && at === 0) html += '<span class="pim-main">' + esc(t("Main")) + "</span>";
	if (tick && tick.on && tick.surface && at > 0) {
		html +=
			'<button class="pim-btn small" data-act="shop-earlier" data-surface="' +
			esc(tick.surface) +
			'" data-file="' +
			esc(file.id) +
			'" aria-label="' +
			esc(t("Show {0} earlier", [name])) +
			'">' +
			esc(t("Earlier")) +
			"</button>";
	}
	return html + "</span>";
}

// The files of one group for one shop: chosen first, in the shop's order, then the others.
function shopFiles(shops, row, group) {
	var mine = shops.files.filter(function (file) {
		return file.group === group;
	});
	var shown = row.shown[group];
	var own = row.now[group] === OWN;
	var ordered = shown
		.map(function (id) {
			return mine.filter(function (file) {
				return file.id === id;
			})[0];
		})
		.filter(Boolean);
	if (row.now[group] === KEPT) {
		return '<p class="pim-muted">' + esc(t("Nothing is sent. What the shop's own staff put there stays.")) + "</p>";
	}
	if (own && shops.can_choose) {
		ordered = ordered.concat(
			mine.filter(function (file) {
				return shown.indexOf(file.id) === -1;
			})
		);
	}
	if (!ordered.length) return '<p class="pim-muted">' + esc(t("None.")) + "</p>";
	return (
		'<div class="pim-shop-files">' +
		ordered
			.map(function (file) {
				var at = shown.indexOf(file.id);
				var last = group === "pictures" && shown.length === 1 && at === 0;
				return shopFile(file, own && shops.can_choose ? { act: "shop-file", surface: row.surface, on: at !== -1, locked: last } : null, at);
			})
			.join("") +
		"</div>"
	);
}

function shopChoice(shops, row, group, label) {
	if (!shops.can_choose) return '<p class="pim-shop-mode"><span class="pim-muted">' + esc(label) + ":</span> " + esc(modeWords(row.now[group])) + "</p>";
	var id = "pim-shop-" + group + "-" + String(row.surface).replace(/[^A-Za-z0-9_-]/g, "_");
	var modes = [USUAL, "Shared", OWN];
	if (row.may_keep || row.picked[group] === KEPT) modes.push(KEPT);
	return (
		'<div class="pim-field"><label for="' +
		id +
		'">' +
		esc(label) +
		'</label><select id="' +
		id +
		'" class="form-control" data-act="shop-mode" data-surface="' +
		esc(row.surface) +
		'" data-group="' +
		group +
		'">' +
		modes
			.map(function (mode) {
				var words = mode === USUAL ? t("As usual for this shop: {0}", [modeWords(row.usual[group]).toLowerCase()]) : modeWords(mode);
				return '<option value="' + esc(mode) + '"' + (row.picked[group] === mode ? " selected" : "") + ">" + esc(words) + "</option>";
			})
			.join("") +
		"</select></div>"
	);
}

// `mine`: the shop being prepared (Step 4): its choice comes first and the other shops are folded.
function shopsHtml(p, mine, othersOpen) {
	var shops = p.shops;
	var others = shops.files.some(function (file) {
		return file.group !== "pictures";
	});
	var html = '<p class="pim-help">' + esc(t("Every shop shows the shared ones, unless you choose otherwise for it here. A picture is kept once and never copied, whatever you choose.")) + "</p>";
	html += '<div class="pim-shop"><h3>' + esc(t("The shared ones")) + "</h3>";
	if (shops.can_share) html += '<p class="pim-muted">' + esc(t("Untick one to keep it for the shops that choose it. The main picture is always shared.")) + "</p>";
	html += '<div class="pim-shop-files">';
	shops.files.forEach(function (file) {
		if (!shops.can_share && !file.shared) return;
		html += shopFile(file, shops.can_share ? { act: "share-file", on: file.shared, locked: file.is_main } : null, file.is_main ? 0 : -1);
	});
	html += "</div></div>";
	function block(row) {
		var one = '<div class="pim-shop" data-shop="' + esc(row.surface) + '"><h3>' + esc(row.surface === mine ? t("What {0} shows", [row.label]) : row.label) + (row.sold ? "" : ' <span class="pim-pill pim-gray">' + esc(t("Not sold here yet")) + "</span>") + "</h3>";
		one += shopChoice(shops, row, "pictures", t("Pictures")) + shopFiles(shops, row, "pictures");
		if (others) one += shopChoice(shops, row, "videos_and_documents", t("Videos and documents")) + shopFiles(shops, row, "videos_and_documents");
		return one + "</div>";
	}
	var first = shops.rows.filter(function (row) {
		return mine && row.surface === mine;
	});
	var rest = shops.rows.filter(function (row) {
		return first.indexOf(row) === -1;
	});
	html += first.map(block).join("");
	if (first.length && rest.length) {
		html += '<details class="pim-more pim-other-shops" data-keep="other-shops"' + (othersOpen ? " open" : "") + "><summary>" + esc(count(rest.length, "other shop", "other shops")) + "</summary>" + rest.map(block).join("") + "</details>";
	} else html += rest.map(block).join("");
	return html + '<p class="pim-help">' + esc(t("ERPNext's own screens and the till show one picture for each item: the one of its own version, or else the shared main one, where the store app is set to put it there.")) + "</p>";
}

// The shop's files after one is ticked, unticked or moved one place earlier.
function shopOrder(shops, surface, id, how) {
	var row = shops.rows.filter(function (row) {
		return row.surface === surface;
	})[0];
	var order = [];
	["pictures", "videos_and_documents"].forEach(function (group) {
		var list = row.shown[group].slice();
		var at = list.indexOf(id);
		var mine = shops.files.some(function (file) {
			return file.id === id && file.group === group;
		});
		if (mine && how === "on" && at === -1) list.push(id);
		if (at !== -1 && how === "off") list.splice(at, 1);
		if (at > 0 && how === "earlier") {
			list.splice(at, 1);
			list.splice(at - 1, 0, id);
		}
		// What a shop shows without a choice of its own is not its choice.
		if (row.now[group] === OWN) order = order.concat(list);
	});
	return order;
}

// What a picture is marked with: the versions it shows (D43), then the ways of selling (D77).
function shownVersions(picture) {
	return (picture.versions || [])
		.concat(picture.units || [])
		.map(function (row) {
			return row.label;
		})
		.join(", ");
}

// The page's pictures with one of them a place earlier; the main one stays first.
function pictureOrder(pictures, id) {
	var order = pictures.map(function (picture) {
		return picture.product_media;
	});
	var at = order.indexOf(id);
	if (at > 1) order.splice(at - 1, 0, order.splice(at, 1)[0]);
	return order;
}

// D46, while a PIM Manager has switched it on: each clean copy beside its photo, to choose from.
function whiteHtml(p) {
	var white = p.white_backgrounds;
	if (!white || !white.may || !p.can_edit || !p.pictures.length) return "";
	var html = "";
	white.copies.forEach(function (copy) {
		html +=
			'<div class="pim-sub pim-white"><div class="pim-two"><img alt="' + esc(t("The photo as it is")) + '" src="' + esc(copy.original_url) + '"><img alt="' + esc(t("The copy with a white background")) + '" src="' + esc(copy.copy_url) + '"></div><p>' +
			esc(t("Look at the edges. Is the whole product there?")) +
			'</p><button class="pim-btn primary" data-act="white-choose" data-copy="' + esc(copy.name) + '" data-decision="accept">' + esc(t("Use the white one")) +
			'</button> <button class="pim-btn" data-act="white-choose" data-copy="' + esc(copy.name) + '" data-decision="refuse">' + esc(t("Keep the photo")) + "</button></div>";
	});
	return html || '<div class="pim-sub"><button class="pim-btn" data-act="white">' + esc(t("Make the backgrounds white")) + '</button><div class="pim-error" role="alert" hidden></div></div>';
}

// `plain` is the first stage of the page: photos are added, taken away and marked with the pack they
// show. Which is the main one, the order, the words and the versions are chosen in the fourth stage.
function pictureStrip(p, plain) {
	var white = p.white_backgrounds;
	var whiteOne = Boolean(white && white.may && !white.copies.length && p.pictures.length > 1);
	var html = '<div class="pim-pictures">';
	p.pictures.forEach(function (picture, at) {
		html +=
			'<span class="pim-picture"><img alt="' +
			esc(picture.alt_text || picture.label) +
			'" src="' +
			esc(picture.url) +
			'">' +
			(picture.is_main ? '<span class="pim-main">' + esc(t("Main")) + "</span>" : "");
		if ((picture.versions || []).length || (picture.units || []).length) html += '<span class="pim-picture-shows">' + esc(t("Shows {0}", [shownVersions(picture)])) + "</span>";
		// D78: a picture the AI refined says so wherever it is shown.
		if (picture.made_with_ai) html += '<span class="pim-picture-shows pim-made-with-ai">' + esc(t("Refined with AI")) + "</span>";
		if (p.can_edit) {
			html += '<span class="pim-picture-tools">';
			if (!picture.is_main && !plain) {
				html += '<button class="pim-btn small" data-act="main" data-placement="' + esc(picture.product_media) + '">' + esc(t("Make main")) + "</button>";
			}
			// The main picture is always the first, so the one after it cannot go earlier.
			if (at > 1 && !plain) {
				html +=
					'<button class="pim-btn small" data-act="earlier" data-placement="' +
					esc(picture.product_media) +
					'" aria-label="' +
					esc(t("Show {0} earlier", [picture.alt_text || picture.label])) +
					'">' +
					esc(t("Earlier")) +
					"</button>";
			}
			if ((p.picture_versions || []).length && !plain) {
				html +=
					'<button class="pim-btn small" data-act="picture-versions" data-placement="' +
					esc(picture.product_media) +
					'" aria-label="' +
					esc(t("Say which version {0} shows", [picture.alt_text || picture.label])) +
					'">' +
					esc(t("Version")) +
					"</button>";
			}
			// Offered where the product is sold two ways or more, and where a mark is left to take off.
			if ((p.picture_units || []).length || (picture.units || []).length) {
				html +=
					'<button class="pim-btn small" data-act="picture-units" data-placement="' +
					esc(picture.product_media) +
					'" aria-label="' +
					esc(t("Say which pack {0} shows", [picture.alt_text || picture.label])) +
					'">' +
					esc(t("Pack")) +
					"</button>";
			}
			// D46: one picture's background on its own, while nothing waits to be chosen.
			if (whiteOne && !plain) {
				html +=
					'<button class="pim-btn small" data-act="white-one" data-placement="' +
					esc(picture.product_media) +
					'" aria-label="' +
					esc(t("Make the background of {0} white", [picture.alt_text || picture.label])) +
					'">' +
					esc(t("White")) +
					"</button>";
			}
			if (!plain) {
				html +=
					'<button class="pim-btn small" data-act="describe" data-placement="' +
					esc(picture.product_media) +
					'" aria-label="' +
					esc(picture.alt_text ? t("Described: {0}. Change it", [picture.alt_text]) : t("Say what this picture shows")) +
					'">' +
					(picture.alt_text ? icon("tick") : "") +
					esc(t("Words")) +
					"</button>";
			}
			html +=
				'<button class="pim-btn small" data-act="remove-picture" data-placement="' +
				esc(picture.product_media) +
				'" aria-label="' +
				esc(t("Remove this picture")) +
				'">' +
				icon("close") +
				"</button></span>";
		}
		html += "</span>";
	});
	if (p.can_edit) html += addPictureHtml(Boolean(p.path) && !p.pictures.length);
	return html + "</div>";
}
