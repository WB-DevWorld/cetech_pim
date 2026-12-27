// What the buttons of the words for a language, place or shop do.
// Included in start() of pim_home.js, which holds the names used here and says how the page is put together.

// ---- Words for a language, a place or a shop ------------------------------------------

// Which words are on the page. With none chosen it is the main text in the catalogue's language.
function wordsAt() {
	var words = view.local || { locale: (view.product.words || {}).main_locale, place: "", shop: "" };
	return { product: view.id, locale: words.locale, place: words.place, shop: words.shop };
}

// A formatted text is written in one box and kept in two: with its layout, and as plain words. The to-do
// list, the dark button and the hint under the box read the plain ones.
var PLAIN = { long_html: "long_description", short_html: "short_description" };

// One save after the other, each box as it is left. The boxes themselves are not drawn again. What the
// server has not answered for yet waits in `words_waiting`, and stays there when the line is down.
function saveLocal(box, value) {
	var page = view;
	var mine = view.local;
	mine.boxes[box] = value;
	mine.had = mine.had || {};
	var row = { box: box, value: value, words: mine, at: wordsAt(), seen: mine.had[box], known: box in mine.had };
	page.words_waiting = page.words_waiting.filter(function (other) {
		if (other.going || other.words !== mine || other.box !== box) return true;
		// Never sent: what the box held before is still what the first of them saw.
		row.seen = other.seen;
		row.known = other.known;
		return false;
	});
	page.words_waiting.push(row);
	sendLocal(page).catch(said);
}

// Sends every box that waits. The answer comes when all are with the server, and is an error when one is not.
function sendLocal(page) {
	if (page.local_saving) return page.local_saving;
	if (!page.words_waiting.length) return Promise.resolve();
	if (page === view) saved(t("Saving…"));
	function ended(work) {
		return function (answer) {
			page.local_saving = null;
			return work(answer);
		};
	}
	page.local_saving = nextLocal(page).then(
		ended(function () {
			if (page === view) savedAll();
		}),
		ended(function (error) {
			if (page === view) {
				saved(t("Not saved"), "bad");
				if (!refused(error)) offerAgain();
			}
			throw error;
		})
	);
	page.local_saving.catch(function () {});
	return page.local_saving;
}

function nextLocal(page) {
	var row = page.words_waiting[0];
	if (!row) return Promise.resolve();
	function done() {
		page.words_waiting = page.words_waiting.filter(function (other) {
			return other !== row;
		});
	}
	var changes = {};
	var seen = {};
	changes[row.box] = row.value;
	if (row.known) seen[row.box] = row.seen;
	row.going = true;
	return call(LOCAL + "save", Object.assign({ changes: JSON.stringify(changes), seen: JSON.stringify(seen) }, row.at)).then(
		function (words) {
			done();
			if (words.clashes) tookLocalClash(words, row.at, row.box, row.value);
			else {
				row.words.had[row.box] = localValues(words)[row.box];
				page.words_waiting.forEach(function (other) {
					if (other.words !== row.words || other.box !== row.box) return;
					other.seen = row.words.had[row.box];
					other.known = true;
				});
			}
			if (view === page && view.local === row.words) localArrived(row.words, words, row.box);
			return nextLocal(page);
		},
		function (error) {
			row.going = false;
			if (!refused(error)) throw error;
			// The server said why it does not take this one: it is given up, and the others go on.
			done();
			return nextLocal(page).then(function () {
				throw error;
			});
		}
	);
}

// The answer to a save of words: everything beside the boxes is drawn again.
function localArrived(mine, words, box) {
	["stage", "back", "sent_back_reason", "can_send", "live", "name", "look_again", "phrases", "copy_note", "can_copy", "ask_before_send", "same_as"].forEach(function (key) {
		mine[key] = words[key];
	});
	if (PLAIN[box] && words.boxes) mine.boxes[PLAIN[box]] = words.boxes[PLAIN[box]];
	[].forEach.call(el.querySelectorAll("[data-instead]"), function (hint) {
		hint.textContent = insteadHtml(mine, hint.dataset.instead);
		hint.hidden = !hint.textContent;
	});
	var step = el.querySelector(".pim-local-step");
	if (step) step.innerHTML = localStepHtml(mine, pathOn(view), pathOn(view) && shopSends(view));
	[].forEach.call(el.querySelectorAll("[data-back-for]"), function (note) {
		note.innerHTML = backNoteHtml(mine, note.dataset.backFor);
	});
	var phrases = el.querySelector(".pim-local-phrases");
	if (phrases) phrases.innerHTML = phrasesHtml(mine);
	var copied = el.querySelector(".pim-local-copied");
	if (copied) copied.innerHTML = copiedHtml(mine);
	var same = el.querySelector(".pim-local-same");
	if (same) same.innerHTML = sameAsHtml(mine);
	if (!pathOn(view)) return;
	if (words.shop && !shopTextSaved(view, words)) askDestinations();
	pathFresh();
}

function tookLocalClash(words, at, box, typed) {
	if (view.name !== "product" || view.id !== at.product) return tellLeftBehind(words.clashes);
	function here(answer) {
		if (view.local && ["locale", "place", "shop"].every(function (key) { return (view.local[key] || "") === (at[key] || ""); })) view.local = answer;
		redraw();
	}
	words.clashes.forEach(function (row) {
		addClash(
			Object.assign({ key: ["local", at.locale, at.place, at.shop, row.box].join(".") }, row, {
				label: row.label + ", " + words.label,
				keepMine: function () {
					var changes = {};
					var seen = {};
					changes[box] = typed;
					seen[box] = row.now;
					return call(LOCAL + "save", Object.assign({ changes: JSON.stringify(changes), seen: JSON.stringify(seen) }, at)).then(function (answer) {
						if (answer.clashes) return tookLocalClash(answer, at, box, typed);
						here(answer);
					});
				},
				keepTheirs: function () {
					return call(LOCAL + "text", at).then(here);
				},
			})
		);
	});
}

// The answer is null where the person went on to another market or page before it came: it is about words
// that are no longer on the page, so nothing on the page changes. What was done is said all the same.
function stepLocal(method, button, args, done) {
	var page = view;
	var mine = view.local;
	var at = Object.assign(wordsAt(), args || {});
	busy(button, true);
	return sendLocal(page)
		.then(function () {
			return call(LOCAL + method, at);
		})
		.then(
			function (words) {
				var moved = view !== page || view.local !== mine;
				frappe.show_alert({ message: esc(moved && words.label ? words.label + ": " + done : done), indicator: "green" });
				if (moved) return null;
				view.local = words;
				redraw();
				// The list of this product's destinations says how far each is: read it again.
				if (pathOn(view) && view.step === "words") {
					askDestinations().then(function () {
						var on = el.querySelector(".pim-stage-on");
						var stood = on && on === on.ownerDocument.activeElement;
						drawWhenFree();
						if (stood) focus(".pim-stage-on");
					});
				}
				return words;
			},
			function (error) {
				busy(button, false);
				if (view === page && unsaved(page)) notMoved(error);
				throw error;
			}
		);
}

// What was done, with the shop whose words they are where they are a shop's.
function checkedWords(plain, named) {
	var name = view.local.shop_name;
	return name ? named.replace("{0}", name) : plain;
}

// Whoever checks a shop's words is done with Step 3 once they are answered. The way on is on Review
// and publish: what was just done, then the next that waits for them, or how it went. Somebody who
// may still change the product stays, and the way on there leads to the next that waits.
function wordsChecked(words, did) {
	if (!words || !pathOn(view) || view.step !== "words") return;
	view.after = words.next || null;
	if (!view.product.can_edit) return pathShow("publish", "", { words: did, name: words.shop_name || words.label, label: words.label, with: (words.back || {}).with || "" });
	view.words_answered = words.name;
	pathFresh();
}

// What the reason can be about, for the window that asks why words go back.
function reasonBoxes() {
	return {
		label: t("What is it about?"),
		help: t("The page then opens there for whoever puts it right."),
		options: [{ label: t("All of it, or more than one box"), value: "" }].concat(
			["search_words", "title", "short_description", "long_description"].map(function (box) {
				return { label: boxName(box), value: box };
			})
		),
	};
}

// The one picker (D74): the shop first, then its country, the place and the language. What it lists is
// worked out in pim_home_words.js. With `to.copy` the row that is pressed gets a copy of the words on
// the page; without it the row is opened.
function pickWords(to) {
	to = to || {};
	call(LOCAL + "choices", { product: view.id, shop: to.shop || "" }).then(function (answer) {
		var sheet = scope.document.createElement("dialog");
		var heading = wordsSheetTitle(to);
		sheet.className = "pim-sheet";
		sheet.setAttribute("aria-label", heading);
		sheet.innerHTML =
			'<div class="pim-sheet-head"><h2>' +
			esc(heading) +
			'</h2><button class="pim-btn small" data-close aria-label="' +
			esc(t("Close")) +
			'">' +
			icon("close") +
			'</button></div><div class="pim-search">' +
			icon("search") +
			'<input type="search" aria-label="' +
			esc(t("Search")) +
			'" placeholder="' +
			esc(t("Type a shop, a country, a city or a language")) +
			'"></div><div class="pim-options"></div>';
		el.appendChild(sheet);
		var box = sheet.querySelector("input");
		var list = sheet.querySelector(".pim-options");
		function fill() {
			list.innerHTML = wordsOptionsHtml(answer, to, box.value) || '<p class="pim-muted pim-none">' + esc(t("Nothing found. A PIM Manager adds a place under Places.")) + "</p>";
		}
		function finish() {
			sheet.close();
			sheet.remove();
		}
		box.addEventListener("input", fill);
		sheet.addEventListener("cancel", function (event) {
			event.preventDefault();
			finish();
		});
		sheet.addEventListener("click", function (event) {
			var hit = event.target.closest("button");
			if (event.target === sheet || (hit && "close" in hit.dataset)) return finish();
			if (!hit) return;
			if ("all" in hit.dataset) {
				to.all = true;
				return fill();
			}
			finish();
			if ("back" in hit.dataset) return pickWords({ copy: to.copy });
			if ("shop" in hit.dataset) return pickWords({ shop: hit.dataset.shop, shopName: hit.dataset.label, copy: to.copy });
			if ("main" in hit.dataset) {
				view.local = null;
				return redraw();
			}
			var row = answer.rows[Number(hit.dataset.index)];
			var at = { product: view.id, locale: row.locale, place: row.place, shop: to.shop || "" };
			(to.copy ? copyWords(at) : call(LOCAL + "text", at)).then(function (words) {
				view.local = words;
				shopArrived();
				redraw();
				var button = el.querySelector('[data-act="words-for"]');
				if (button) button.focus();
			}, said);
		});
		sheet.showModal();
		fill();
	}, said);
}

// A copy of the words on the page for another shop, place or language. Where that one has words
// already, nothing is copied and they are opened.
function copyWords(at) {
	var from = wordsAt();
	return call(LOCAL + "copy", { product: view.id, locale: from.locale, place: from.place, shop: from.shop, to_locale: at.locale, to_place: at.place, to_shop: at.shop }).then(function (words) {
		frappe.show_alert(
			words.copied
				? { message: esc(t("Copied. Now change what is different there.")), indicator: "green" }
				: { message: esc(t("There are words for {0} already, so nothing was copied. Here they are.", [words.label])), indicator: "orange" }
		);
		return words;
	});
}

Object.assign(acts, {
	"edit-anyway": function () {
		view.edit_anyway = true;
		redraw();
		focus(".pim-editor-long .ql-editor");
	},
	"local-suggest": function (button) {
		busy(button, true);
		stepLocal("suggest", button, howNow("local"), t("The AI is writing")).then(function (words) {
			if (words) howUsed("local");
		}, said);
	},
	"local-answer": function (button) {
		var use = button.dataset.use === "1";
		stepLocal("answer", button, { box: button.dataset.for, use: use ? 1 : 0 }, use ? t("Saved") : t("Left out")).catch(said);
	},
	"words-for": function () {
		allSaved().then(function () {
			pickWords();
		}, notMoved);
	},
	"local-copy": function () {
		allSaved().then(function () {
			pickWords({ copy: true });
		}, notMoved);
	},
	"words-shop": function (button) {
		var to = { shop: button.dataset.shop, shopName: button.dataset.label };
		allSaved().then(function () {
			pickWords(to);
		}, notMoved);
	},
	"local-send": function (button) {
		var mine = view.local;
		function send() {
			stepLocal("send", button, null, t("Sent for checking")).then(function (words) {
				// The button is gone with its task: the focus goes to the way on.
				if (words && pathOn(view)) focus(".pim-stage-on");
			}, said);
		}
		// Words for every shop are asked about once, while PIM Settings asks for this advice (D74).
		function advised() {
			if (!mine.ask_before_send || mine.asked_before_send) return send();
			frappe.confirm(esc(mine.ask_before_send), function () {
				mine.asked_before_send = true;
				send();
			});
		}
		// The same words as another shop's (D81): asked every time while it is so, and the dark
		// button is the one that sends nothing.
		if (!mine.same_as) return advised();
		askSameWords(mine.same_as, advised);
	},
	"local-approve": function (button) {
		stepLocal("approve", button, null, checkedWords(t("Approved"), t("The words for {0} are approved"))).then(function (words) {
			wordsChecked(words, "approved");
		}, said);
	},
	"local-still-right": function (button) {
		stepLocal("still_right", button, null, checkedWords(t("Kept as they are"), t("The words for {0} stay as they are"))).then(function (words) {
			wordsChecked(words, "still_right");
		}, said);
	},
	"local-back": function (button) {
		if (view.local.own) return stepLocal("send_back", button, null, t("Taken back")).catch(said);
		askReason(function (reason, about) {
			return stepLocal("send_back", button, { reason: reason, about: about }, checkedWords(t("Sent back"), t("The words for {0} were sent back"))).then(function (words) {
				wordsChecked(words, "sent_back");
			});
		}, reasonBoxes());
	},
});
