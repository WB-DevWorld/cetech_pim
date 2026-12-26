// What the buttons of the words for a language, place or shop do.
// Included in start() of pim_home.js, which holds the names used here and says how the page is put together.

// ---- Words for a language, a place or a shop ------------------------------------------

function wordsAt() {
	return { product: view.id, locale: view.local.locale, place: view.local.place, shop: view.local.shop };
}

// One save after the other, each box as it is left. The boxes themselves are not drawn again.
function saveLocal(box, value) {
	var mine = view.local;
	var at = wordsAt();
	var changes = {};
	changes[box] = value;
	mine.boxes[box] = value;
	mine.had = mine.had || {};
	saved(t("Saving…"));
	view.local_saving = (view.local_saving || Promise.resolve())
		.catch(function () {})
		.then(function () {
			var seen = {};
			if (box in mine.had) seen[box] = mine.had[box];
			return call(LOCAL + "save", Object.assign({ changes: JSON.stringify(changes), seen: JSON.stringify(seen) }, at));
		})
		.then(function (words) {
			if (words.clashes) tookLocalClash(words, at, box, value);
			else mine.had[box] = localValues(words)[box];
			return words;
		});
	view.local_saving.then(
		function (words) {
			if (view.local !== mine) return;
			["stage", "can_send", "live", "name", "look_again"].forEach(function (key) {
				mine[key] = words[key];
			});
			var step = el.querySelector(".pim-local-step");
			if (step) step.innerHTML = localStepHtml(mine);
			savedAll();
		},
		function () {
			saved(t("Not saved"), "bad");
		}
	);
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

function stepLocal(method, button, args, done) {
	busy(button, true);
	return (view.local_saving || Promise.resolve())
		.then(function () {
			return call(LOCAL + method, Object.assign(wordsAt(), args || {}));
		})
		.then(
			function (words) {
				view.local = words;
				redraw();
				frappe.show_alert({ message: esc(done), indicator: "green" });
				return words;
			},
			function (error) {
				busy(button, false);
				throw error;
			}
		);
}

// The one picker: every language and place, and the shops that need words of their own.
function pickWords(shop, shopName) {
	call(LOCAL + "choices", { product: view.id, shop: shop || "" }).then(function (answer) {
		var sheet = scope.document.createElement("dialog");
		var heading = shop ? t("Only in {0}", [shopName]) : t("Words for");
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
			esc(t("Type a country, a city or a language")) +
			'"></div><div class="pim-options"></div>';
		el.appendChild(sheet);
		var box = sheet.querySelector("input");
		var list = sheet.querySelector(".pim-options");
		function fill() {
			var find = plainLetters(box.value);
			function matches(label) {
				return plainLetters(label).indexOf(find) !== -1;
			}
			var html = "";
			if (!shop && matches(answer.main_label)) html += "<button data-main><strong>" + esc(answer.main_label) + "</strong></button>";
			answer.rows.forEach(function (row, index) {
				if (!matches(row.label)) return;
				html += '<button data-index="' + index + '"><strong>' + esc(row.label) + "</strong>" + (row.stage.key === "none" ? '<span class="pim-muted">' + esc(row.stage.label) + "</span>" : pill(row.stage)) + "</button>";
			});
			var shops = shop ? [] : answer.shops.filter(function (row) { return matches(row.label); });
			if (shops.length) {
				html += '<p class="pim-options-head">' + esc(t("True in one shop only, such as its own branch?")) + "</p>";
				shops.forEach(function (row) {
					html += '<button data-shop="' + esc(row.value) + '" data-label="' + esc(row.label) + '"><strong>' + esc(t("Only in {0}", [row.label])) + "</strong>" + (row.written ? '<span class="pim-muted">' + esc(count(row.written, "text", "texts")) + "</span>" : "") + "</button>";
				});
			}
			list.innerHTML = html || '<p class="pim-muted pim-none">' + esc(t("Nothing found. A PIM Manager adds a place under Places.")) + "</p>";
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
			finish();
			if (hit.dataset.shop) return pickWords(hit.dataset.shop, hit.dataset.label);
			if ("main" in hit.dataset) {
				view.local = null;
				return redraw();
			}
			var row = answer.rows[Number(hit.dataset.index)];
			call(LOCAL + "text", { product: view.id, locale: row.locale, place: row.place, shop: shop || "" }).then(function (words) {
				view.local = words;
				redraw();
				var button = el.querySelector('[data-act="words-for"]');
				if (button) button.focus();
			}, said);
		});
		sheet.showModal();
		fill();
	}, said);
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
			howUsed("local");
			if (words.suggest_state === "writing") waitForWords(0);
		}, said);
	},
	"local-answer": function (button) {
		var use = button.dataset.use === "1";
		stepLocal("answer", button, { box: button.dataset.for, use: use ? 1 : 0 }, use ? t("Saved") : t("Left out")).catch(said);
	},
	"words-for": function () {
		Promise.all([flush(), view.local_saving]).then(function () {
			pickWords();
		}, said);
	},
	"local-send": function (button) {
		stepLocal("send", button, null, t("Sent for checking")).catch(said);
	},
	"local-approve": function (button) {
		stepLocal("approve", button, null, t("Approved")).catch(said);
	},
	"local-back": function (button) {
		if (view.local.own) return stepLocal("send_back", button, null, t("Taken back")).catch(said);
		askReason(function (reason) {
			return stepLocal("send_back", button, { reason: reason }, t("Sent back"));
		});
	},
});
